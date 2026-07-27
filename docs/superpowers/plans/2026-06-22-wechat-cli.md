# 企业知识库微信 CLI 系统 - 实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 为企业知识库增加 CLI 系统，微信发 `/` 开头消息时作为命令执行（不传 LLM），结果异步回传；前端新增 CLI tab。

**Architecture:** Python 侧新建 `cli_service.py` 挂在现有 FastAPI 上，复用 web_ui 业务函数；per-user asyncio 任务队列；完成后 HTTP 回调 connect，connect 持有微信 sender 负责实际发送。TypeScript 侧在 connect 加命令路由层。

**Tech Stack:** Python 3 / FastAPI / asyncio / pytest；TypeScript / Node.js / node:http；Gradio（前端 CLI tab）。

**设计文档：** `docs/superpowers/specs/2026-06-22-wechat-cli-design.md`

---

## 文件结构总览

### Python（新增/修改）

| 文件 | 责任 | 动作 |
|------|------|------|
| `wiki_preprocessor/operations.py` | 共享业务函数（从 web_ui 抽出） | 新建 |
| `wiki_preprocessor/cli_queue.py` | per-user 任务队列、超时、状态 | 新建 |
| `wiki_preprocessor/cli_tasks.py` | 命令执行器（每命令一个函数） | 新建 |
| `wiki_preprocessor/cli_service.py` | FastAPI 端点 | 新建 |
| `wiki_preprocessor/web_ui.py` | 引用迁移后的函数；新增 CLI tab | 修改 |
| `tests/test_cli_queue.py` | cli_queue 单元测试 | 新建 |
| `tests/test_cli_tasks.py` | cli_tasks 单元测试 | 新建 |
| `tests/test_cli_service.py` | cli_service 集成测试 | 新建 |
| `tests/test_operations.py` | operations 回归测试 | 新建 |

### TypeScript（connect）（新增/修改）

| 文件 | 责任 | 动作 |
|------|------|------|
| `connect/src/cli/types.ts` | 共享类型 | 新建 |
| `connect/src/cli/router.ts` | 命令解析（含链、彩蛋） | 新建 |
| `connect/src/cli/settings.ts` | per-user 设置存储 | 新建 |
| `connect/src/cli/client.ts` | HTTP 调用 cli_service | 新建 |
| `connect/src/cli/notify.ts` | 接收 cli_service 回调的 endpoint | 新建 |
| `connect/src/cli/file-status.ts` | 查询 file_processor 状态 | 新建 |
| `connect/src/cli/router.test.ts` | router 单元测试 | 新建 |
| `connect/src/main.ts` | 集成 router | 修改 |
| `connect/src/glm.ts` | 支持 quoteEnabled 过滤 | 修改 |
| `connect/src/api.ts` | 新增 `/api/internal/cli-notify` endpoint | 修改 |
| `connect/src/file-processor.ts` | 暴露状态查询接口 | 修改 |

---

## 阶段总览

- **阶段 1：Python operations.py 抽离**（Task 1-2）
- **阶段 2：Python cli_queue + cli_tasks 基础**（Task 3-7）
- **阶段 3：Python cli_service FastAPI 端点**（Task 8-10）
- **阶段 4：connect 侧命令路由基础**（Task 11-15）
- **阶段 5：connect 集成到 main.ts**（Task 16-18）
- **阶段 6：命令链支持**（Task 19-20）
- **阶段 7：前端 CLI tab**（Task 21-22）
- **阶段 8：彩蛋 + 边界处理**（Task 23）

---

## 阶段 1：Python operations.py 抽离

### Task 1: 创建 operations.py 并迁移共享函数

**Files:**
- Create: `wiki_preprocessor/operations.py`
- Modify: `wiki_preprocessor/web_ui.py`

- [ ] **Step 1: 创建 operations.py，迁移函数**

将以下函数从 `web_ui.py` 复制到 `operations.py`（保持函数体不变，仅迁移位置）：`_load_runtime_config`、`run_lint`、`fix_orphan_pages`、`run_dedup_detection`、`confirm_dedup_merge`、`enrich_wikilinks_all`、`build_graph`、`get_graph_insights`。

```python
# wiki_preprocessor/operations.py
"""共享业务函数 —— web_ui 与 cli_service 都从此导入。"""

import logging
from pathlib import Path
import yaml

logger = logging.getLogger("wiki_preprocessor.operations")

CONFIG_PATH = Path("config.yaml")


def _load_runtime_config() -> dict:
    """加载运行时配置。"""
    from wiki_preprocessor.config import load_config
    return load_config(CONFIG_PATH if CONFIG_PATH.exists() else None)


def run_lint(project_path, lint_type):
    """Run structural or semantic lint on compiled wiki pages."""
    # ... 从 web_ui.py 完整复制原函数体
    pass


def fix_orphan_pages(project_path):
    """Auto-fix orphan pages by adding links to wiki/index.md."""
    # ... 完整复制
    pass


def run_dedup_detection(project_path):
    """Detect duplicate wiki entities."""
    # ... 完整复制（返回 tuple[str, gr.update] 改为 tuple[str, list]，
    # 因为 cli 端不需要 gr.update；web_ui 端在调用处包装）
    pass


def confirm_dedup_merge(project_path, group_selection, canonical_slug):
    """Merge a dedup group."""
    # ... 完整复制
    pass


def enrich_wikilinks_all(project_path):
    """Enrich wiki links across all pages."""
    # ... 完整复制
    pass


def build_graph(project_path):
    """Build and return knowledge graph summary."""
    # ... 完整复制
    pass


def get_graph_insights(project_path):
    """Get knowledge graph insights."""
    # ... 完整复制
    pass
```

**注意 `run_dedup_detection` 改动**：原函数返回 `(str, gr.update(choices=...))`，剥离 gradio 依赖，改为返回 `(str, list[str])`，其中 list 是 dedup_choices 字符串列表。调用方（web_ui.py）收到 list 后自己包装 `gr.update(choices=...)`。

- [ ] **Step 2: 从 web_ui.py 删除已迁移函数，改为导入**

在 `web_ui.py` 顶部添加：
```python
from wiki_preprocessor.operations import (
    _load_runtime_config,
    run_lint,
    fix_orphan_pages,
    run_dedup_detection as _run_dedup_detection_raw,
    confirm_dedup_merge,
    enrich_wikilinks_all,
    build_graph,
    get_graph_insights,
)
```

删除 web_ui.py 中上述函数的原定义。

包装 `run_dedup_detection` 保留原 gradio 行为：
```python
def run_dedup_detection(project_path):
    """Wraps operations.run_dedup_detection to return gr.update for gradio."""
    import gradio as gr
    text, choices = _run_dedup_detection_raw(project_path)
    return text, gr.update(choices=choices)
```

- [ ] **Step 3: 启动 web_ui 验证未破坏现有功能**

Run: `python -m wiki_preprocessor.web_ui`
Expected: 启动成功，浏览器打开 http://localhost:7860，各 tab 正常加载。手动点击"质量检测"tab 的三个按钮（结构检测、语义检测、扫描重复）和"知识图谱"tab 的"构建图谱"按钮，应正常工作。

- [ ] **Step 4: Commit**

```bash
git add wiki_preprocessor/operations.py wiki_preprocessor/web_ui.py
git commit -m "refactor: extract shared operations from web_ui to operations.py"
```

---

### Task 2: operations.py 回归测试

**Files:**
- Create: `tests/test_operations.py`

- [ ] **Step 1: 写回归测试**

```python
# tests/test_operations.py
"""回归测试：验证从 web_ui 迁移到 operations 的函数仍可调用。"""
from unittest.mock import patch, MagicMock
from wiki_preprocessor import operations


def test_load_runtime_config_returns_dict():
    with patch("wiki_preprocessor.operations.CONFIG_PATH") as mock_path:
        mock_path.exists.return_value = False
        cfg = operations._load_runtime_config()
        assert isinstance(cfg, dict)


def test_run_lint_calls_llm_wiki_api():
    """验证 run_lint 调用 llm_wiki_server 的 lint 端点。"""
    with patch("wiki_preprocessor.operations._load_runtime_config") as mock_cfg, \
         patch("wiki_preprocessor.operations.http_requests.post") as mock_post:
        mock_cfg.return_value = {"llm_wiki": {"api_base": "http://test:1234"}}
        mock_resp = MagicMock()
        mock_resp.json.return_value = {"results": []}
        mock_post.return_value = mock_resp

        result = operations.run_lint("/tmp/proj", "structural")
        assert "未发现问题" in result
        mock_post.assert_called_once()


def test_run_dedup_detection_returns_tuple_str_list():
    """验证 run_dedup_detection 返回 (str, list) 而非 gr.update。"""
    with patch("wiki_preprocessor.operations._load_runtime_config") as mock_cfg, \
         patch("wiki_preprocessor.operations.http_requests.post") as mock_post:
        mock_cfg.return_value = {"llm_wiki": {"api_base": "http://test:1234"}}
        mock_resp = MagicMock()
        mock_resp.json.return_value = {"groups": []}
        mock_post.return_value = mock_resp

        text, choices = operations.run_dedup_detection("/tmp/proj")
        assert isinstance(text, str)
        assert isinstance(choices, list)
```

