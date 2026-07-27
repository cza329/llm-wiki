import pytest
from fastapi.testclient import TestClient
from unittest.mock import patch, MagicMock

from wiki_preprocessor import cli_tasks


@pytest.fixture(autouse=True)
def _clear_cli_tasks_state():
    """Clear module-level state between tests to prevent leakage."""
    cli_tasks._quote_state.clear()
    cli_tasks._last_kg_result.clear()
    yield


def _build_app():
    """Helper: build a fresh FastAPI app with cli endpoints registered."""
    from fastapi import FastAPI
    from wiki_preprocessor.cli_service import register_cli_endpoints, CLIService
    app = FastAPI()
    svc = CLIService()
    register_cli_endpoints(app, svc)
    return app, svc


def test_dispatch_unknown_command_returns_400():
    app, svc = _build_app()
    client = TestClient(app)
    resp = client.post("/api/cli/dispatch", json={
        "user_id": "u1",
        "raw_text": "/unknown",
        "notify_context": {},
    })
    assert resp.status_code == 400
    assert "未知命令" in resp.json()["detail"]


def test_dispatch_sync_help_returns_inline():
    """/help 是同步命令，dispatch 立即返回结果。"""
    app, svc = _build_app()
    client = TestClient(app)
    resp = client.post("/api/cli/dispatch", json={
        "user_id": "u1",
        "raw_text": "/help",
        "notify_context": {},
    })
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "completed"
    assert "/check" in data["result"]
    assert data["task_id"]  # 仍分配了 task_id


def test_dispatch_async_check_returns_queued():
    """/check 是异步命令，dispatch 返回 queued 状态。"""
    app, svc = _build_app()
    client = TestClient(app)
    resp = client.post("/api/cli/dispatch", json={
        "user_id": "u1",
        "raw_text": "/check",
        "notify_context": {"api_base": "http://test:9999"},
    })
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "queued"
    assert data["task_id"]


def test_quote_toggle_endpoint():
    app, svc = _build_app()
    client = TestClient(app)
    resp = client.post("/api/cli/quote/toggle", json={"user_id": "u1"})
    assert resp.status_code == 200
    assert "quote:" in resp.json()["message"]


def test_dispatch_chain_check_kg_returns_queued():
    """命令链 /check/kg 应返回 queued 状态。"""
    app, svc = _build_app()
    client = TestClient(app)
    resp = client.post("/api/cli/dispatch", json={
        "user_id": "u-chain",
        "raw_text": "/check/kg",
        "notify_context": {},
    })
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "queued"
    assert data["task_id"]


def test_dispatch_easter_egg_returns_praise():
    """/999 应返回 easter egg 文本。"""
    app, svc = _build_app()
    client = TestClient(app)
    resp = client.post("/api/cli/dispatch", json={
        "user_id": "u1",
        "raw_text": "/999",
        "notify_context": {},
    })
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "completed"
    assert isinstance(data["result"], str)
    assert len(data["result"]) > 0


def test_dispatch_easter_egg_all_digits():
    """/8 /7 /6 standalone also return text from their respective lists."""
    from wiki_preprocessor.cli_service import _EASTER_TEXTS
    app, svc = _build_app()
    client = TestClient(app)
    for digit, texts in _EASTER_TEXTS.items():
        resp = client.post("/api/cli/dispatch", json={
            "user_id": f"u-easter-{digit}",
            "raw_text": f"/{digit}{digit}{digit}",
            "notify_context": {},
        })
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "completed"
        assert data["result"] in texts, f"digit {digit}: {data['result']!r} not in list"


def test_list_tasks_endpoint():
    """GET /api/cli/tasks 返回用户任务列表。"""
    app, svc = _build_app()
    client = TestClient(app)
    # 先提交一个异步任务
    client.post("/api/cli/dispatch", json={
        "user_id": "u-list",
        "raw_text": "/check",
        "notify_context": {},
    })
    # 查询
    resp = client.get("/api/cli/tasks", params={"user_id": "u-list"})
    assert resp.status_code == 200
    data = resp.json()
    assert "tasks" in data
    assert len(data["tasks"]) >= 1
    assert data["tasks"][0]["user_id"] == "u-list"


def test_dispatch_chain_with_sync_command_completes():
    """Regression: /ls/help in a chain must not fail with 'No handler registered for step: ls'.

    Sync commands (help/ls/quote/status) bypass the queue when invoked alone,
    but in a chain they go through TaskQueue — which needs handlers registered
    for them too.
    """
    import asyncio
    app, svc = _build_app()
    client = TestClient(app)
    resp = client.post("/api/cli/dispatch", json={
        "user_id": "u-sync-chain",
        "raw_text": "/ls/help",
        "notify_context": {},
    })
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "queued"
    task_id = data["task_id"]

    # Wait for the queue worker to process
    async def _wait():
        for _ in range(50):
            t = svc.queue.get_task(task_id)
            if t and t.status in ("completed", "failed", "timeout"):
                return t
            await asyncio.sleep(0.1)
        return svc.queue.get_task(task_id)

    t = asyncio.run(_wait())
    assert t is not None, "Task not found"
    assert t.status == "completed", f"Expected completed, got {t.status}: {t.error}"
    assert len(t.result_messages) == 2
    assert "已录入文件" in t.result_messages[0] or "暂无" in t.result_messages[0]
    assert "/check" in t.result_messages[1]


def test_parse_chain_normalizes_easter_segment():
    """/9 in a chain normalizes to canonical "9" step (not unknown)."""
    from wiki_preprocessor.cli_service import _parse_command
    parsed = _parse_command("/9/ls/help")
    assert parsed["type"] == "chain"
    assert parsed["commands"] == ["9", "ls", "help"]


