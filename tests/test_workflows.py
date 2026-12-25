import asyncio
import json
from uuid import UUID

import pytest
from pydantic import ValidationError

from lumiquity_core import (
    CheckpointError,
    EvidenceError,
    FileCheckpointStore,
    LocalExecutor,
    NodeOutput,
    ReportV1,
    Workflow,
    WorkflowError,
    validate_report,
)
from lumiquity_core.errors import ModelError
from lumiquity_core.evidence import skipped
from lumiquity_core.testing import FakeGateway
from lumiquity_core.testing.demo import Observation, observation, run_demo, synthetic_snapshot
from lumiquity_core.workflows.langgraph import as_langgraph_node


class Step:
    name = "step"
    version = "1"

    def __init__(self, fn=None):
        self.calls = 0
        self.fn = fn

    async def run(self, ctx):
        self.calls += 1
        if self.fn:
            return await self.fn(ctx)
        return skipped(ctx.locale)


def run(flow, **kwargs):
    opts = {"snapshot": synthetic_snapshot(), "gateway": FakeGateway()}
    return asyncio.run(flow.run(**(opts | kwargs)))


def chain(first, last):
    flow = Workflow()
    flow.add_node("end", last)
    flow.add_node("start", first)
    flow.add_edge("start", "end")
    return flow


def test_graph_preflight():
    with pytest.raises(WorkflowError, match="INVALID_CONCURRENCY"):
        Workflow(max_concurrency=0)
    with pytest.raises(WorkflowError, match="EMPTY_WORKFLOW"):
        run(Workflow())
    first = Step()
    flow = chain(first, Step())
    with pytest.raises(WorkflowError, match="DUPLICATE"):
        flow.add_node("end", Step())
    with pytest.raises(WorkflowError, match="UNKNOWN_NODE"):
        flow.add_edge("bad", "end")
    with pytest.raises(WorkflowError, match="INVALID_NODE"):
        flow.add_node("a:b", Step())
    flow.add_node("independent", first)
    flow.add_edge("end", "start")
    with pytest.raises(WorkflowError, match="CYCLE"):
        run(flow)
    assert first.calls == 0


@pytest.mark.parametrize("limit", [1, 2, 4])
def test_bounded_fan_in(limit):
    active = peak = 0

    async def work(ctx):
        nonlocal active, peak
        active += 1
        peak = max(peak, active)
        await asyncio.sleep(0)
        active -= 1
        return skipped("leaf")

    async def join(ctx):
        assert sorted(ctx.parents) == ["a", "b", "c", "d"]
        assert active == 0
        return skipped("joined")

    flow = Workflow(max_concurrency=limit)
    flow.add_node("join", Step(join))
    for key in "dcba":
        flow.add_node(key, Step(work))
        flow.add_edge(key, "join")
    result = run(flow)
    assert peak == limit
    assert list(result) == ["join", "d", "c", "b", "a"]
    assert result["join"].summary == "joined"


def test_parent_isolation():
    async def mutate(ctx):
        with pytest.raises(TypeError):
            ctx.parents["a"] = skipped("other")
        ctx.parents["a"].summary = "changed"
        return skipped("done")

    async def read(ctx):
        assert ctx.parents["a"].summary == "en-US"
        return skipped("done")

    flow = Workflow(max_concurrency=1)
    for name, fn in [("a", None), ("b", mutate), ("c", read)]:
        flow.add_node(name, Step(fn))
    flow.add_edge("a", "b")
    flow.add_edge("a", "c")
    assert run(flow)["a"].summary == "en-US"


def test_failure_cancels_running_sibling():
    started = asyncio.Event()
    closed = []

    async def waiting(ctx):
        started.set()
        try:
            await asyncio.Event().wait()
        finally:
            closed.append(True)

    async def broken(ctx):
        await started.wait()
        raise ValueError("stop")

    tail = Step()
    flow = chain(Step(broken), tail)
    flow.add_node("waiting", Step(waiting))
    with pytest.raises(ValueError, match="stop"):
        run(flow)
    assert closed == [True] and tail.calls == 0


def test_disk_resume_after_failure(tmp_path):
    async def flaky(ctx):
        if last.calls == 1:
            raise RuntimeError("transient")
        return skipped("recovered")

    first, last = Step(), Step(flaky)
    flow = chain(first, last)

    def attempt():
        return run(flow, executor=LocalExecutor(FileCheckpointStore(tmp_path)))

    with pytest.raises(RuntimeError, match="transient"):
        attempt()
    assert len(list(tmp_path.iterdir())) == 1
    assert attempt()["end"].summary == "recovered"
    assert attempt()["end"].summary == "recovered"
    assert (first.calls, last.calls) == (1, 2)


def test_reuse_and_input_invalidation():
    first, last = Step(), Step()
    flow = chain(first, last)
    executor = LocalExecutor()

    def replay(**kw):
        return run(flow, executor=executor, **kw)

    replay()["start"].summary = "mutated"
    assert replay()["start"].summary == "en-US"
    assert first.calls == last.calls == 1
    first.version = "2"
    replay()
    assert (first.calls, last.calls) == (2, 1)  # Unchanged output is safe downstream.
    replay(locale="zh-CN")
    replay(cache_scope="new")
    replay(gateway=FakeGateway({"x": skipped("changed")}))
    replay(snapshot=synthetic_snapshot().model_copy(update={"missing": ("changed",)}))
    assert (first.calls, last.calls) == (6, 5)