- [ ] **Step 2: Run tests**

Run: `pytest tests/test_operations.py -v`
Expected: 3 passed

- [ ] **Step 3: Commit**

```bash
git add tests/test_operations.py
git commit -m "test: add regression tests for operations.py"
```

---

## 阶段 2：Python cli_queue + cli_tasks 基础

### Task 3: 定义 Task 数据结构和 TaskQueue 基类

**Files:**
- Create: `wiki_preprocessor/cli_queue.py`
- Create: `tests/test_cli_queue.py`

- [ ] **Step 1: 写失败测试**

```python
# tests/test_cli_queue.py
import asyncio
import pytest
from datetime import datetime
from wiki_preprocessor.cli_queue import Task, TaskQueue


def test_task_creation_minimal():
    t = Task(
        task_id="abc",
        user_id="u1",
        steps=["check"],
    )
    assert t.status == "queued"
    assert t.current_step == 0
    assert t.timeout_seconds > 0


def test_task_queue_enqueue_returns_task_id():
    q = TaskQueue()
    t = Task(task_id="abc", user_id="u1", steps=["check"])
    tid = asyncio.run(q.enqueue(t))
    assert tid == "abc"


def test_task_queue_per_user_isolation():
    """两个用户的任务互不阻塞，同用户串行。"""
    q = TaskQueue()
    order = []

    async def slow_handler(task, context):
        order.append(("start", task.user_id, task.steps[0]))
        await asyncio.sleep(0.05)
        order.append(("end", task.user_id, task.steps[0]))
        return "ok"

    q._step_handlers = {"check": slow_handler, "kg": slow_handler}

    async def run():
        t1 = Task(task_id="t1", user_id="u1", steps=["check"])
        t2 = Task(task_id="t2", user_id="u1", steps=["kg"])  # 同用户，串行
        t3 = Task(task_id="t3", user_id="u2", steps=["check"])  # 异用户，并行
        await q.enqueue(t1)
        await q.enqueue(t2)
        await q.enqueue(t3)
        # 等所有任务完成
        await asyncio.sleep(0.3)

    asyncio.run(run())
    # u1 的两个任务必须按顺序执行（start(t1) 在 end(t1) 之前，然后才 start(t2)）
    u1_events = [e for e in order if e[1] == "u1"]
    u1_start_indices = [i for i, e in enumerate(u1_events) if e[0] == "start"]
    u1_end_indices = [i for i, e in enumerate(u1_events) if e[0] == "end"]
    assert u1_start_indices[0] < u1_end_indices[0] < u1_start_indices[1]
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_cli_queue.py -v`
Expected: FAIL with "ModuleNotFoundError: No module named 'wiki_preprocessor.cli_queue'"

- [ ] **Step 3: 写最小实现**

```python
# wiki_preprocessor/cli_queue.py
"""Per-user asyncio task queue with timeout support."""

import asyncio
import logging
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Callable, Awaitable, Optional

logger = logging.getLogger("wiki_preprocessor.cli_queue")


@dataclass
class Task:
    task_id: str
    user_id: str
    steps: list[str]
    arg: Optional[str] = None
    current_step: int = 0
    status: str = "queued"  # queued | running | completed | failed | timeout
    result_messages: list[str] = field(default_factory=list)
    error: Optional[str] = None
    created_at: datetime = field(default_factory=datetime.now)
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    timeout_seconds: int = 900  # 15min default
    notify_context: Optional[dict] = None

    def to_dict(self) -> dict:
        return {
            "task_id": self.task_id,
            "user_id": self.user_id,
            "steps": self.steps,
            "current_step": self.current_step,
            "status": self.status,
            "result_messages": self.result_messages,
            "error": self.error,
            "created_at": self.created_at.isoformat(),
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
            "arg": self.arg,
        }


# 默认超时（秒），按命令名配置
DEFAULT_TIMEOUTS = {
    "check": 15 * 60,
    "kg": 30 * 60,
    "fix": 60 * 60,
}


def compute_timeout(steps: list[str]) -> int:
    return sum(DEFAULT_TIMEOUTS.get(s, 15 * 60) for s in steps)


StepHandler = Callable[[Task, dict], Awaitable[str]]


class TaskQueue:
    def __init__(self):
        self._user_queues: dict[str, asyncio.Queue] = {}
        self._user_workers: dict[str, asyncio.Task] = {}
        self._tasks: dict[str, Task] = {}
        self._step_handlers: dict[str, StepHandler] = {}
        self._on_complete: Optional[Callable[[Task], Awaitable[None]]] = None

    def register_handler(self, step_name: str, handler: StepHandler) -> None:
        self._step_handlers[step_name] = handler

    def set_completion_callback(self, cb: Callable[[Task], Awaitable[None]]) -> None:
        self._on_complete = cb

    async def enqueue(self, task: Task) -> str:
        if not task.timeout_seconds:
            task.timeout_seconds = compute_timeout(task.steps)
        self._tasks[task.task_id] = task
        if task.user_id not in self._user_queues:
            q: asyncio.Queue = asyncio.Queue()
            self._user_queues[task.user_id] = q
            worker = asyncio.create_task(self._run_user_worker(task.user_id, q))
            self._user_workers[task.user_id] = worker
        await self._user_queues[task.user_id].put(task)
        return task.task_id

    async def _run_user_worker(self, user_id: str, q: asyncio.Queue) -> None:
        while True:
            task = await q.get()
            try:
                await asyncio.wait_for(self._execute_task(task), timeout=task.timeout_seconds)
            except asyncio.TimeoutError:
                task.status = "timeout"
                task.completed_at = datetime.now()
                logger.warning(f"Task {task.task_id} timed out")
                if self._on_complete:
                    await self._on_complete(task)
            except Exception as e:
                task.status = "failed"
                task.error = str(e)[:1000]
                task.completed_at = datetime.now()
                logger.error(f"Task {task.task_id} failed: {e}", exc_info=True)
                if self._on_complete:
                    await self._on_complete(task)
            else:
                task.status = "completed"
                task.completed_at = datetime.now()
                if self._on_complete:
                    await self._on_complete(task)
            q.task_done()

    async def _execute_task(self, task: Task) -> None:
        task.status = "running"
        task.started_at = datetime.now()
        context = {"project_path": "./my_wiki"}
        for i, step in enumerate(task.steps):
            task.current_step = i
            handler = self._step_handlers.get(step)
            if handler is None:
                raise ValueError(f"No handler registered for step: {step}")
            result = await handler(task, context)
            task.result_messages.append(result)

    def get_task(self, task_id: str) -> Optional[Task]:
        return self._tasks.get(task_id)

    def get_user_tasks(self, user_id: str) -> list[Task]:
        return [t for t in self._tasks.values() if t.user_id == user_id]
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_cli_queue.py -v`
Expected: 3 passed

- [ ] **Step 5: Commit**

```bash
git add wiki_preprocessor/cli_queue.py tests/test_cli_queue.py
git commit -m "feat: add per-user asyncio task queue with timeout support"
```

---

### Task 4: 添加链式任务失败的单元测试

**Files:**
- Modify: `tests/test_cli_queue.py`

- [ ] **Step 1: 追加测试**

