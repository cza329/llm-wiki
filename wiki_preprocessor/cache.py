import hashlib
import json
from pathlib import Path


def compute_hash(file_path: Path) -> str:
    h = hashlib.sha256()
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


class CaptionCache:
    def __init__(self, cache_path: Path):
        self._path = Path(cache_path)
        self._data: dict[str, str] = {}
        if self._path.exists():
            with open(self._path, "r", encoding="utf-8") as f:
                self._data = json.load(f)

    def get(self, file_hash: str) -> str | None:
        return self._data.get(file_hash)

    def put(self, file_hash: str, caption: str) -> None:
        self._data[file_hash] = caption
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with open(self._path, "w", encoding="utf-8") as f:
            json.dump(self._data, f, ensure_ascii=False, indent=2)


class IngestCache:
    def __init__(self, cache_path: Path):
        self._path = Path(cache_path)
        self._data: dict = {}
        if self._path.exists():
            with open(self._path, "r", encoding="utf-8") as f:
                self._data = json.load(f)

    def check(self, source_filename: str, content_hash: str) -> list[str] | None:
        entry = self._data.get(source_filename)
        if entry and entry.get("hash") == content_hash:
            return entry.get("files_written", [])
        return None

    def save(self, source_filename: str, content_hash: str, files_written: list[str]) -> None:
        from datetime import datetime
        self._data[source_filename] = {
            "hash": content_hash,
            "timestamp": datetime.now().isoformat(timespec="seconds"),
            "files_written": files_written,
        }
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with open(self._path, "w", encoding="utf-8") as f:
            json.dump(self._data, f, ensure_ascii=False, indent=2)

    def remove(self, source_filename: str) -> None:
        self._data.pop(source_filename, None)
        if self._path.exists():
            with open(self._path, "w", encoding="utf-8") as f:
                json.dump(self._data, f, ensure_ascii=False, indent=2)
