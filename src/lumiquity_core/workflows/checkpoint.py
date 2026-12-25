"""Local checkpoint storage. JSON files are for trusted, single-user directories."""

import os
import re
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Protocol

from ..errors import CheckpointError


class CheckpointStore(Protocol):
    def load(self, key: str) -> str | None: ...
    def save(self, key: str, record: str) -> None: ...


class InMemoryCheckpointStore:
    def __init__(self) -> None:
        self._records: dict[str, str] = {}

    def load(self, key: str) -> str | None:
        return self._records.get(key)

    def save(self, key: str, record: str) -> None:
        self._records[key] = record


class FileCheckpointStore:
    """Opt-in atomic replacement of a single node record, without distributed locking."""

    def __init__(self, directory: Path) -> None:
        self.directory = directory

    def _path(self, key: str) -> Path:
        if not re.fullmatch(r"[0-9a-f]{64}", key):
            raise CheckpointError("INVALID_CHECKPOINT_KEY")
        return self.directory / f"{key}.json"

    def load(self, key: str) -> str | None:
        try:
            return self._path(key).read_text(encoding="utf-8")
        except FileNotFoundError:
            return None
        except (OSError, UnicodeError) as exc:
            raise CheckpointError("CHECKPOINT_READ_FAILED") from exc

    def save(self, key: str, record: str) -> None:
        path = self._path(key)
        try:
            self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
            with NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=self.directory, delete_on_close=False
            ) as tmp:
                tmp.write(record)
                tmp.flush()
                os.fsync(tmp.fileno())
                tmp.close()
                os.replace(tmp.name, path)
        except OSError as exc:
            raise CheckpointError("CHECKPOINT_WRITE_FAILED") from exc