```python
# 追加到 tests/test_cli_queue.py

def test_chain_executes_steps_in_order():
    """链式任务按顺序执行各步骤。"""
    q = TaskQueue()
    order = []

    async def handler(task, context):
        order.append(task.steps[task.current_step])
        return f"step-{task.steps[task.current_step]}"

    q.register_handler("check", handler)
    q.register_handler("kg", handler)

    async def run():
        t = Task(task_id="chain1", user_id="u1", steps=["check", "kg"])
        await q.enqueue(t)
        await asyncio.sleep(0.2)
        return t

    t = asyncio.run(run())
    assert order == ["check", "kg"]
    assert t.status == "completed"
    assert t.result_messages == ["step-check", "step-kg"]


def test_chain_aborts_on_step_failure():
    """链中某步失败则整链中止。"""
    q = TaskQueue()

    async def failing_handler(task, context):
        raise RuntimeError("boom")

    async def ok_handler(task, context):
        return "ok"

    q.register_handler("check", failing_handler)
    q.register_handler("kg", ok_handler)

    async def run():
        t = Task(task_id="chain2", user_id="u1", steps=["check", "kg"])
        await q.enqueue(t)
        await asyncio.sleep(0.2)
        return t

    t = asyncio.run(run())
    assert t.status == "failed"
    assert "boom" in t.error
    # kg 不应执行
    assert len(t.result_messages) == 0


def test_task_timeout_status():
    """任务超时被标记为 timeout。"""
    q = TaskQueue()

    async def slow_handler(task, context):
        await asyncio.sleep(10)
        return "done"

    q.register_handler("check", slow_handler)

    async def run():
        t = Task(task_id="t-timeout", user_id="u1", steps=["check"], timeout_seconds=1)
        await q.enqueue(t)
        await asyncio.sleep(2)
        return t

    t = asyncio.run(run())
    assert t.status == "timeout"
```

- [ ] **Step 2: Run tests**

Run: `pytest tests/test_cli_queue.py -v`
Expected: 6 passed (3 original + 3 new)

- [ ] **Step 3: Commit**

```bash
git add tests/test_cli_queue.py
git commit -m "test: add chain-execution and timeout tests for cli_queue"
```

---

### Task 5: 创建 cli_tasks.py 实现同步命令处理器

**Files:**
- Create: `wiki_preprocessor/cli_tasks.py`
- Create: `tests/test_cli_tasks.py`

- [ ] **Step 1: 写失败测试**

```python
# tests/test_cli_tasks.py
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_cli_tasks.py -v`
Expected: FAIL with ModuleNotFoundError

- [ ] **Step 3: 写最小实现**

```python
# wiki_preprocessor/cli_tasks.py
"""Command executors for the CLI service.

Sync commands return strings immediately.
Async commands are async functions called by TaskQueue.
"""

import logging
from pathlib import Path
from . import operations

logger = logging.getLogger("wiki_preprocessor.cli_tasks")

# per-user quote state (in-memory; persisted by connect)
_quote_state: dict[str, bool] = {}  # user_id -> enabled

# per-user last /kg result cache (for /fix dependency)
_last_kg_result: dict[str, str] = {}  # user_id -> kg summary text


def get_quote_state(user_id: str) -> bool:
    return _quote_state.get(user_id, True)


def cmd_help() -> str:
    return (
        "企业知识库 CLI 命令：\n"
        "  /help    显示此帮助\n"
        "  /ls      列出已录入文件\n"
        "  /check   执行质量检测（结构+语义+去重）\n"
        "  /kg      构建知识图谱并获取洞见\n"
        "  /fix     基于图谱缺口丰富页面链接（依赖 /kg）\n"
        "  /status  查看任务进度\n"
        "  /quote   切换引用发送模式\n"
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
    """Run quality checks: structural lint, semantic lint, dedup detection."""
    import asyncio
    project_path = context.get("project_path", "./my_wiki")

    structural = await asyncio.to_thread(operations.run_lint, project_path, "structural")
    semantic = await asyncio.to_thread(operations.run_lint, project_path, "semantic")
    dedup_text, _ = await asyncio.to_thread(operations.run_dedup_detection, project_path)

    return _format_check_report(structural, semantic, dedup_text)


def _format_check_report(structural: str, semantic: str, dedup: str) -> str:
    return (
        "质量检测完成\n"
        "──────────────\n"
        "【1/3 结构检测】\n"
        f"{structural}\n\n"
        "【2/3 语义检测】\n"
        f"{semantic}\n\n"
        "【3/3 实体去重】\n"
        f"{dedup}\n"
    )


async def cmd_kg(task, context) -> str:
    """Build knowledge graph and get insights."""
    import asyncio
    project_path = context.get("project_path", "./my_wiki")

    summary = await asyncio.to_thread(operations.build_graph, project_path)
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
    """Enrich wiki links based on /kg results."""
    import asyncio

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
            lines.append(f"  #{t.task_id}  [{('/'.join(t.steps))}]  {t.status}  步骤 {t.current_step+1}/{len(t.steps)}")
    if finished:
        # 只显示最近 5 条已完成任务
        lines.append(f"\n最近完成 ({len(finished)}, 仅显示最近5条):")
        for t in finished[-5:]:
            lines.append(f"  #{t.task_id}  [{('/'.join(t.steps))}]  {t.status}")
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
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_cli_tasks.py -v`
Expected: 3 passed

- [ ] **Step 5: Commit**

```bash
git add wiki_preprocessor/cli_tasks.py tests/test_cli_tasks.py
git commit -m "feat: add sync command executors (help, ls, quote, status)"
```

---

### Task 6: 添加异步命令（check/kg/fix）单元测试

**Files:**
- Modify: `tests/test_cli_tasks.py`

- [ ] **Step 1: 追加测试**

```python
# 追加到 tests/test_cli_tasks.py
import asyncio
from unittest.mock import patch
from wiki_preprocessor.cli_queue import Task


def test_cmd_check_calls_operations_and_formats_report():
    with patch("wiki_preprocessor.cli_tasks.operations") as mock_ops:
        mock_ops.run_lint.return_value = "结构检测ok"
        mock_ops.run_dedup_detection.return_value = ("去重ok", [])

        async def run():
            t = Task(task_id="t1", user_id="u1", steps=["check"])
            return await __import__("wiki_preprocessor.cli_tasks", fromlist=["cmd_check"]).cmd_check(t, {"project_path": "./my_wiki"})

        result = asyncio.run(run())

    assert "结构检测" in result
    assert "语义检测" in result
    assert "实体去重" in result
    assert "质量检测完成" in result
    assert mock_ops.run_lint.call_count == 2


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
```

- [ ] **Step 2: Run tests**

Run: `pytest tests/test_cli_tasks.py -v`
Expected: 6 passed

- [ ] **Step 3: Commit**

```bash
git add tests/test_cli_tasks.py
git commit -m "test: add async command tests (check/kg/fix)"
```

---

## 阶段 3：Python cli_service FastAPI 端点

### Task 7: 创建 cli_service.py FastAPI 端点

**Files:**
- Create: `wiki_preprocessor/cli_service.py`
- Create: `tests/test_cli_service.py`

- [ ] **Step 1: 写失败测试**

```python
# tests/test_cli_service.py
from fastapi.testclient import TestClient
from unittest.mock import patch, MagicMock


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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_cli_service.py -v`
Expected: FAIL with ModuleNotFoundError

- [ ] **Step 3: 写最小实现**

