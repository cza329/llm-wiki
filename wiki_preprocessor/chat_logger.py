"""Per-user chat logging: buffer 10 turns, sleep 3 min, write to MD.

Each user gets a per-day markdown file at:
    my_wiki/raw/sources/CHAT_<sanitized_user_id>_<YYYY-MM-DD>.md

These files live alongside other raw sources and are picked up by /ls
automatically. Front-matter records chat_date and archived status.

On every record() call, the logger also schedules a fire-and-forget archive
scan: any CHAT_*.md with archived:false and chat_date < today gets POSTed
to /api/v1/projects/default/sources/ingest (compiled to wiki pages), then
flipped to archived:true.
"""

import asyncio
import logging
import re
from datetime import date, datetime
from pathlib import Path
from typing import Optional

import httpx
import yaml

logger = logging.getLogger("wiki_preprocessor.chat_logger")

SOURCES_DIR = Path("./my_wiki/raw/sources")
PROJECT_DIR = Path("./my_wiki")
BATCH_SIZE = 10
SLEEP_SECONDS = 180  # 3 minutes
INGEST_URL = "http://localhost:19828/api/v1/projects/default/sources/ingest"
INGEST_TIMEOUT = 600

_SANITIZE_RE = re.compile(r"[^A-Za-z0-9_.-]")


def _sanitize(user_id: str) -> str:
    return _SANITIZE_RE.sub("_", user_id)


def _file_for(user_id: str, d: date) -> Path:
    return SOURCES_DIR / f"CHAT_{_sanitize(user_id)}_{d.isoformat()}.md"


_FRONT_MATTER_TEMPLATE = """\
---
type: chat-log
title: "{user_id} chat on {date_iso}"
user_id: "{user_id}"
chat_date: "{date_iso}"
archived: false
---

# Chat log: {user_id} on {date_iso}

"""


def _ensure_file(path: Path, user_id: str, d: date) -> None:
    if path.exists():
        return
    SOURCES_DIR.mkdir(parents=True, exist_ok=True)
    safe_id = user_id.replace('"', '\\"')
    path.write_text(
        _FRONT_MATTER_TEMPLATE.format(user_id=safe_id, date_iso=d.isoformat()),
        encoding="utf-8",
    )


def _format_turn(ts: datetime, user_text: str, reply: str) -> str:
    hms = ts.strftime("%H:%M:%S")
    return f"## {hms}\n\n**用户:**\n\n{user_text}\n\n**助手:**\n\n{reply}\n"


def _append_turns(path: Path, turns: list[tuple[datetime, str, str]]) -> None:
    body = "".join(_format_turn(ts, u, r) for ts, u, r in turns)
    with path.open("a", encoding="utf-8") as f:
        f.write(body)


def _read_front_matter(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---"):
        return {}
    end = text.find("\n---", 3)
    if end == -1:
        return {}
    body = text[3:end].lstrip("\n")
    return yaml.safe_load(body) or {}


def _flip_archived(path: Path, value: bool) -> None:
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---"):
        return
    end = text.find("\n---", 3)
    if end == -1:
        return
    head = text[:end]
    rest = text[end:]
    new_head = re.sub(
        r"^archived:\s*.*$",
        f"archived: {str(value).lower()}",
        head,
        flags=re.MULTILINE,
    )
    path.write_text(new_head + rest, encoding="utf-8")


class _Buffer:
    __slots__ = ("counter", "pending", "flush_task")

    def __init__(self) -> None:
        self.counter = 0
        self.pending: list[tuple[datetime, str, str]] = []
        self.flush_task: Optional[asyncio.Task] = None


class ChatLogger:
    def __init__(self) -> None:
        self._buffers: dict[str, _Buffer] = {}
        self._archive_running = False

    def record(self, user_id: str, user_text: str, reply: str) -> None:
        """Sync entry; call from a running event loop (FastAPI handler).

        Increments per-user counter; on BATCH_SIZE schedules a flush that sleeps
        SLEEP_SECONDS then writes all buffered turns. Also schedules an
        archive scan (fire-and-forget) so cross-day unarchived files get
        compiled.
        """
        buf = self._buffers.setdefault(user_id, _Buffer())
        buf.pending.append((datetime.now(), user_text, reply))
        buf.counter += 1
        if buf.counter >= BATCH_SIZE:
            buf.counter = 0
            if buf.flush_task is None or buf.flush_task.done():
                buf.flush_task = asyncio.create_task(self._flush_pending(user_id))
        self._maybe_schedule_archive()

    async def _flush_pending(self, user_id: str) -> None:
        try:
            await asyncio.sleep(SLEEP_SECONDS)
            buf = self._buffers.get(user_id)
            if not buf or not buf.pending:
                return
            turns = buf.pending
            buf.pending = []
            buf.flush_task = None
            by_date: dict[date, list[tuple[datetime, str, str]]] = {}
            for ts, u, r in turns:
                by_date.setdefault(ts.date(), []).append((ts, u, r))
            for d, group in by_date.items():
                path = _file_for(user_id, d)
                _ensure_file(path, user_id, d)
                _append_turns(path, group)
        except Exception as e:
            logger.warning(f"chat flush failed for {user_id}: {e}", exc_info=True)

    def _maybe_schedule_archive(self) -> None:
        if self._archive_running:
            return
        self._archive_running = True
        task = asyncio.create_task(self._archive_old_files())
        task.add_done_callback(lambda _: setattr(self, "_archive_running", False))

    async def _archive_old_files(self) -> None:
        """Scan CHAT_*.md; compile any archived:false with chat_date < today."""
        try:
            if not SOURCES_DIR.exists():
                return
            today = date.today()
            files = sorted(SOURCES_DIR.glob("CHAT_*.md"))
            to_archive: list[Path] = []
            for p in files:
                try:
                    front = _read_front_matter(p)
                except Exception:
                    continue
                if front.get("archived") is True:
                    continue
                cd_str = front.get("chat_date")
                if not cd_str:
                    continue
                try:
                    cd = date.fromisoformat(str(cd_str))
                except ValueError:
                    continue
                if cd < today:
                    to_archive.append(p)
            if not to_archive:
                return
            logger.info(f"[chat_logger] archiving {len(to_archive)} past chat log(s)")
            async with httpx.AsyncClient() as client:
                for path in to_archive:
                    try:
                        resp = await client.post(
                            INGEST_URL,
                            json={
                                "projectPath": str(PROJECT_DIR.resolve()),
                                "sourcePath": str(path.resolve()),
                            },
                            timeout=INGEST_TIMEOUT,
                        )
                        if resp.status_code == 200:
                            _flip_archived(path, True)
                            logger.info(f"[chat_logger] archived {path.name}")
                        else:
                            logger.warning(
                                f"[chat_logger] ingest {path.name} returned "
                                f"{resp.status_code}: {resp.text[:200]}"
                            )
                    except Exception as e:
                        logger.warning(f"[chat_logger] ingest {path.name} failed: {e}")
        except Exception as e:
            logger.warning(f"[chat_logger] archive scan failed: {e}", exc_info=True)