def test_parse_chain_normalizes_multi_nine_segment():
    """/99 in a chain also normalizes to canonical "9"."""
    from wiki_preprocessor.cli_service import _parse_command
    parsed = _parse_command("/99/ls")
    assert parsed["type"] == "chain"
    assert parsed["commands"] == ["9", "ls"]


def test_dispatch_chain_with_easter_completes():
    """Regression: /9 in a chain must complete, not fail with 'No handler registered for step: 9'."""
    import asyncio
    app, svc = _build_app()
    client = TestClient(app)
    resp = client.post("/api/cli/dispatch", json={
        "user_id": "u-easter-chain",
        "raw_text": "/9/ls",
        "notify_context": {},
    })
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "queued"
    task_id = data["task_id"]

    async def _wait():
        for _ in range(50):
            t = svc.queue.get_task(task_id)
            if t and t.status in ("completed", "failed", "timeout"):
                return t
            await asyncio.sleep(0.1)
        return svc.queue.get_task(task_id)

    t = asyncio.run(_wait())
    assert t is not None, "Task not found"
    assert t.status == "completed", f"Expected completed, got {t.status}: {t.error}"
    assert len(t.result_messages) == 2
    # First step is praise text — verify it's non-empty and not an error
    assert t.result_messages[0] and "Praise" not in t.result_messages[0] or len(t.result_messages[0]) > 5


def test_parse_easter_one_nine():
    from wiki_preprocessor.cli_service import _parse_command
    assert _parse_command("/9") == {"type": "easter", "digit": "9"}
    assert _parse_command("/99999") == {"type": "easter", "digit": "9"}


def test_parse_easter_other_digits():
    """/8 /7 /6 standalone easter eggs."""
    from wiki_preprocessor.cli_service import _parse_command
    assert _parse_command("/8") == {"type": "easter", "digit": "8"}
    assert _parse_command("/88888") == {"type": "easter", "digit": "8"}
    assert _parse_command("/7") == {"type": "easter", "digit": "7"}
    assert _parse_command("/6666") == {"type": "easter", "digit": "6"}


def test_parse_chain_normalizes_other_easter_digits():
    """/8 /7 /6 in chains normalize to canonical single-digit steps."""
    from wiki_preprocessor.cli_service import _parse_command
    assert _parse_command("/88/ls")["commands"] == ["8", "ls"]
    assert _parse_command("/ls/77/help")["commands"] == ["ls", "7", "help"]
    assert _parse_command("/666/check")["commands"] == ["6", "check"]


def test_parse_easter_unknown_digit():
    """Non-easter digit like /55 is unknown command."""
    from wiki_preprocessor.cli_service import _parse_command
    assert _parse_command("/55") == {"type": "unknown", "cmd": "55"}


def test_parse_easter_not_mixed():
    from wiki_preprocessor.cli_service import _parse_command
    assert _parse_command("/99a") == {"type": "unknown", "cmd": "99a"}


def test_parse_only_slash_is_empty():
    from wiki_preprocessor.cli_service import _parse_command
    assert _parse_command("/") == {"type": "empty"}
    assert _parse_command("  /  ") == {"type": "empty"}


def test_parse_normalizes_case():
    from wiki_preprocessor.cli_service import _parse_command
    parsed = _parse_command("/HELP")
    assert parsed["type"] == "chain"
    assert parsed["commands"] == ["help"]


def test_parse_chain_filters_empty_segments():
    from wiki_preprocessor.cli_service import _parse_command
    parsed = _parse_command("/ls//check")
    assert parsed["commands"] == ["ls", "check"]


def test_parse_chain_with_arg():
    from wiki_preprocessor.cli_service import _parse_command
    parsed = _parse_command("/status abc123")
    assert parsed["commands"] == ["status"]
    assert parsed["arg"] == "abc123"


def test_cmd_kg_handles_tuple_return_from_build_graph():
    """Regression: build_graph returns (summary, df), not str.

    Previously cmd_kg did `summary = build_graph(...)` then `summary + "\n" + insights`,
    which raised 'can only concatenate tuple (not "str") to tuple' at runtime.
    """
    import asyncio
    from wiki_preprocessor import cli_tasks
    from wiki_preprocessor.cli_tasks import _last_kg_result

    fake_summary = "图谱构建完成：3 节点"
    fake_insights_text = "惊喜关联: A ↔ B"

    def fake_build_graph(project_path):
        return fake_summary, None  # tuple, like the real function

    def fake_insights(project_path):
        return fake_insights_text

    # Patch the operations module attrs that cli_tasks imports at call time
    from wiki_preprocessor import operations as ops_mod
    orig_build = ops_mod.build_graph
    orig_insights = ops_mod.get_graph_insights
    ops_mod.build_graph = fake_build_graph
    ops_mod.get_graph_insights = fake_insights
    try:
        async def run():
            class FakeTask:
                user_id = "u-kg-regression"
            return await cli_tasks.cmd_kg(FakeTask(), {"project_path": "./my_wiki"})

        result = asyncio.run(run())
        assert isinstance(result, str), f"cmd_kg must return str, got {type(result)}"
        assert fake_summary in result
        assert fake_insights_text in result
        # _last_kg_result should hold concatenated str (for /fix to consume)
        cached = _last_kg_result.get("u-kg-regression")
        assert isinstance(cached, str), f"cached value must be str, got {type(cached)}"
        assert fake_summary in cached and fake_insights_text in cached
    finally:
        ops_mod.build_graph = orig_build
        ops_mod.get_graph_insights = orig_insights
        _last_kg_result.pop("u-kg-regression", None)
