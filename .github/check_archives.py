"""Compare the built archives with the source distribution allowlist."""

import stat
import tarfile
import tomllib
import zipfile
from pathlib import Path

root = Path(__file__).resolve().parents[1]
config = tomllib.loads((root / "pyproject.toml").read_text())
targets = config["tool"]["hatch"]["build"]["targets"]
stem = "lumiquity_core-" + config["project"]["version"]
dist = root / "dist"
(wheel,) = dist.glob("*.whl")
(archive,) = dist.glob("*.tar.gz")
source = {}
for name in targets["sdist"]["include"]:
    path = name.removeprefix("/")
    file = root / path
    assert file.resolve() == file and file.is_relative_to(root) and ".." not in file.parts
    assert path not in source and path.split("/")[0] not in {".git", "private-review", ".github"}
    source[path] = file.read_bytes()

with tarfile.open(archive) as tar:
    entries = tar.getmembers()
    assert all(item.isfile() and item.name.startswith(stem + "/") for item in entries)
    files = {item.name.split("/", 1)[1]: tar.extractfile(item).read() for item in entries}
    assert len(entries) == len(files)
    assert files.pop("PKG-INFO")
    assert files == source, "Unexpected source archive contents"

runtime = {key[4:]: data for key, data in source.items() if key.startswith("src/")}
assert set(targets["wheel"]["include"]) == {"/src/" + key for key in runtime}
prefix = stem + ".dist-info/"
with zipfile.ZipFile(wheel) as package:
    assert all(not stat.S_ISLNK(item.external_attr >> 16) for item in package.infolist())
    packed = {key: package.read(key) for key in package.namelist()}
    assert len(packed) == len(package.namelist())
    for name in ("WHEEL", "METADATA", "RECORD"):
        assert packed.pop(prefix + name)
    for name in ("LICENSE", "THIRD_PARTY.md"):
        assert packed.pop(prefix + "licenses/" + name) == source[name]
    assert packed == runtime, "Unexpected wheel contents"
print(f"Verified {len(source)} source files and {len(runtime)} runtime files")