```python
# wiki_preprocessor/cli_service.py
"""FastAPI endpoints for the CLI service.

Endpoints:
- POST /api/cli/dispatch          submit a command (sync returns result, async queues)
- GET  /api/cli/tasks             list user's tasks
- GET  /api/cli/task/{task_id}    task detail
- POST /api/cli/quote/toggle      toggle quote mode
- POST /api/cli/sync              execute sync command (unused by connect, kept for web)
"""

import logging
import re
import uuid
from typing import Optional

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from .cli_queue import Task, TaskQueue, DEFAULT_TIMEOUTS
from . import cli_tasks

logger = logging.getLogger("wiki_preprocessor.cli_service")

KNOWN_COMMANDS = {"help", "ls", "check", "kg", "fix", "status", "quote"}
SYNC_COMMANDS = {"help", "ls", "status", "quote"}


class DispatchRequest(BaseModel):
    user_id: str
    raw_text: str
    notify_context: dict = {}
    arg: Optional[str] = None


class QuoteToggleRequest(BaseModel):
    user_id: str


def _parse_command(raw_text: str) -> dict:
    """Parse raw_text into a command spec.
    
    Returns:
        {"type": "unknown", "cmd": str} |
        {"type": "easter"} |
        {"type": "chain", "commands": list[str], "arg": str | None} |
        {"type": "empty"}  # only "/" or whitespace
    
    Raises:
        ValueError: if parsing fails in unexpected way
    """
    trimmed = raw_text.strip()
    if not trimmed.startswith("/") or trimmed == "/":
        return {"type": "empty"}

    # Easter egg: /9+
    if re.fullmatch(r"/9+", trimmed):
        return {"type": "easter"}

    # Split command part from args
    parts = trimmed[1:].split(None, 1)  # split on first whitespace
    cmd_part = parts[0]
    arg = parts[1] if len(parts) > 1 else None

    cmd_names = [c.lower() for c in cmd_part.split("/") if c]
    if not cmd_names:
        return {"type": "empty"}

    for c in cmd_names:
        if c not in KNOWN_COMMANDS:
            return {"type": "unknown", "cmd": c}

    return {"type": "chain", "commands": cmd_names, "arg": arg}


class CLIService:
    def __init__(self):
        self.queue = TaskQueue()
        self.queue.register_handler("check", cli_tasks.cmd_check)
        self.queue.register_handler("kg", cli_tasks.cmd_kg)
        self.queue.register_handler("fix", cli_tasks.cmd_fix)
        self.queue.set_completion_callback(self._on_task_complete)
        # Track notify_context per task
        self._notify_contexts: dict[str, dict] = {}

    async def _on_task_complete(self, task: Task) -> None:
        """Called when a task finishes; notify connect via HTTP."""
        ctx = task.notify_context or {}
        if not ctx or task.user_id == "web-admin":
            return  # web端不通知
        try:
            import httpx
            async with httpx.AsyncClient() as client:
                await client.post(
                    f"{ctx.get('api_base', '')}/api/internal/cli-notify",
                    json={
                        "userId": ctx.get("from_user_id", task.user_id),
                        "taskId": task.task_id,
                        "status": task.status,
                        "message": self._format_task_result(task),
                        "contextToken": ctx.get("context_token"),
                    },
                    timeout=10,
                )
        except Exception as e:
            logger.warning(f"notify_connect failed for task {task.task_id}: {e}")

    @staticmethod
    def _format_task_result(task: Task) -> str:
        cmd_str = "/".join(task.steps)
        header = f"[任务 #{task.task_id} 完成] /{cmd_str}"
        if task.status == "failed":
            header = f"[任务 #{task.task_id} 失败] /{cmd_str}\n错误: {task.error}"
        elif task.status == "timeout":
            header = f"[任务 #{task.task_id} 超时] /{cmd_str}"
        body = "\n\n".join(task.result_messages) if task.result_messages else ""
        return f"{header}\n\n{body}" if body else header


def register_cli_endpoints(app: FastAPI, svc: CLIService) -> None:
    from typing import Any
    from pydantic import BaseModel

    @app.post("/api/cli/dispatch")
    async def dispatch(req: DispatchRequest):
        parsed = _parse_command(req.raw_text)

        if parsed["type"] == "empty":
            raise HTTPException(status_code=400, detail="空命令")
        if parsed["type"] == "unknown":
            raise HTTPException(status_code=400, detail=f"未知命令: /{parsed['cmd']}，发送 /help 查看可用命令")
        if parsed["type"] == "easter":
            # Easter egg handled by connect; service returns random praise
            import random
            praises = [
                "Praise Tzeentch!",
                "礼赞万变之主！",
                "Praise the Changer of Ways!",
                "赞美万变之主！",
                "Praise the Lord of Change and Wisdom!",
                "司掌嬗变与真知之上主，荣光永驻！",
                "Glory to the Architect of Fate!",
                "命运织造者，宏图万古长存！",
                "Hail the Great Conspirator!",
                "至伟阴谋之主，万界皆入彀中！",
                "Blessed be the Crystal Labyrinth!",
                "水晶迷宫，圣域无疆，迷途即归途！",
                "Knowledge is power, and change is eternal!",
                "真知即权柄，嬗变乃永恒！",
            ]
            return {"status": "completed", "task_id": None, "result": random.choice(praises)}

        # chain
        commands = parsed["commands"]
        arg = parsed["arg"]

        # Sync command: execute immediately, no queue
        if len(commands) == 1 and commands[0] in SYNC_COMMANDS:
            task_id = uuid.uuid4().hex[:8]
            result = _execute_sync(commands[0], req.user_id, arg, svc.queue)
            return {"status": "completed", "task_id": task_id, "result": result}

        # Async command or chain: enqueue
        task_id = uuid.uuid4().hex[:8]
        task = Task(
            task_id=task_id,
            user_id=req.user_id,
            steps=commands,
            arg=arg,
            notify_context=req.notify_context,
        )
        await svc.queue.enqueue(task)
        return {"status": "queued", "task_id": task_id, "result": None}

    @app.get("/api/cli/tasks")
    async def list_tasks(user_id: str):
        tasks = svc.queue.get_user_tasks(user_id)
        return {"tasks": [t.to_dict() for t in tasks]}

    @app.get("/api/cli/task/{task_id}")
    async def task_detail(task_id: str, user_id: str = ""):
        t = svc.queue.get_task(task_id)
        if not t or (user_id and t.user_id != user_id):
            raise HTTPException(status_code=404, detail="任务不存在")
        return t.to_dict()

    @app.post("/api/cli/quote/toggle")
    async def quote_toggle(req: QuoteToggleRequest):
        msg = cli_tasks.cmd_quote_toggle(req.user_id)
        return {"message": msg, "enabled": cli_tasks.get_quote_state(req.user_id)}


def _execute_sync(cmd: str, user_id: str, arg: Optional[str], queue: TaskQueue) -> str:
    """Execute a sync command immediately and return result."""
    if cmd == "help":
        return cli_tasks.cmd_help()
    if cmd == "ls":
        return cli_tasks.cmd_ls()
    if cmd == "quote":
        return cli_tasks.cmd_quote_toggle(user_id)
    if cmd == "status":
        return cli_tasks.cmd_status_user(queue, user_id, arg)
    raise ValueError(f"No sync handler for {cmd}")
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_cli_service.py -v`
Expected: 4 passed

- [ ] **Step 5: Commit**

```bash
git add wiki_preprocessor/cli_service.py tests/test_cli_service.py
git commit -m "feat: add CLI FastAPI service with dispatch/tasks/quote endpoints"
```

---

### Task 8: 把 cli endpoints 挂载到 web_ui FastAPI app

**Files:**
- Modify: `wiki_preprocessor/web_ui.py`

- [ ] **Step 1: 修改 main() 函数，注册 cli endpoints**

在 `web_ui.py` 的 `main()` 函数中，找到 `fastapi_app = FastAPI()` 创建后，在所有现有 endpoint 定义后追加：

```python
# 在 main() 内、gr.mount_gradio_app 调用前
from wiki_preprocessor.cli_service import register_cli_endpoints, CLIService
cli_service = CLIService()
register_cli_endpoints(fastapi_app, cli_service)
```

- [ ] **Step 2: 启动 web_ui 验证端点可访问**

Run: `python -m wiki_preprocessor.web_ui &`
（等待 5 秒）
Run: `curl -s -X POST http://localhost:7860/api/cli/dispatch -H "Content-Type: application/json" -d '{"user_id":"test","raw_text":"/help","notify_context":{}}'`
Expected: 返回 `{"status":"completed","task_id":"...","result":"企业知识库 CLI 命令：..."}`

关闭 web_ui 进程。

- [ ] **Step 3: Commit**

```bash
git add wiki_preprocessor/web_ui.py
git commit -m "feat: mount cli_service endpoints on web_ui FastAPI app"
```

---

## 阶段 4：connect 侧命令路由基础

### Task 9: 创建 connect 共享类型

**Files:**
- Create: `connect/src/cli/types.ts`

- [ ] **Step 1: 写类型定义**

```typescript
// connect/src/cli/types.ts

export const KNOWN_COMMANDS = [
  "help", "ls", "check", "kg", "fix", "status", "quote",
] as const;
export type CommandName = typeof KNOWN_COMMANDS[number];

export const SYNC_COMMANDS = ["help", "ls", "status", "quote"] as const;
export type SyncCommandName = typeof SYNC_COMMANDS[number];

export const PRAISE_TEXTS = [
  "Praise Tzeentch!",
  "礼赞万变之主！",
  "Praise the Changer of Ways!",
  "赞美万变之主！",
  "Praise the Lord of Change and Wisdom!",
  "司掌嬗变与真知之上主，荣光永驻！",
  "Glory to the Architect of Fate!",
  "命运织造者，宏图万古长存！",
  "Hail the Great Conspirator!",
  "至伟阴谋之主，万界皆入彀中！",
  "Blessed be the Crystal Labyrinth!",
  "水晶迷宫，圣域无疆，迷途即归途！",
  "Knowledge is power, and change is eternal!",
  "真知即权柄，嬗变乃永恒！",
];

export type ParsedCommand =
  | { type: "empty" }
  | { type: "unknown"; cmd: string }
  | { type: "easter" }
  | { type: "chain"; commands: CommandName[]; arg: string | null };

export interface UserSettings {
  quoteEnabled: boolean;
}

export interface NotifyPayload {
  userId: string;
  taskId: string;
  status: "completed" | "failed" | "timeout" | "queued" | "running";
  message: string;
  contextToken?: string;
}

export interface DispatchResponse {
  status: "completed" | "queued";
  task_id: string | null;
  result: string | null;
}
```

