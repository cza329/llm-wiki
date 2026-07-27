"""Tests for wiki_preprocessor.chat_logger.

Pattern: drive the async flush task manually with mocked asyncio.sleep so
we don't actually wait 3 minutes.
"""
import asyncio
from datetime import date, datetime, timedelta
from unittest.mock import patch, AsyncMock

import pytest

from wiki_preprocessor import chat_logger
from wiki_preprocessor.chat_logger import (
    ChatLogger,
    _file_for,
    _sanitize,
    _read_front_matter,
    BATCH_SIZE,
    SLEEP_SECONDS,
)


@pytest.fixture(autouse=True)
def _tmp_sources(tmp_path, monkeypatch):
    """Redirect SOURCES_DIR + PROJECT_DIR to a tmp dir for each test."""
    sources = tmp_path / "my_wiki" / "raw" / "sources"
    sources.mkdir(parents=True)
    project = tmp_path / "my_wiki"
    monkeypatch.setattr(chat_logger, "SOURCES_DIR", sources)
    monkeypatch.setattr(chat_logger, "PROJECT_DIR", project)
    yield sources


@pytest.fixture(autouse=True)
def _no_real_sleep(monkeypatch):
    """Mock asyncio.sleep inside chat_logger to be a noop."""
    async def _fake_sleep(_seconds):
        return
    monkeypatch.setattr(chat_logger.asyncio, "sleep", _fake_sleep)


def _drain(buf: chat_logger._Buffer) -> None:
    """Wait for the buffer's flush_task to complete."""
    if buf.flush_task is not None and not buf.flush_task.done():
        asyncio.get_event_loop().run_until_complete(buf.flush_task)


def test_under_batch_no_write():
    """9 records → no file created."""
    logger_inst = ChatLogger()

    async def run():
        for i in range(9):
            logger_inst.record("u1", f"q{i}", f"r{i}")
            await asyncio.sleep(0)
        # No flush should be scheduled yet
        buf = logger_inst._buffers["u1"]
        assert buf.flush_task is None
        assert buf.counter == 9

    asyncio.run(run())


def test_tenth_triggers_flush_and_writes():
    """10 records → flush scheduled → file exists with 10 turns + correct front-matter."""
    logger_inst = ChatLogger()

    async def run():
        for i in range(BATCH_SIZE):
            logger_inst.record("u1", f"q{i}", f"r{i}")
            await asyncio.sleep(0)
        buf = logger_inst._buffers["u1"]
        assert buf.counter == 0, "counter resets on batch full"
        assert buf.flush_task is not None, "flush scheduled"
        await buf.flush_task

    asyncio.run(run())

    today = date.today()
    path = _file_for("u1", today)
    assert path.exists(), f"file not written: {path}"

    front = _read_front_matter(path)
    assert front["type"] == "chat-log"
    assert front["user_id"] == "u1"
    assert front["chat_date"] == today.isoformat()
    assert front["archived"] is False

    text = path.read_text(encoding="utf-8")
    for i in range(BATCH_SIZE):
        assert f"q{i}" in text
        assert f"r{i}" in text


def test_counter_resets_so_eleventh_starts_new_batch():
    """After 10, counter resets — 11th message starts a fresh batch (counter=1)."""
    logger_inst = ChatLogger()

    async def run():
        for i in range(BATCH_SIZE):
            logger_inst.record("u1", f"q{i}", f"r{i}")
            await asyncio.sleep(0)
        buf = logger_inst._buffers["u1"]
        await buf.flush_task  # let first flush finish (pending cleared)
        logger_inst.record("u1", "next", "reply")
        await asyncio.sleep(0)
        assert buf.counter == 1
        assert len(buf.pending) == 1

    asyncio.run(run())


def test_second_batch_during_window_buffers():
    """If 5 more arrive during sleep, flush writes all 15."""
    logger_inst = ChatLogger()

    async def run():
        for i in range(BATCH_SIZE):
            logger_inst.record("u1", f"q{i}", f"r{i}")
            await asyncio.sleep(0)
        buf = logger_inst._buffers["u1"]
        # Before flush completes, add 5 more
        for i in range(BATCH_SIZE, BATCH_SIZE + 5):
            logger_inst.record("u1", f"q{i}", f"r{i}")
            await asyncio.sleep(0)
        # Counter should be 5 (new batch); flush_task already set from first batch
        assert buf.counter == 5
        await buf.flush_task

    asyncio.run(run())

    path = _file_for("u1", date.today())
    text = path.read_text(encoding="utf-8")
    # All 15 turns must be present
    for i in range(BATCH_SIZE + 5):
        assert f"q{i}" in text
        assert f"r{i}" in text


def test_user_isolation():
    """user A reaches 10, user B only 5 → only A's file written."""
    logger_inst = ChatLogger()

    async def run():
        for i in range(BATCH_SIZE):
            logger_inst.record("userA", f"a{i}", f"ra{i}")
            await asyncio.sleep(0)
        for i in range(5):
            logger_inst.record("userB", f"b{i}", f"rb{i}")
            await asyncio.sleep(0)
        await logger_inst._buffers["userA"].flush_task

    asyncio.run(run())

    today = date.today()
    assert _file_for("userA", today).exists()
    assert not _file_for("userB", today).exists()