def test_changed_parent_result():
    async def generate(ctx):
        return skipped(first.version)

    first, last = Step(generate), Step()
    flow = chain(first, last)
    executor = LocalExecutor()
    run(flow, executor=executor)
    first.version = "2"
    run(flow, executor=executor)
    assert last.calls == 2


def test_unknown_gateway_requires_scope_for_replay():
    first = Step()
    flow = chain(first, Step())
    executor = LocalExecutor()
    for scope in (None, None, "cfg", "cfg"):
        run(flow, executor=executor, gateway=object(), cache_scope=scope)
    assert first.calls == 3


@pytest.mark.parametrize("case", ["bad", "forged", "swapped"])
def test_invalid_record_fails_closed(case, tmp_path):
    executor = LocalExecutor(FileCheckpointStore(tmp_path))
    flow = chain(Step(), Step())
    run(flow, executor=executor)
    one, two = tmp_path.glob("*.json")
    record = json.loads(one.read_text())
    record["output"]["summary"] = "altered"
    one.write_text({"bad": "!", "forged": json.dumps(record), "swapped": two.read_text()}[case])
    with pytest.raises(CheckpointError, match="INVALID_CHECKPOINT"):
        run(flow, executor=executor)


def test_store_path_guard(tmp_path):
    with pytest.raises(CheckpointError, match="INVALID_CHECKPOINT_KEY"):
        FileCheckpointStore(tmp_path).save("../x", "x")


@pytest.mark.parametrize("wrong_type", [True, False])
def test_invalid_output_not_persisted(tmp_path, wrong_type):
    async def bad(ctx):
        if wrong_type:
            return "invalid"
        output = observation(ctx.snapshot, 0, "price", "example")
        output.claims[0].evidence_ids = [UUID(int=100)]
        return output

    tail = Step()
    with pytest.raises(WorkflowError if wrong_type else EvidenceError):
        run(chain(Step(bad), tail), executor=LocalExecutor(FileCheckpointStore(tmp_path)))
    assert tail.calls == 0 and not list(tmp_path.iterdir())


def test_gateway_and_cached_ids():
    s = synthetic_snapshot()
    output = observation(s, 0, "price", "example")
    gateway = FakeGateway({"read": output})
    flow = chain(Observation("read"), Step())
    executor = LocalExecutor()
    for _ in range(2):
        result = run(flow, executor=executor, gateway=gateway)
        assert result["start"].claims[0].claim_id == "start:item"
    assert output.claims[0].claim_id == "item" and gateway.calls == ["read"]


def test_fake_gateway_contract():
    gateway = FakeGateway({"demo": skipped("ok"), "bad": {"unexpected": True}})

    def call(role, tools=None):
        return asyncio.run(
            gateway.generate(
                role=role,
                messages=[],
                output_schema=NodeOutput,
                tools=tools or [],
                budget={},
                trace_context={},
            )
        )

    call("demo").risks.append("changed")
    assert call("demo").risks == []
    with pytest.raises(ModelError, match="MISSING"):
        call("absent")
    with pytest.raises(ModelError, match="TOOLS"):
        call("demo", [{}])
    with pytest.raises(ValidationError):
        call("bad")


def test_async_host_adapter():
    node = as_langgraph_node(chain(Step(), Step()), FakeGateway())
    update = asyncio.run(node({"snapshot": synthetic_snapshot(), "locale": "fr"}))
    assert list(update) == ["outputs"] and update["outputs"]["end"].summary == "fr"


def test_demo(tmp_path):
    first, calls = asyncio.run(run_demo(tmp_path))
    other, replay = asyncio.run(run_demo(tmp_path))
    assert sorted(calls) == ["quote", "sales"] and not replay
    assert first.is_example and len(first.citations) == 2
    assert first.trade_plan.status == "unavailable"
    assert first.model_dump_json() == other.model_dump_json()
    assert (
        validate_report(synthetic_snapshot(), ReportV1.model_validate_json(other.model_dump_json()))
        == first
    )
    for path in tmp_path.glob("*.json"):
        assert "payload_json" not in path.read_text()


def test_offline_example_in_separate_processes(tmp_path):
    import subprocess
    import sys

    script = """
import runpy,sys
def guard(event,args):
    if event in {"socket.connect", "socket.getaddrinfo", "sqlite3.connect", "subprocess.Popen"}:
        raise RuntimeError(event)
sys.addaudithook(guard)
runpy.run_module("lumiquity_core.testing.demo",run_name="__main__")
"""

    def invoke():
        return subprocess.run(
            [sys.executable, "-I", "-B", "-c", script, "--checkpoints", str(tmp_path)],
            cwd=tmp_path,
            env={},
            capture_output=True,
            text=True,
            check=True,
        )

    first, second = invoke(), invoke()
    assert first.stderr.strip() == "FakeGateway calls: 2"
    assert second.stderr.strip() == "FakeGateway calls: 0"
    assert first.stdout == second.stdout
    assert ReportV1.model_validate_json(first.stdout).is_example
    assert len(list(tmp_path.glob("*.json"))) == 3


def test_cancellation_writes_no_checkpoint(tmp_path):
    async def cancel():
        entered = asyncio.Event()

        async def wait(ctx):
            entered.set()
            await asyncio.Event().wait()

        flow = chain(Step(wait), Step())
        task = asyncio.create_task(
            flow.run(
                snapshot=synthetic_snapshot(),
                gateway=FakeGateway(),
                executor=LocalExecutor(FileCheckpointStore(tmp_path)),
            )
        )
        await entered.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(cancel())
    assert not list(tmp_path.iterdir())
