"""
Source file watcher for raw/sources/ directory.

Faithful Python translation of llm_wiki/src-tauri/src/commands/file_sync.rs
using the watchdog library.

Features (identical to original):
  - MD5 snapshot-based change detection
  - 700ms debounce
  - Queue persistence to .llm-wiki/file-change-queue.json
  - Created → ingest, Modified → re-ingest, Deleted → cascade delete
"""
from __future__ import annotations

import hashlib
import json
import logging
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Set

logger = logging.getLogger("wiki_preprocessor.source_watcher")


@dataclass
class FileChangeTask:
    path: str
    change_type: str  # created / modified / deleted
    status: str = "pending"  # pending / processing / done / failed
    error: str = ""
    md5: str = ""


class SourceWatcher:
    """
    Watches raw/sources/ for external changes and triggers ingest/delete.

    Translation of file_sync.rs using watchdog.
    """

    DEBOUNCE_SECONDS = 0.7

    def __init__(
        self,
        project_path: str,
        on_ingest: Optional[Callable[[str], None]] = None,
        on_delete: Optional[Callable[[str], None]] = None,
    ):
        self.project_path = project_path
        # Watch raw/ for *original* user files. Dispatcher converts them into
        # raw/sources/ (derived), which we must NOT watch — else we recurse.
        self.watch_dir = str(Path(project_path) / "raw")
        self.derive_dir = str(Path(project_path) / "raw" / "sources")
        self.on_ingest = on_ingest
        self.on_delete = on_delete

        # New filename schema — old `file-snapshot.json` was keyed against
        # raw/sources/, so reuse would falsely mark everything as deleted.
        self._snapshot_path = Path(project_path) / ".llm-wiki" / "raw-snapshot.json"
        self._queue_path = Path(project_path) / ".llm-wiki" / "raw-change-queue.json"

        self._snapshot: Dict[str, Dict[str, Any]] = {}
        self._queue: List[FileChangeTask] = []
        self._observer = None
        self._debounce_timer: Optional[threading.Timer] = None
        self._pending_events: Set[str] = set()
        self._lock = threading.Lock()
        self._running = False

    # ── Snapshot management ────────────────────────────────────────────────

    def _is_under_derive_dir(self, file_path: Path) -> bool:
        """True if file_path lives inside raw/sources/ (dispatcher output)."""
        try:
            Path(file_path).resolve().relative_to(Path(self.derive_dir).resolve())
            return True
        except ValueError:
            return False

    def _iter_watch_files(self) -> List[Path]:
        """Yield user-original files under raw/, excluding raw/sources/ subtree."""
        watch_root = Path(self.watch_dir)
        if not watch_root.exists():
            return []
        derive_root = Path(self.derive_dir).resolve()
        out: List[Path] = []
        for f in watch_root.rglob("*"):
            if not f.is_file() or f.name.startswith("."):
                continue
            try:
                if f.resolve().relative_to(derive_root):
                    continue
            except ValueError:
                pass
            out.append(f)
        return out

    def _load_snapshot(self):
        if self._snapshot_path.exists():
            try:
                self._snapshot = json.loads(self._snapshot_path.read_text(encoding="utf-8"))
            except Exception:
                self._snapshot = {}

    def _save_snapshot(self):
        self._snapshot_path.parent.mkdir(parents=True, exist_ok=True)
        self._snapshot_path.write_text(
            json.dumps(self._snapshot, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def _compute_md5(self, file_path: str) -> str:
        try:
            content = Path(file_path).read_bytes()
            return hashlib.md5(content).hexdigest()
        except Exception:
            return ""

    def _build_initial_snapshot(self):
        """Build snapshot of current state of raw/ (user-originals only)."""
        watch_root = Path(self.watch_dir)
        if not watch_root.exists():
            return
        for f in self._iter_watch_files():
            rel = str(f.relative_to(watch_root)).replace("\\", "/")
            md5 = self._compute_md5(str(f))
            self._snapshot[rel] = {
                "md5": md5,
                "size": f.stat().st_size,
                "mtime": f.stat().st_mtime,
            }

    # ── Queue management ──────────────────────────────────────────────────

    def _load_queue(self):
        if self._queue_path.exists():
            try:
                data = json.loads(self._queue_path.read_text(encoding="utf-8"))
                self._queue = [FileChangeTask(**item) for item in data]
            except Exception:
                self._queue = []

    def _save_queue(self):
        self._queue_path.parent.mkdir(parents=True, exist_ok=True)
        data = [
            {
                "path": t.path,
                "change_type": t.change_type,
                "status": t.status,
                "error": t.error,
                "md5": t.md5,
            }
            for t in self._queue
        ]
        self._queue_path.write_text(
            json.dumps(data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def _upsert_task(self, task: FileChangeTask):
        """Deduplicate — update existing pending task for same path."""
        with self._lock:
            for existing in self._queue:
                if existing.path == task.path and existing.status in ("pending", "processing", "failed"):
                    existing.change_type = task.change_type
                    existing.status = "pending"
                    existing.error = ""
                    self._save_queue()
                    return
            self._queue.append(task)
            self._save_queue()

    # ── Change detection ──────────────────────────────────────────────────

    def _detect_changes(self):
        """Compare current state against snapshot to detect changes."""
        watch_root = Path(self.watch_dir)
        if not watch_root.exists():
            return

        current_files: Dict[str, Path] = {}
        for f in self._iter_watch_files():
            rel = str(f.relative_to(watch_root)).replace("\\", "/")
            current_files[rel] = f

        # Detect created and modified
        for rel, fpath in current_files.items():
            md5 = self._compute_md5(str(fpath))
            if rel not in self._snapshot:
                self._upsert_task(FileChangeTask(path=rel, change_type="created", md5=md5))
            elif self._snapshot[rel].get("md5") != md5:
                self._upsert_task(FileChangeTask(path=rel, change_type="modified", md5=md5))

        # Detect deleted
        for rel in list(self._snapshot.keys()):
            if rel not in current_files:
                self._upsert_task(FileChangeTask(path=rel, change_type="deleted"))

        # Update snapshot
        self._snapshot.clear()
        for rel, fpath in current_files.items():
            md5 = self._compute_md5(str(fpath))
            self._snapshot[rel] = {
                "md5": md5,
                "size": fpath.stat().st_size,
                "mtime": fpath.stat().st_mtime,
            }
        self._save_snapshot()

    # ── Watchdog event handler ────────────────────────────────────────────

    def _on_filesystem_event(self, event):
        """Handle watchdog filesystem events with debounce."""
        if event.is_directory:
            return
        src_path = event.src_path
        if Path(src_path).name.startswith("."):
            return
        # Ignore dispatcher output (raw/sources/) — prevents recursion.
        if self._is_under_derive_dir(Path(src_path)):
            return

        with self._lock:
            self._pending_events.add(src_path)
            if self._debounce_timer:
                self._debounce_timer.cancel()
            self._debounce_timer = threading.Timer(self.DEBOUNCE_SECONDS, self._process_pending_events)
            self._debounce_timer.daemon = True
            self._debounce_timer.start()

    def _process_pending_events(self):
        """Process debounced events by detecting changes."""
        with self._lock:
            self._pending_events.clear()
        self._detect_changes()
        self._process_queue()

    # ── Queue processing ──────────────────────────────────────────────────

    def _process_queue(self):
        """Process pending tasks in the queue."""
        for task in self._queue:
            if task.status != "pending":
                continue

            task.status = "processing"
            self._save_queue()

            try:
                full_path = str(Path(self.watch_dir) / task.path)
                if task.change_type == "deleted":
                    if self.on_delete:
                        self.on_delete(full_path)
                else:  # created or modified
                    if self.on_ingest:
                        self.on_ingest(full_path)

                task.status = "done"
                self._save_queue()
            except Exception as e:
                task.status = "failed"
                task.error = str(e)
                self._save_queue()
                logger.error(f"[SourceWatcher] Task failed: {task.path}: {e}")

    # ── Public API ────────────────────────────────────────────────────────

    def start(self):
        """Start watching raw/ for changes (excluding raw/sources/)."""
        if self._running:
            return

        # Ensure both directories exist — watch_dir must exist before we schedule
        Path(self.watch_dir).mkdir(parents=True, exist_ok=True)
        Path(self.derive_dir).mkdir(parents=True, exist_ok=True)

        self._load_snapshot()
        self._load_queue()

        # Build initial snapshot if empty
        if not self._snapshot:
            self._build_initial_snapshot()
            self._save_snapshot()

        # Process any pending tasks from crash recovery
        # Reset processing tasks to pending
        for task in self._queue:
            if task.status == "processing":
                task.status = "pending"
        self._save_queue()
        self._process_queue()

        # Start watchdog observer
        try:
            from watchdog.observers import Observer
            from watchdog.events import FileSystemEventHandler

            class Handler(FileSystemEventHandler):
                def __init__(self, watcher: SourceWatcher):
                    self.watcher = watcher

                def on_created(self, event):
                    self.watcher._on_filesystem_event(event)

                def on_modified(self, event):
                    self.watcher._on_filesystem_event(event)

                def on_deleted(self, event):
                    self.watcher._on_filesystem_event(event)

            self._observer = Observer()
            if Path(self.watch_dir).exists():
                self._observer.schedule(Handler(self), self.watch_dir, recursive=True)
                self._observer.daemon = True
                self._observer.start()
                self._running = True
                logger.info(f"[SourceWatcher] Watching: {self.watch_dir} (excl. {self.derive_dir})")
        except ImportError:
            logger.warning("[SourceWatcher] watchdog not installed, file watching disabled")
        except Exception as e:
            logger.warning(f"[SourceWatcher] Failed to start: {e}")

    def stop(self):
        """Stop watching."""
        if self._observer:
            self._observer.stop()
            self._observer.join(timeout=5)
            self._observer = None
        self._running = False

    def rescan(self):
        """Force a full rescan of raw/."""
        self._detect_changes()
        self._process_queue()

    def get_queue_status(self) -> Dict[str, Any]:
        """Return queue status summary."""
        counts = {"pending": 0, "processing": 0, "done": 0, "failed": 0, "total": len(self._queue)}
        for task in self._queue:
            counts[task.status] = counts.get(task.status, 0) + 1
        return counts