def test_user_id_sanitization():
    """WeChat IDs with @ and special chars produce safe filenames."""
    sanitized = _sanitize("wxid_abc@im.wechat")
    assert "@" not in sanitized
    assert sanitized == "wxid_abc_im.wechat"
    path = _file_for("wxid_abc@im.wechat", date(2026, 6, 23))
    assert path.name == "CHAT_wxid_abc_im.wechat_2026-06-23.md"


def test_midnight_rollover_one_file_per_date():
    """Turns with different dates are grouped into separate files."""
    logger_inst = ChatLogger()

    async def run():
        # Patch datetime.now to inject dates
        d1 = datetime(2026, 6, 22, 23, 50)
        d2 = datetime(2026, 6, 23, 0, 10)
        with patch.object(chat_logger, "datetime") as mock_dt:
            mock_dt.now.return_value = d1
            # First 5 turns on day 1
            for i in range(5):
                logger_inst.record("u1", f"d1q{i}", f"d1r{i}")
                await asyncio.sleep(0)
            # Last 5 turns on day 2 (still 1 buffer)
            mock_dt.now.return_value = d2
            for i in range(5):
                logger_inst.record("u1", f"d2q{i}", f"d2r{i}")
                await asyncio.sleep(0)
        await logger_inst._buffers["u1"].flush_task

    asyncio.run(run())

    path1 = _file_for("u1", date(2026, 6, 22))
    path2 = _file_for("u1", date(2026, 6, 23))
    assert path1.exists()
    assert path2.exists()
    t1 = path1.read_text(encoding="utf-8")
    t2 = path2.read_text(encoding="utf-8")
    assert "d1q0" in t1 and "d1q4" in t1
    assert "d2q0" in t2 and "d2q4" in t2


def test_archive_old_files_finds_unarchived_and_flips(_tmp_sources):
    """Seed two CHAT files: one archived:true, one false + old date → only the latter compiled."""
    logger_inst = ChatLogger()

    # File 1: archived, old date → should be skipped
    p1 = _tmp_sources / "CHAT_u1_2026-06-20.md"
    p1.write_text(
        "---\narchived: true\nchat_date: '2026-06-20'\nuser_id: u1\n---\nbody\n",
        encoding="utf-8",
    )
    # File 2: not archived, yesterday → should be compiled + flipped
    yesterday = date.today() - timedelta(days=1)
    p2 = _tmp_sources / f"CHAT_u2_{yesterday.isoformat()}.md"
    p2.write_text(
        f"---\narchived: false\nchat_date: '{yesterday.isoformat()}'\nuser_id: u2\n---\nbody\n",
        encoding="utf-8",
    )

    # Patch date.today to ensure p2 is "past" regardless of when test runs
    fixed_today = date.today()  # actual today; yesterday is real yesterday
    mock_post = AsyncMock()
    mock_resp = AsyncMock()
    mock_resp.status_code = 200
    mock_post.return_value = mock_resp

    async def run():
        with patch.object(chat_logger, "httpx") as mock_httpx:
            mock_client = AsyncMock()
            mock_client.post = mock_post
            mock_httpx.AsyncClient.return_value.__aenter__.return_value = mock_client
            await logger_inst._archive_old_files()

    asyncio.run(run())

    mock_post.assert_awaited_once()
    # Verify the URL
    called_kwargs = mock_post.call_args.kwargs
    assert "sourcePath" in called_kwargs["json"]
    assert str(p2.resolve()) == called_kwargs["json"]["sourcePath"]

    # File 2 should be flipped to archived:true
    front2 = _read_front_matter(p2)
    assert front2["archived"] is True
    # File 1 should remain archived:true (unchanged)
    front1 = _read_front_matter(p1)
    assert front1["archived"] is True


def test_archive_skips_today(_tmp_sources):
    """CHAT file with chat_date == today must NOT be archived."""
    logger_inst = ChatLogger()
    today = date.today()
    p = _tmp_sources / f"CHAT_u1_{today.isoformat()}.md"
    p.write_text(
        f"---\narchived: false\nchat_date: '{today.isoformat()}'\nuser_id: u1\n---\nbody\n",
        encoding="utf-8",
    )

    mock_post = AsyncMock()

    async def run():
        with patch.object(chat_logger, "httpx") as mock_httpx:
            mock_client = AsyncMock()
            mock_client.post = mock_post
            mock_httpx.AsyncClient.return_value.__aenter__.return_value = mock_client
            await logger_inst._archive_old_files()

    asyncio.run(run())
    mock_post.assert_not_awaited()
    front = _read_front_matter(p)
    assert front["archived"] is False


def test_record_schedules_archive_only_once_when_running(_tmp_sources):
    """Concurrent record() calls don't spawn overlapping archive scans."""
    logger_inst = ChatLogger()

    # Make _archive_old_files block on a future we control
    block_future = asyncio.Event()

    original_archive = logger_inst._archive_old_files

    async def slow_archive():
        await block_future.wait()

    logger_inst._archive_old_files = slow_archive

    async def run():
        logger_inst.record("u1", "q1", "r1")
        await asyncio.sleep(0)
        assert logger_inst._archive_running is True
        # Many more records — should NOT spawn another archive task
        for i in range(20):
            logger_inst.record("u1", f"q{i+2}", f"r{i+2}")
            await asyncio.sleep(0)
        assert logger_inst._archive_running is True
        block_future.set()
        await asyncio.sleep(0.01)

    asyncio.run(run())
