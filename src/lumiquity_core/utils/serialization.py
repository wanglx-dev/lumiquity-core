import hashlib
import json
from typing import Any


def canonical(value: Any) -> str:
    return json.dumps(
        value,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
        allow_nan=False,
        default=str,
    )


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()