- [ ] **Step 2: Commit**

```bash
git add connect/src/cli/types.ts
git commit -m "feat: add shared CLI types for connect side"
```

---

### Task 10: 创建命令解析器 router.ts

**Files:**
- Create: `connect/src/cli/router.ts`
- Create: `connect/src/cli/router.test.ts`

- [ ] **Step 1: 写失败测试**

```typescript
// connect/src/cli/router.test.ts
import { strict as assert } from "node:assert";
import { test } from "node:test";
import { tryParseCommand } from "./router.js";

test("plain text returns null", () => {
  assert.equal(tryParseCommand("hello world"), null);
});

test("only slash returns empty", () => {
  assert.deepEqual(tryParseCommand("/"), { type: "empty" });
  assert.deepEqual(tryParseCommand("  /  "), { type: "empty" });
});

test("single /9 is easter", () => {
  assert.deepEqual(tryParseCommand("/9"), { type: "easter" });
  assert.deepEqual(tryParseCommand("/9999"), { type: "easter" });
});

test("unknown command", () => {
  assert.deepEqual(tryParseCommand("/foobar"), { type: "unknown", cmd: "foobar" });
});

test("help lowercased", () => {
  assert.deepEqual(tryParseCommand("/HELP"), {
    type: "chain", commands: ["help"], arg: null,
  });
});

test("help with ignored args", () => {
  assert.deepEqual(tryParseCommand("/help extra args"), {
    type: "chain", commands: ["help"], arg: "extra args",
  });
});

test("chain /ls/check/kg/fix with topic arg", () => {
  assert.deepEqual(tryParseCommand("/ls/check/kg/fix topic with spaces"), {
    type: "chain",
    commands: ["ls", "check", "kg", "fix"],
    arg: "topic with spaces",
  });
});

test("empty segments filtered", () => {
  assert.deepEqual(tryParseCommand("/ls//check"), {
    type: "chain", commands: ["ls", "check"], arg: null,
  });
});

test("unknown command in chain returns unknown", () => {
  assert.deepEqual(tryParseCommand("/ls/foobar/check"), {
    type: "unknown", cmd: "foobar",
  });
});

test("9 mixed with other chars is not easter", () => {
  assert.deepEqual(tryParseCommand("/99a"), { type: "unknown", cmd: "99a" });
});
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd connect && npx tsx --test src/cli/router.test.ts`
Expected: FAIL with "Cannot find module './router.js'"

- [ ] **Step 3: 写实现**

```typescript
// connect/src/cli/router.ts
import { KNOWN_COMMANDS, PRAISE_TEXTS, type ParsedCommand, type CommandName } from "./types.js";

const KNOWN_SET = new Set<string>(KNOWN_COMMANDS);
const EASTER_RE = /^\/9+$/;

export function tryParseCommand(text: string): ParsedCommand | null {
  const trimmed = text.trim();
  if (!trimmed.startsWith("/")) return null;
  if (trimmed === "/") return { type: "empty" };

  // Easter egg: only 9s
  if (EASTER_RE.test(trimmed)) {
    return { type: "easter" };
  }

  // Strip leading "/", split on first whitespace to separate args
  const body = trimmed.slice(1);
  const firstSpaceIdx = body.search(/\s/);
  const cmdPart = firstSpaceIdx >= 0 ? body.slice(0, firstSpaceIdx) : body;
  const arg = firstSpaceIdx >= 0 ? body.slice(firstSpaceIdx + 1).trim() : null;

  // Split cmdPart by "/", filter empty segments
  const cmdNames = cmdPart.split("/").map(c => c.toLowerCase()).filter(c => c.length > 0);
  if (cmdNames.length === 0) return { type: "empty" };

  // Check all known
  for (const c of cmdNames) {
    if (!KNOWN_SET.has(c)) {
      return { type: "unknown", cmd: c };
    }
  }

  return {
    type: "chain",
    commands: cmdNames as CommandName[],
    arg: arg || null,
  };
}

export function randomPraise(): string {
  return PRAISE_TEXTS[Math.floor(Math.random() * PRAISE_TEXTS.length)];
}

export function isSyncChain(commands: string[]): boolean {
  return commands.length === 1 && (["help", "ls", "status", "quote"] as string[]).includes(commands[0]);
}
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd connect && npx tsx --test src/cli/router.test.ts`
Expected: 10 tests passed

- [ ] **Step 5: Commit**

```bash
git add connect/src/cli/router.ts connect/src/cli/router.test.ts
git commit -m "feat: add CLI command parser with chain/easter/unknown support"
```

---

### Task 11: 创建 per-user settings 存储

**Files:**
- Create: `connect/src/cli/settings.ts`

- [ ] **Step 1: 写实现**

```typescript
// connect/src/cli/settings.ts
import { join } from "node:path";
import { loadJson, saveJson } from "../store.js";
import { DATA_DIR } from "../constants.js";
import type { UserSettings } from "./types.js";

const SETTINGS_FILE = join(DATA_DIR, "user_settings.json");
const DEFAULT_SETTINGS: UserSettings = { quoteEnabled: true };

const cache = new Map<string, UserSettings>();

function loadAll(): Record<string, UserSettings> {
  return loadJson<Record<string, UserSettings>>(SETTINGS_FILE, {});
}

function persistAll(): void {
  const obj: Record<string, UserSettings> = {};
  for (const [k, v] of cache.entries()) obj[k] = v;
  saveJson(SETTINGS_FILE, obj);
}

export function getUserSettings(userId: string): UserSettings {
  if (cache.has(userId)) return cache.get(userId)!;
  const all = loadAll();
  const s = all[userId] ?? DEFAULT_SETTINGS;
  cache.set(userId, s);
  return s;
}

export function toggleQuote(userId: string): { enabled: boolean; message: string } {
  const s = getUserSettings(userId);
  s.quoteEnabled = !s.quoteEnabled;
  cache.set(userId, s);
  persistAll();
  return {
    enabled: s.quoteEnabled,
    message: s.quoteEnabled
      ? "quote:on  （引用页面消息已开启）"
      : "quote:off  （引用页面消息已关闭）",
  };
}
```

- [ ] **Step 2: Commit**

```bash
git add connect/src/cli/settings.ts
git commit -m "feat: add per-user settings store with quote toggle"
```

---

### Task 12: 创建 cli_service HTTP 客户端

**Files:**
- Create: `connect/src/cli/client.ts`

- [ ] **Step 1: 写实现**

```typescript
// connect/src/cli/client.ts
import { loadConfig } from "../config.js";
import { logger } from "../logger.js";
import type { DispatchResponse, ParsedCommand } from "./types.js";

function getCliApiBase(): string {
  // web_ui FastAPI serves at port 7860 (same as chat API)
  const config = loadConfig();
  return config.chatApiUrl.replace(/\/api\/chat$/, "");
}

export async function dispatchCommand(
  userId: string,
  parsed: Extract<ParsedCommand, { type: "chain" }>,
  notifyContext: { apiBase: string; contextToken: string; fromUserId: string },
): Promise<DispatchResponse> {
  const rawText = "/" + parsed.commands.join("/") + (parsed.arg ? " " + parsed.arg : "");
  const baseUrl = getCliApiBase();
  
  const res = await fetch(`${baseUrl}/api/cli/dispatch`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      user_id: userId,
      raw_text: rawText,
      notify_context: {
        api_base: notifyContext.apiBase,
        context_token: notifyContext.contextToken,
        from_user_id: notifyContext.fromUserId,
      },
    }),
  });

  if (!res.ok) {
    const text = await res.text();
    throw new Error(`CLI dispatch failed: ${res.status} ${text}`);
  }

  return (await res.json()) as DispatchResponse;
}

export async function toggleQuoteAtService(userId: string): Promise<{ enabled: boolean; message: string }> {
  const baseUrl = getCliApiBase();
  const res = await fetch(`${baseUrl}/api/cli/quote/toggle`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ user_id: userId }),
  });
  if (!res.ok) throw new Error(`Quote toggle failed: ${res.status}`);
  return await res.json();
}

export async function fetchUserTasks(userId: string): Promise<any[]> {
  const baseUrl = getCliApiBase();
  const res = await fetch(`${baseUrl}/api/cli/tasks?user_id=${encodeURIComponent(userId)}`);
  if (!res.ok) throw new Error(`Fetch tasks failed: ${res.status}`);
  const data = await res.json();
  return data.tasks ?? [];
}
```

