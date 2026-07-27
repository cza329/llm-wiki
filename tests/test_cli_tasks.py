from wiki_preprocessor import cli_tasks


def test_cmd_help_lists_all_commands():
    """cmd_help 返回包含所有公开命令的字符串。"""
    text = cli_tasks.cmd_help()
    for cmd in ["/help", "/ls", "/check", "/kg", "/fix", "/status", "/quote"]:
        assert cmd in text


def test_cmd_quote_toggle_returns_state_message():
    """cmd_quote_toggle 返回 on/off 状态。"""
    # 初次 toggle（默认 on → off）
    msg1 = cli_tasks.cmd_quote_toggle("u1")
    assert "quote:off" in msg1
    # 再次 toggle（off → on）
    msg2 = cli_tasks.cmd_quote_toggle("u1")
    assert "quote:on" in msg2


def test_cmd_ls_lists_files():
    """cmd_ls 返回源目录下文件列表。"""
    from unittest.mock import patch
    from pathlib import Path

    fake_files = [Path("a.md"), Path("b.mp3")]
    with patch("wiki_preprocessor.cli_tasks._scan_source_files", return_value=fake_files):
        text = cli_tasks.cmd_ls()
    assert "a.md" in text
    assert "b.mp3" in text


# ---- Task 6: async commands ----
import asyncio
from unittest.mock import patch
from wiki_preprocessor.cli_queue import Task


def test_cmd_check_calls_operations_and_formats_report():
    with patch("wiki_preprocessor.cli_tasks.operations") as mock_ops:
        mock_ops.run_lint.return_value = "结构检测ok"
        mock_ops.run_dedup_detection.return_value = ("去重ok", [])
        mock_ops.fix_orphan_pages.return_value = "孤立修复ok"
        mock_ops.enrich_wikilinks_all.return_value = "丰富链接ok"

        async def run():
            t = Task(task_id="t1", user_id="u1", steps=["check"])
            return await cli_tasks.cmd_check(t, {"project_path": "./my_wiki"})

        result = asyncio.run(run())

    assert "结构检测" in result
    assert "语义检测" in result
    assert "实体去重" in result
    assert "修复孤立页面" in result
    assert "丰富链接" in result
    assert "质量检测+修复完成" in result
    assert mock_ops.run_lint.call_count == 2
    assert mock_ops.fix_orphan_pages.call_count == 1
    assert mock_ops.enrich_wikilinks_all.call_count == 1


def test_cmd_fix_without_kg_returns_hint():
    """无 /kg 结果时返回提示。"""
    from wiki_preprocessor import cli_tasks
    cli_tasks._last_kg_result.clear()

    async def run():
        t = Task(task_id="t1", user_id="u-no-kg", steps=["fix"])
        return await cli_tasks.cmd_fix(t, {"project_path": "./my_wiki"})

    result = asyncio.run(run())
    assert "/kg" in result
    assert "请先运行" in result


def test_cmd_fix_with_kg_calls_enrich():
    from wiki_preprocessor import cli_tasks
    cli_tasks._last_kg_result["u-fix"] = "fake kg result"

    with patch("wiki_preprocessor.cli_tasks.operations") as mock_ops:
        mock_ops.enrich_wikilinks_all.return_value = "丰富了5条链接"

        async def run():
            t = Task(task_id="t2", user_id="u-fix", steps=["fix"])
            return await cli_tasks.cmd_fix(t, {"project_path": "./my_wiki"})

        result = asyncio.run(run())

    assert "链接丰富完成" in result
    assert "丰富了5条链接" in result
    mock_ops.enrich_wikilinks_all.assert_called_once()
