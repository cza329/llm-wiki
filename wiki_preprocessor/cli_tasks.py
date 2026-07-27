"""Command executors for the CLI service.

Sync commands return strings immediately.
Async commands are async functions called by TaskQueue.
"""

import asyncio
import logging
from pathlib import Path
from . import operations

logger = logging.getLogger("wiki_preprocessor.cli_tasks")

# per-user quote state (in-memory; persisted by connect)
_quote_state: dict[str, bool] = {}  # user_id -> enabled

# per-user top_k for wiki search (in-memory; default 5)
# Affects how many cited articles the LLM sees + returns to the user.
_top_k: dict[str, int] = {}
_TOP_DEFAULT = 5
_TOP_MIN = 1
_TOP_MAX = 50

# per-user last /kg result cache (for /fix dependency)
# NOTE: Relies on TaskQueue's per-user serialization to avoid races.
# Entries grow with unique user count; acceptable for MVP (bounded by user base).
# Process restart clears this — user must re-run /kg after restart to use /fix.
_last_kg_result: dict[str, str] = {}  # user_id -> kg summary text


def get_quote_state(user_id: str) -> bool:
    return _quote_state.get(user_id, True)


def get_top_k(user_id: str) -> int:
    return _top_k.get(user_id, _TOP_DEFAULT)


_TOP_HINT = "格式异常，正确格式：/top 空格 整数（范围 1-50）"


async def cmd_top(task, context) -> str:
    """Set per-user top_k for wiki search. Range 1-50.
    When N>10, auto-disable quote delivery via connect internal API."""
    raw = (task.arg or "").strip()
    if not raw:
        return _TOP_HINT
    try:
        n = int(raw)
    except ValueError:
        return _TOP_HINT
    if not (_TOP_MIN <= n <= _TOP_MAX):
        return _TOP_HINT

    _top_k[task.user_id] = n

    extra = ""
    if n > 10:
        # Side-effect: ask connect to flip quoteEnabled off for this user.
        ctx = task.notify_context or {}
        api_base = ctx.get("api_base", "")
        if api_base:
            try:
                import httpx
                async with httpx.AsyncClient() as client:
                    await client.post(
                        f"{api_base}/api/internal/quote-off",
                        json={"user_id": task.user_id},
                        timeout=5,
                    )
            except Exception as e:
                logger.warning(f"cmd_top: auto quote-off failed for {task.user_id}: {e}")
        extra = "（已自动关闭引用消息：N>10）"

    return f"top:{n}  （后续搜索返回最多 {n} 条引用）{extra}"


def cmd_help() -> str:
    return (
        "企业知识库 CLI 命令：\n"
        "  /help    显示此帮助\n"
        "  /ls      列出已录入文件\n"
        "  /check   检测质量（结构+语义+去重）并自动修复孤立页面、丰富链接\n"
        "  /kg      构建知识图谱并获取洞见\n"
        "  /fix     基于图谱缺口丰富页面链接（依赖 /kg）\n"
        "  /status  查看任务进度\n"
        "  /quote   切换引用发送模式\n"
        "  /top N   设置搜索返回的引用条数（1-50，默认 5）\n"
        "          例：/top 3、/top 20\n"
        "          当 N>10 时自动关闭引用消息（仍会影响 LLM 可见条数）\n"
    )


def _scan_source_files() -> list[Path]:
    """Scan my_wiki/raw/sources/ for files."""
    sources_dir = Path("./my_wiki/raw/sources")
    if not sources_dir.exists():
        return []
    return [p for p in sources_dir.iterdir() if p.is_file()]


def cmd_ls() -> str:
    files = _scan_source_files()
    if not files:
        return "（暂无已录入文件，请通过微信发送文件或在前端上传）"
    lines = [f"已录入文件 ({len(files)})："]
    for p in sorted(files, key=lambda x: x.name):
        lines.append(f"  - {p.name}")
    return "\n".join(lines)


def cmd_quote_toggle(user_id: str) -> str:
    current = get_quote_state(user_id)
    new_state = not current
    _quote_state[user_id] = new_state
    state_str = "on" if new_state else "off"
    extra = "（引用页面消息已开启）" if new_state else "（引用页面消息已关闭）"
    return f"quote:{state_str}  {extra}"