- [ ] **Step 2: Commit**

```bash
git add connect/src/cli/client.ts
git commit -m "feat: add HTTP client for cli_service"
```

---

### Task 13: 修改 glm.ts 支持 quoteEnabled 过滤

**Files:**
- Modify: `connect/src/glm.ts`

- [ ] **Step 1: 修改 chat() 签名和实现**

替换 `connect/src/glm.ts` 全部内容：

```typescript
import { loadConfig } from "./config.js";
import { logger } from "./logger.js";
import { getUserSettings } from "./cli/settings.js";

export interface ChatResult {
  reply: string;
  citedArticles: Array<{ path: string; title: string; content: string }>;
}

export async function chat(
  message: string,
  history: Array<{ role: string; content: string }>,
  userId?: string,
): Promise<ChatResult> {
  const config = loadConfig();

  if (!config.chatApiUrl) {
    throw new Error("Chat API URL 未配置");
  }

  logger.info("Calling chat API", { messageLength: message.length, historyLength: history.length });

  const res = await fetch(config.chatApiUrl, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message, history }),
  });

  if (!res.ok) {
    const text = await res.text();
    throw new Error(`Chat API error: ${res.status} ${text}`);
  }

  const data = (await res.json()) as any;
  const reply: string = data.reply ?? "";
  let citedArticles = (data.cited_articles ?? []) as ChatResult["citedArticles"];

  // Apply per-user quote filter
  if (userId) {
    const settings = getUserSettings(userId);
    if (!settings.quoteEnabled) {
      citedArticles = [];
    }
  }

  logger.info("Chat API response", { replyLength: reply.length, citedArticles: citedArticles.length });

  return { reply, citedArticles };
}
```

- [ ] **Step 2: Commit**

```bash
git add connect/src/glm.ts
git commit -m "feat: add per-user quoteEnabled filter in chat()"
```

---

### Task 14: 修改 main.ts 中 handleChat 传 userId

**Files:**
- Modify: `connect/src/main.ts`

- [ ] **Step 1: 在 handleChat 中把 userId 传给 chat()**

找到 `connect/src/main.ts` 中的 `handleChat` 函数，将：
```typescript
const { reply, citedArticles } = await chat(userContent, history.slice(0, -1));
```
改为：
```typescript
const { reply, citedArticles } = await chat(userContent, history.slice(0, -1), userId);
```

- [ ] **Step 2: 编译验证**

Run: `cd connect && npm run build`
Expected: TypeScript 编译成功，无错误。

- [ ] **Step 3: Commit**

```bash
git add connect/src/main.ts
git commit -m "feat: pass userId to chat() for quote filtering"
```

---

## 阶段 5：connect 集成到 main.ts

### Task 15: 创建 file-processor 状态查询接口

**Files:**
- Modify: `connect/src/file-processor.ts`

- [ ] **Step 1: 在 FileProcessorQueue 中添加 status 接口**

修改 `connect/src/file-processor.ts`，在 `FileProcessorQueue` class 内添加（不替换原代码，追加方法）：

```typescript
  // 追加到 FileProcessorQueue class 内
  getStatus(): { queued: number; running: number; files: Array<{ filename: string; state: "queued" | "running" }> } {
    return {
      queued: this.queue.length,
      running: this.running,
      files: [
        ...this.queue.map(t => ({ filename: t.filename, state: "queued" as const })),
        // running 任务追踪需要额外字段；此处简化，仅返回 queue 中的
      ],
    };
  }
```

注意：`running` 状态的具体 filename 需要额外记录。修改 `processOne` 方法开头添加：

```typescript
  private runningFiles = new Set<string>();
```

在 `processOne` 开始处 `this.runningFiles.add(task.filename)`；在 `.finally` 块中 `this.runningFiles.delete(task.filename)`。

最终 `getStatus` 改为：

```typescript
  getStatus(): { queued: number; running: number; files: Array<{ filename: string; state: "queued" | "running" }> } {
    return {
      queued: this.queue.length,
      running: this.running,
      files: [
        ...this.queue.map(t => ({ filename: t.filename, state: "queued" as const })),
        ...[...this.runningFiles].map(f => ({ filename: f, state: "running" as const })),
      ],
    };
  }
```

- [ ] **Step 2: Commit**

```bash
git add connect/src/file-processor.ts
git commit -m "feat: expose file-processor status for /status aggregation"
```

---

### Task 16: 创建 notify endpoint 和 dispatchCommand 函数

**Files:**
- Create: `connect/src/cli/notify.ts`
- Modify: `connect/src/api.ts`
- Modify: `connect/src/main.ts`

- [ ] **Step 1: 创建 notify.ts**

```typescript
// connect/src/cli/notify.ts
import { logger } from "../logger.js";
import type { NotifyPayload } from "./types.js";

// userId -> 最近一次 contextToken + sender 回调
interface UserChannel {
  contextToken: string;
  sendText: (text: string) => Promise<void>;
}

const channels = new Map<string, UserChannel>();

export function registerUserChannel(userId: string, contextToken: string, sendText: (text: string) => Promise<void>): void {
  channels.set(userId, { contextToken, sendText });
}

export function getLastContextToken(userId: string): string | undefined {
  return channels.get(userId)?.contextToken;
}

export async function deliverNotify(payload: NotifyPayload): Promise<void> {
  const ch = channels.get(payload.userId);
  if (!ch) {
    logger.warn("No channel registered for notify", { userId: payload.userId, taskId: payload.taskId });
    return;
  }
  try {
    await ch.sendText(payload.message);
  } catch (err) {
    logger.error("Failed to deliver notify", {
      userId: payload.userId,
      taskId: payload.taskId,
      error: err instanceof Error ? err.message : String(err),
    });
  }
}
```

- [ ] **Step 2: 在 api.ts 中添加 /api/internal/cli-notify 端点**

修改 `connect/src/api.ts`，在 `if (pathname === "/api/wechat/status" && req.method === "GET")` 之前添加：

```typescript
      // --- CLI notify endpoint (called by cli_service) ---
      else if (pathname === "/api/internal/cli-notify" && req.method === "POST") {
        const body = await readBody(req);
        const payload = JSON.parse(body) as NotifyPayload;
        await deliverNotify(payload);
        sendJson(res, { ok: true });
      }
```

并在 api.ts 顶部添加 import：
```typescript
import { deliverNotify, type NotifyPayload } from "./cli/notify.js";
```

并在 api.ts 添加 readBody helper（如果还没有）：
```typescript
function readBody(req: IncomingMessage): Promise<string> {
  return new Promise((resolve, reject) => {
    let data = "";
    req.on("data", chunk => data += chunk);
    req.on("end", () => resolve(data));
    req.on("error", reject);
  });
}
```

- [ ] **Step 3: 在 main.ts handleMessage 中注册 channel + 调用 router**

修改 `connect/src/main.ts`。在文件顶部添加 imports：

```typescript
import { tryParseCommand, randomPraise, isSyncChain } from "./cli/router.js";
import { registerUserChannel } from "./cli/notify.js";
import { dispatchCommand, fetchUserTasks } from "./cli/client.js";
import { getUserSettings, toggleQuote as toggleQuoteLocal } from "./cli/settings.js";
import { fileProcessor } from "./file-processor.js";
```

在 `handleMessage` 函数中，在 `try { ... }` 块的最开始（图片/文件分支之前）插入命令路由：

```typescript
    // === CLI 命令路由 ===
    if (userText.startsWith("/")) {
      // 注册/更新该用户的 channel（用于异步回调）
      registerUserChannel(fromUserId, contextToken, ctx.sendText);
      const parsed = tryParseCommand(userText);
      
      if (parsed === null) {
        // 不应该到这里（startsWith / 但不是命令），fallback 到 LLM
      } else if (parsed.type === "empty") {
        // 只有 "/"，按普通文本走 LLM
        await handleChat(ctx, histories);
        return;
      } else if (parsed.type === "unknown") {
        await ctx.sendText(`未知命令: /${parsed.cmd}，发送 /help 查看可用命令`);
        return;
      } else if (parsed.type === "easter") {
        await ctx.sendText(randomPraise());
        return;
      } else {
        // type === "chain"
        try {
          if (parsed.commands.length === 1 && parsed.commands[0] === "quote") {
            // quote: 只更新 connect 本地的 settings（glm.ts 直接读这里）
            // 不调 Python service —— Python 的 _quote_state 仅供 web-admin 显示
            const r = toggleQuoteLocal(fromUserId);
            await ctx.sendText(r.message);
            return;
          }

          const resp = await dispatchCommand(fromUserId, parsed, {
            apiBase: `http://localhost:${API_PORT}`,
            contextToken,
            fromUserId,
          });

          if (resp.status === "completed" && resp.result) {
            await ctx.sendText(resp.result);
          } else if (resp.status === "queued" && resp.task_id) {
            await ctx.sendText(`任务 #${resp.task_id} 已提交，使用 /status 查看进度`);
          }
          return;
        } catch (err) {
          logger.error("CLI dispatch error", { error: err instanceof Error ? err.message : String(err) });
          await ctx.sendText("CLI 服务不可用，请稍后重试");
          return;
        }
      }
    }
    // === CLI 命令路由结束 ===
```

注意：`API_PORT` 已在 `api.ts` 定义（19829），需在 main.ts 中 import 或复制该常量。

在 main.ts 顶部添加：
```typescript
import { API_PORT } from "./api.js";  // 如果 API_PORT 未 export，需要先在 api.ts export
```

如果 api.ts 中 `API_PORT` 没 export，先在 api.ts 改为 `export const API_PORT = 19829;`。

- [ ] **Step 4: 编译验证**

Run: `cd connect && npm run build`
Expected: 编译成功

- [ ] **Step 5: Commit**

```bash
git add connect/src/cli/notify.ts connect/src/api.ts connect/src/main.ts
git commit -m "feat: wire CLI routing into handleMessage with notify channel"
```

---

### Task 17: 实现 /status 的 connect 端聚合

**Files:**
- Modify: `connect/src/cli/client.ts`

- [ ] **Step 1: 修改 dispatchCommand，对 status 命令特殊处理**

在 `connect/src/main.ts` 的 CLI 命令路由段，在 `quote` 分支后添加 `status` 分支（在通用 dispatch 前）：

```typescript
          if (parsed.commands.length === 1 && parsed.commands[0] === "status") {
            // 聚合：file_processor 状态 + cli_service 任务
            const [tasks, fileStatus] = await Promise.all([
              fetchUserTasks(fromUserId).catch(() => []),
              Promise.resolve(fileProcessor.getStatus()),
            ]);
            const lines: string[] = [];
            if (fileStatus.files.length > 0) {
              lines.push(`文件处理 (${fileStatus.files.length}):`);
              for (const f of fileStatus.files) {
                lines.push(`  [文件:${f.filename}]  ${f.state}`);
              }
            }
            const active = (tasks as any[]).filter(t => t.status === "queued" || t.status === "running");
            if (active.length > 0) {
              lines.push(`\nCLI 任务 (${active.length}):`);
              for (const t of active) {
                const stepInfo = t.steps ? `  步骤 ${(t.current_step ?? 0) + 1}/${t.steps.length}` : "";
                lines.push(`  #${t.task_id}  [/${(t.steps || []).join("/")}]  ${t.status}${stepInfo}`);
              }
            }
            if (lines.length === 0) lines.push("无任务。");
            await ctx.sendText(lines.join("\n"));
            return;
          }
```

- [ ] **Step 2: 编译验证**

Run: `cd connect && npm run build`
Expected: 编译成功

- [ ] **Step 3: Commit**

```bash
git add connect/src/main.ts
git commit -m "feat: aggregate file-processor and cli tasks in /status"
```

---

### Task 18: 端到端集成测试

**Files:**
- 无新文件，手动测试

- [ ] **Step 1: 启动服务**

启动两个服务：
- Python: `python -m wiki_preprocessor.web_ui`
- Node: `cd connect && npm start`

预期：两个服务都启动成功。

- [ ] **Step 2: 通过微信测试同步命令**

用微信发送：
1. `/help` → 预期收到命令列表
2. `/ls` → 预期收到文件列表或"暂无"
3. `/quote` → 预期收到 `quote:off...`
4. `/quote` → 预期收到 `quote:on...`
5. `/9` → 预期收到随机赞美文本
6. `/9` → 预期收到随机赞美文本（可能与上面不同）
7. `/unknown` → 预期收到"未知命令"
8. `/` → 预期按普通文本走 LLM

- [ ] **Step 3: 通过微信测试异步命令**

1. `/check` → 预期立即收到"任务 #xxx 已提交"
2. `/status` → 预期看到刚提交的 check 任务（running 或 queued）
3. 等待几分钟，预期收到完成通知（质量检测报告）

- [ ] **Step 4: 测试命令链**

发送 `/check/kg/fix` → 预期：
1. 立即收到"任务 #xxx 已提交"
2. 后续依次完成 check → kg → fix 后收到一条汇总通知

- [ ] **Step 5: Commit**

```bash
# 仅记录手动测试通过，无代码变更
git log -1 --format="%h %s"  # 显示最后一条 commit
```

---

## 阶段 6：命令链支持

### Task 19: 验证 Python 端命令链（已在 Task 3/4 覆盖）

**Files:**
- 无新文件

- [ ] **Step 1: 跑 cli_queue 链式测试**

Run: `pytest tests/test_cli_queue.py::test_chain_executes_steps_in_order tests/test_cli_queue.py::test_chain_aborts_on_step_failure -v`
Expected: 2 passed

确认链式执行在 Python 端已验证（在 Task 4 中实现）。

- [ ] **Step 2: 端到端命令链测试**

通过微信发送 `/check/kg`，预期：
1. 立即收到"任务 #xxx 已提交"
2. check 完成后开始 kg
3. 全部完成后收到一条汇总消息

---

### Task 20: 错误恢复测试

**Files:**
- 无新文件

- [ ] **Step 1: 测试中间步骤失败中止**

构造失败场景：在 Python cli_tasks.py 的 cmd_check 临时改为抛异常（仅测试用，不提交）：

```python
async def cmd_check(task, context):
    raise RuntimeError("test failure")
```

重启 Python 服务，发送 `/check/kg`，预期：
1. 立即收到"任务 #xxx 已提交"
2. 收到失败通知"任务 #xxx 失败，错误: test failure"
3. kg 不应执行

还原 cmd_check。

- [ ] **Step 2: 测试 cli_service 不可达**

停止 Python 服务，微信发送 `/help`，预期收到"CLI 服务不可用，请稍后重试"。

---

## 阶段 7：前端 CLI tab

### Task 21: 在 web_ui.py 添加 CLI tab

**Files:**
- Modify: `wiki_preprocessor/web_ui.py`

- [ ] **Step 1: 在 build_ui 函数中添加 CLI tab**

在 `wiki_preprocessor/web_ui.py` 中找到 `with gr.Tab("LLM 聊天"):` 之前的位置，插入 CLI tab：

```python
            with gr.Tab("CLI"):
                gr.Markdown(
                    "企业知识库 CLI Playground。\n"
                    "输入命令（如 `/check` 或 `/ls/kg/fix`），点击执行。\n\n"
                    "支持命令：/help、/ls、/check、/kg、/fix、/status、/quote"
                )
                cli_input = gr.Textbox(
                    label="命令输入",
                    placeholder="输入命令，如 /check",
                    scale=3,
                )
                cli_run_btn = gr.Button("执行", variant="primary")
                cli_task_refresh_btn = gr.Button("刷新任务列表", variant="secondary")
                
                gr.Markdown("### 任务列表")
                cli_task_list = gr.Textbox(
                    label="当前任务",
                    lines=8,
                    interactive=False,
                    value="（加载中...）",
                )
                
                gr.Markdown("### 输出")
                cli_output = gr.Textbox(
                    label="输出",
                    lines=15,
                    interactive=False,
                    placeholder="命令输出将显示在此处",
                )

                def cli_execute(command: str):
                    import requests as http_requests
                    try:
                        resp = http_requests.post(
                            "http://localhost:7860/api/cli/dispatch",
                            json={
                                "user_id": "web-admin",
                                "raw_text": command,
                                "notify_context": {},
                            },
                            timeout=30,
                        )
                        data = resp.json()
                        if resp.status_code != 200:
                            return f"错误: {data.get('detail', resp.text)}"
                        if data.get("status") == "completed":
                            return data.get("result", "")
                        elif data.get("status") == "queued":
                            return f"任务 #{data.get('task_id')} 已提交，使用 /status 或刷新查看进度"
                        else:
                            return f"未知响应: {data}"
                    except Exception as e:
                        return f"执行失败: {e}"

                def cli_refresh_tasks():
                    import requests as http_requests
                    try:
                        resp = http_requests.get(
                            "http://localhost:7860/api/cli/tasks",
                            params={"user_id": "web-admin"},
                            timeout=10,
                        )
                        data = resp.json()
                        tasks = data.get("tasks", [])
                        if not tasks:
                            return "无任务。"
                        lines = []
                        for t in tasks[-10:]:  # 最近10条
                            status = t.get("status", "?")
                            cmds = "/" + "/".join(t.get("steps", []))
                            lines.append(f"  #{t.get('task_id')}  [{cmds}]  {status}")
                        return "\n".join(lines)
                    except Exception as e:
                        return f"加载失败: {e}"

                cli_run_btn.click(
                    fn=cli_execute,
                    inputs=[cli_input],
                    outputs=[cli_output],
                ).then(
                    fn=cli_refresh_tasks,
                    inputs=[],
                    outputs=[cli_task_list],
                )
                cli_task_refresh_btn.click(
                    fn=cli_refresh_tasks,
                    inputs=[],
                    outputs=[cli_task_list],
                )