async def cmd_check(task, context) -> str:
    """Run quality checks AND auto-fix: structural lint, semantic lint, dedup,
    then fix orphan pages and enrich wikilinks across all pages."""
    project_path = context.get("project_path", "./my_wiki")

    structural = await asyncio.to_thread(operations.run_lint, project_path, "structural")
    semantic = await asyncio.to_thread(operations.run_lint, project_path, "semantic")
    # dedup list (candidate merge groups) is intentionally discarded in CLI context;
    # dedup_text already contains the formatted summary suitable for chat output.
    dedup_text, _ = await asyncio.to_thread(operations.run_dedup_detection, project_path)
    orphan_fix = await asyncio.to_thread(operations.fix_orphan_pages, project_path)
    enrich_result = await asyncio.to_thread(operations.enrich_wikilinks_all, project_path)

    return _format_check_report(structural, semantic, dedup_text, orphan_fix, enrich_result)


def _format_check_report(structural: str, semantic: str, dedup: str, orphan_fix: str, enrich: str) -> str:
    return (
        "质量检测+修复完成\n"
        "──────────────\n"
        "【1/5 结构检测】\n"
        f"{structural}\n\n"
        "【2/5 语义检测】\n"
        f"{semantic}\n\n"
        "【3/5 实体去重】\n"
        f"{dedup}\n\n"
        "【4/5 修复孤立页面】\n"
        f"{orphan_fix}\n\n"
        "【5/5 丰富链接】\n"
        f"{enrich}\n"
    )


async def cmd_kg(task, context) -> str:
    """Build knowledge graph and get insights."""
    project_path = context.get("project_path", "./my_wiki")

    # build_graph returns (summary_str, df_or_None); we only need the summary.
    summary, _df = await asyncio.to_thread(operations.build_graph, project_path)
    insights = await asyncio.to_thread(operations.get_graph_insights, project_path)

    _last_kg_result[task.user_id] = summary + "\n" + insights
    return _format_kg_report(summary, insights)


def _format_kg_report(summary: str, insights: str) -> str:
    return (
        "知识图谱已构建\n"
        "──────────────\n"
        f"{summary}\n\n"
        "洞见：\n"
        f"{insights}\n"
    )


async def cmd_fix(task, context) -> str:
    """Enrich wiki links based on /kg results.

    Returns a hint string (not raises) when /kg hasn't run — the user sees this
    in the success notification body. Task is still marked completed.
    """
    if task.user_id not in _last_kg_result:
        return "/fix 依赖 /kg，请先运行/kg"

    project_path = context.get("project_path", "./my_wiki")
    result = await asyncio.to_thread(operations.enrich_wikilinks_all, project_path)
    return f"链接丰富完成\n──────────────\n{result}\n"


def cmd_status_user(task_queue, user_id: str, task_id_filter: str | None = None) -> str:
    """Return status text for user's tasks."""
    if task_id_filter:
        t = task_queue.get_task(task_id_filter)
        if not t or t.user_id != user_id:
            return f"任务 {task_id_filter} 不存在或不属于你"
        return _format_single_task_detail(t)

    tasks = task_queue.get_user_tasks(user_id)
    if not tasks:
        return "无任务。"

    active = [t for t in tasks if t.status in ("queued", "running")]
    finished = [t for t in tasks if t.status in ("completed", "failed", "timeout")]

    lines = []
    if active:
        lines.append(f"进行中任务 ({len(active)}):")
        for t in active:
            lines.append(f"  #{t.task_id}  [{'/'.join(t.steps)}]  {t.status}  步骤 {t.current_step+1}/{len(t.steps)}")
    if finished:
        lines.append(f"\n最近完成 ({len(finished)}, 仅显示最近5条):")
        for t in finished[-5:]:
            lines.append(f"  #{t.task_id}  [{'/'.join(t.steps)}]  {t.status}")
    return "\n".join(lines)


def _format_single_task_detail(t) -> str:
    lines = [
        f"任务 #{t.task_id}",
        f"命令: /{'/'.join(t.steps)}",
        f"状态: {t.status}",
        f"步骤: {t.current_step + 1}/{len(t.steps)}",
    ]
    if t.error:
        lines.append(f"错误: {t.error}")
    if t.result_messages:
        lines.append("\n输出:")
        for i, msg in enumerate(t.result_messages):
            lines.append(f"  [步骤 {i+1}] {msg}")
    return "\n".join(lines)