```

- [ ] **Step 2: 启动 web_ui 验证**

Run: `python -m wiki_preprocessor.web_ui`
Expected: 浏览器打开 http://localhost:7860，"CLI" tab 可见。

手动测试：
1. 在 CLI tab 输入 `/help`，点击"执行"，输出区显示命令列表
2. 点击"刷新任务列表"，任务列表显示空
3. 输入 `/check`，点击"执行"，输出显示"任务 #xxx 已提交"
4. 点击"刷新任务列表"，看到刚提交的 check 任务

关闭服务。

- [ ] **Step 3: Commit**

```bash
git add wiki_preprocessor/web_ui.py
git commit -m "feat: add CLI playground tab in web_ui"
```

---

### Task 22: 前端 CLI tab 定时刷新

**Files:**
- Modify: `wiki_preprocessor/web_ui.py`

- [ ] **Step 1: 给任务列表添加自动刷新（gr.Timer）**

在 Task 21 的 CLI tab 代码中，在 `cli_task_refresh_btn` 之后添加：

```python
                cli_timer = gr.Timer(value=5, active=False)
                cli_timer.tick(
                    fn=cli_refresh_tasks,
                    inputs=[],
                    outputs=[cli_task_list],
                )

                # 修改 cli_execute 使其在提交后激活 timer
                def cli_execute_with_timer(command: str):
                    result = cli_execute(command)
                    return result, gr.Timer(active=True)
                
                cli_run_btn.click(
                    fn=cli_execute_with_timer,
                    inputs=[cli_input],
                    outputs=[cli_output, cli_timer],
                )
                # 同时保留原来的 .then 刷新
```

注意：上面的代码会与 Task 21 的 `cli_run_btn.click` 冲突。实际修改时，把 Task 21 的 `cli_run_btn.click` 改为上面的版本（返回 tuple），并把原 `.then` 中的 `cli_refresh_tasks` 改为依赖 timer。

- [ ] **Step 2: 启动验证**

Run: `python -m wiki_preprocessor.web_ui`
测试：
1. 输入 `/check`，点击"执行"
2. 任务列表每 5 秒自动刷新
3. 几分钟后任务完成，状态从 running 变为 completed

- [ ] **Step 3: Commit**

```bash
git add wiki_preprocessor/web_ui.py
git commit -m "feat: auto-refresh task list in CLI tab"
```

---

## 阶段 8：彩蛋 + 边界处理

### Task 23: 边界情况测试和补强

**Files:**
- Modify: `tests/test_cli_queue.py`
- Modify: `connect/src/cli/router.test.ts`

- [ ] **Step 1: Python 端补强彩蛋和边界测试**

```python
# 追加到 tests/test_cli_service.py
def test_parse_easter_one_nine():
    from wiki_preprocessor.cli_service import _parse_command
    assert _parse_command("/9") == {"type": "easter"}
    assert _parse_command("/99999") == {"type": "easter"}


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
```

- [ ] **Step 2: 运行所有 Python 测试**

Run: `pytest tests/test_cli_queue.py tests/test_cli_tasks.py tests/test_cli_service.py tests/test_operations.py -v`
Expected: All passed

- [ ] **Step 3: TypeScript 端补强彩蛋和边界测试**

已在 Task 10 的 router.test.ts 中覆盖（test "9 mixed with other chars is not easter" 和 "only slash returns empty"）。

Run: `cd connect && npx tsx --test src/cli/router.test.ts`
Expected: All passed

- [ ] **Step 4: Commit**

```bash
git add tests/test_cli_service.py
git commit -m "test: add edge-case tests for command parser"
```

---

## 自审清单（writer 自检）

### Spec 覆盖检查

| Spec 要求 | 对应 Task |
|---------|----------|
| `/help` | Task 5 (cmd_help), Task 7 (dispatch) |
| `/ls` | Task 5 (cmd_ls), Task 7 |
| `/check` (3 步) | Task 5/6 (cmd_check), Task 4 (链式) |
| `/kg` | Task 5/6 (cmd_kg) |
| `/fix` 依赖 /kg | Task 5/6 (cmd_fix + _last_kg_result) |
| `/status` 聚合 | Task 15 (file-processor status), Task 17 (聚合逻辑) |
| `/quote` toggle | Task 5 (cmd_quote_toggle), Task 11 (settings), Task 13 (glm filter), Task 16 (本地+service 同步) |
| `/9+` 彩蛋 | Task 9 (PRAISE_TEXTS), Task 10 (router), Task 16 (main.ts 分支), Task 7 (service 分支) |
| 命令链 `/cmd1/cmd2` | Task 3/4 (queue), Task 10 (router), Task 16 (dispatch) |
| 边界：只有 `/` 不视为命令 | Task 10 (empty 分支), Task 16 (handleMessage 分支) |
| 边界：大小写归一化 | Task 10, Task 23 |
| 边界：空段过滤 | Task 10, Task 23 |
| 异步通知 connect | Task 7 (_on_task_complete), Task 16 (notify.ts + api.ts endpoint) |
| 前端 CLI tab | Task 21, Task 22 |
| context_token 过期兜底 | Task 7 (notify 失败 warning log) |

### Placeholder 扫描

- 无 "TBD"、"TODO"、"implement later"
- 每个步骤都有具体代码
- 测试代码完整

### 类型一致性

- `Task.task_id` / `task.task_id` — Python 和 TS 两端都用小写下划线一致
- `DispatchResponse.status` 取值 "completed" \| "queued" — TS 端与 Python 端一致
- `ParsedCommand` 类型在 TS 端的 union 与 Python `_parse_command` 的 dict 返回值结构对齐
- `SYNC_COMMANDS` 在两端定义一致：help/ls/status/quote
- `/quote` 的 source of truth：connect 的 settings.ts（glm.ts 直接读这里）；Python 端 `_quote_state` 仅供 web-admin 显示，不影响 WeChat 用户行为

### 自审中已修复的问题

1. **/quote 状态双写不一致**：原 Task 16 调用 `toggleQuoteAtService`（更新 Python `_quote_state`），但 glm.ts 读的是 connect 的 settings.ts。已改为调用本地 `toggleQuoteLocal`，确保 source of truth 一致。
2. **cli_queue 超时检查伪代码误导**：原超时靠手动 `if elapsed > timeout`，已删除（超时统一靠 `asyncio.wait_for`）。

### 风险点

1. **Gradio 版本兼容**：`gr.Timer` 需要 gradio>=4.0，当前项目使用 gradio 应该支持。若不支持，Task 22 可降级为手动刷新按钮。
2. **port 冲突**：`API_PORT=19829` 需在 main.ts 中 import；若 api.ts 没 export，需先 export。
3. **Python 测试中的 mock**：`test_cmd_check_calls_operations_and_formats_report` 中 mock 了整个 `operations` 模块，确保 mock 不影响其他测试。
4. **connect 单元测试**：使用 `node:test` 而非 jest，确保 `npx tsx --test` 可用。

---

## 执行顺序建议

Task 1-23 按序执行。每个 Task 完成后 commit。

若使用 subagent-driven-development，每个 Task 派一个 subagent，并在 Task 之间 review 代码。

若使用 inline execution，按阶段批量执行（每阶段 5-10 个 Task），阶段间 checkpoint review。
