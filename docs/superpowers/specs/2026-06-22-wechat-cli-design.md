# 企业知识库微信 CLI 系统 - 设计文档

**版本：** v1.0
**创建日期：** 2026-06-22
**文档性质：** 架构设计文档

---

## 1. 目标与背景

### 1.1 目标

为企业知识库系统增加 CLI（命令行接口），支持以下入口：

1. **微信**：用户在企业知识库的微信会话中发送以 `/` 开头的消息时，视为 CLI 命令直接执行，不传给 LLM；执行结果通过微信回复。
2. **Web UI**：在前端新增"CLI"tab 作为命令 playground。

### 1.2 设计原则

- **所有微信用户都能使用全部 CLI 命令**，不做权限分级。
- **异步执行**：耗时命令（/check、/kg、/fix）立即返回"任务已提交"，完成后通过微信异步通知。
- **按用户并行、同用户串行**：不同用户的任务互不影响；同一用户的任务按 FIFO 串行。
- **分层响应**：简单命令（/help、/ls、/status、/quote）简洁；复杂命令（/check、/kg、/fix）详细。
- **YAGNI**：不做权限/审计/持久化任务历史等额外功能，MVP 优先。

### 1.3 命令清单

| 命令 | 模式 | 超时 | 说明 |
|------|------|------|------|
| `/help` | 同步 | — | 列出全部命令 |
| `/ls` | 同步 | — | 列出已录入文件 |
| `/check` | 异步 | 15min | 质量检测（结构+语义+去重） |
| `/kg` | 异步 | 30min | 构建知识图谱+洞见 |
| `/fix` | 异步 | 60min | 链接丰富；依赖 /kg 结果 |
| `/status [taskId]` | 同步 | — | 查看任务进度（含文件处理+CLI任务） |
| `/quote` | 同步 | — | 切换引用模式（默认 on） |
| `/9+` | 同步 | — | 彩蛋（不在 /help 中显示） |
| `cmd1/cmd2/...` | 异步链 | 各步超时之和 | 串行执行命令链 |

---

## 2. 系统架构

### 2.1 组件划分

```
┌──────────────────────────────────────────────────────────────┐
│  微信（用户消息）                                                │
└────────────────────────┬─────────────────────────────────────┘
                         ▼
┌──────────────────────────────────────────────────────────────┐
│  connect (Node.ts) — 已有                                      │
│  ├─ monitor 监听微信消息                                        │
│  ├─ file_processor 文件处理队列（已存在，保持不变）               │
│  └─ 【新增】cli_router 命令路由层                                │
│      ├─ 文本以 / 开头 → 解析命令+参数 → 调用 CLI 服务 HTTP API   │
│      └─ 普通文本 → 走现有 LLM 流程（不变）                        │
└────────────────────────┬─────────────────────────────────────┘
                         ▼ HTTP
┌──────────────────────────────────────────────────────────────┐
│  cli_service (Python 新模块) — 挂在 web_ui 的 FastAPI 下        │
│  ├─ POST /api/cli/dispatch       接收命令+用户ID，入队           │
│  ├─ GET  /api/cli/tasks          查询某用户全部任务              │
│  ├─ GET  /api/cli/task/{id}      查询单任务详情                  │
│  ├─ POST /api/cli/quote/toggle   切换引用模式                    │
│  └─ 命令执行器（asyncio + per-user task queue）                  │
│      ├─ per-user FIFO 队列                                       │
│      ├─ 每任务独立 timeout（可配置）                              │
│      └─ 完成后回调 connect 的 sendText（HTTP webhook）            │
└──────────────────────────────────────────────────────────────┘
```

### 2.2 关键设计决策

1. **CLI 服务复用现有 FastAPI**：与 web_ui 同进程，直接调用 Python 函数，无跨进程开销。
2. **回写机制**：CLI 服务通过 HTTP 调用 connect 的内部 endpoint（`POST /api/internal/cli-notify`），connect 负责实际发送微信消息——保持"只有 connect 持有微信 sender"的边界。
3. **用户身份**：用微信 `from_user_id` 作为唯一标识；per-user 队列+per-user 配置（如 quote 模式）。
4. **Web 端用户**：固定 `web-admin` 身份，与微信用户身份隔离。

### 2.3 模块边界（单一职责）

| 模块 | 职责 | 依赖 |
|------|------|------|
| `connect/src/cli/router.ts` | 命令解析（含命令链、彩蛋）、HTTP 转发、回调接收 | connect 的 sender |
| `wiki_preprocessor/cli_service.py` | FastAPI 端点、任务管理 API | cli_queue、cli_tasks |
| `wiki_preprocessor/cli_queue.py` | per-user 任务队列、超时控制、状态查询 | — |
| `wiki_preprocessor/cli_tasks.py` | 命令执行器（每命令一个 async 函数） | operations.py |
| `wiki_preprocessor/operations.py` | 共享业务函数（从 web_ui 抽出） | llm_wiki_server |

---

## 3. 命令规范

### 3.1 命令定义

#### `/help` —— 帮助
- 无参数
- 列出全部命令（不含彩蛋）

#### `/ls` —— 文件列表
- 无参数
- 列出 `my_wiki/raw/sources/` 中所有源文件，标注处理状态

#### `/check` —— 质量检测（异步，15min 超时）
- 无参数
- 自动顺序执行3个子步骤（复用前端"质量检测"tab全部功能）：

| 步骤 | 复用函数 | 行为 |
|------|---------|------|
| 1. 结构检测 | `run_lint(path, "structural")` | 孤立页面、死链（无LLM） |
| 2. 语义检测 | `run_lint(path, "semantic")` | 矛盾、过时、缺失（LLM驱动） |
| 3. 实体去重 | `run_dedup_detection(path)` | 同名/近义实体（仅报告，不合并） |

报告格式：
```
质量检测完成
──────────────
【1/3 结构检测】
  ✅ 未发现孤立页面
  ⚠️ 3 条死链
     - /wiki/strategy/geo-v2.md ← 4处引用
     ...

【2/3 语义检测】
  ⚠️ 2 处矛盾信息
     - [矛盾] /wiki/product/geo.md "定价199/月"
       vs /wiki/product/pricing.md "定价299/月"
  ...

【3/3 实体去重】
  ⚠️ 检测到 2 组潜在重复（合并请使用前端 UI）
     - [GEO, GEO服务, 智能GEO] 
     ...
```

#### `/kg` —— 知识图谱+洞见（异步，30min 超时）
- 无参数
- 复用 `build_graph` + `get_graph_insights`
- 结果缓存供 /fix 查询

完成通知：
```
知识图谱已构建
──────────────
节点: 156, 边: 432, 社区: 8

关键洞见 (5):
1. [社区A] ...
2. ...
```

#### `/fix` —— 链接丰富（异步，60min 超时）
- 无参数（带参数将被忽略，未来可支持指定主题）
- **依赖 /kg**：检查最近一次 /kg 结果
  - 有 /kg 结果 → 调用 `enrich_wikilinks_all` 自动丰富所有页面链接
  - 无 /kg 结果 → 立即返回 "/fix 依赖 /kg，请先运行/kg"

完成通知：
```
链接丰富完成
──────────────
已扫描页面: 156
新增链接: 47 条
更新页面: 23 个

Top 5 新增链接页面:
  - /wiki/concept/geo.md  (+8)
  - /wiki/strategy/cost.md  (+5)
  ...
```

#### `/status [taskId]` —— 任务进度（同步）
- 无参数：列出当前用户全部活跃任务（含文件解析-编译流程 + CLI 任务 + 命令链）
- 有 taskId：返回该任务详情

输出格式：
```
进行中任务 (2):
  #abc123  [/check]  进行中  已耗时 2min30s
  #def456  [文件:报告.pdf]  编译中  已耗时 1min
无失败任务。
```

#### `/quote` —— 切换引用模式（同步）
- 无参数（toggle）
- per-user 持久化，默认 on
- 切换输出：
  - `quote:off  (引用页面消息已关闭)`
  - `quote:on  (引用页面消息已开启)`

#### `/9+` —— 彩蛋（同步）
- 匹配规则：纯 `/` + 至少1个 `9`
- 不在 /help 中显示
- 随机发送以下文本之一：
  - "Praise Tzeentch!"
  - "礼赞万变之主！"
  - "Praise the Changer of Ways!"
  - "赞美万变之主！"
  - "Praise the Lord of Change and Wisdom!"
  - "司掌嬗变与真知之上主，荣光永驻！"
  - "Glory to the Architect of Fate!"
  - "命运织造者，宏图万古长存！"
  - "Hail the Great Conspirator!"
  - "至伟阴谋之主，万界皆入彀中！"
  - "Blessed be the Crystal Labyrinth!"
  - "水晶迷宫，圣域无疆，迷途即归途！"
  - "Knowledge is power, and change is eternal!"
  - "真知即权柄，嬗变乃永恒！"

### 3.2 命令链

**语法**：用 `/` 分隔多个命令组成串行链。

**示例**：
- `/check/kg/fix` — 顺序执行质量检测→图谱→链接丰富
- `/ls/check` — 先列文件，再检测

**解析规则**：
1. 整条文本去掉首个 `/`，按空格切出参数部分
2. 命令部分按 `/` 分割为多个命令名
3. **参数只归给最后一条命令**（中间命令的参数被忽略）
4. 所有命令必须已知，否则整条链视为未知命令
5. 单命令视为链的特例（长度1）

**执行规则**：
- 整条链视为**单一异步任务**（即使含同步命令，也全部进入异步串行队列）
- per-user FIFO：链中后一条必须等前一条完成才能开始
- 任一步骤失败：**中止整条链**，返回失败位置和原因
- 进度可见：/status 展开链式任务的子步骤
```
#abc123  [链: /ls → /check → /kg → /fix]  步骤 2/4 [/check]  已耗时 3min
```
- 每步骤的最终输出按顺序汇总到一条最终通知消息（避免刷屏）

**超时**：链式任务超时 = 各步骤超时之和（/check 15min + /kg 30min + /fix 60min = 105min 上限）

### 3.3 命令路由规则

```
onMessage:
  text = extract_text(msg)
  if text.startsWith('/'):
    parsed = tryParseCommand(text)
    if parsed == null:  // 只有 "/"，不视为命令
      handleChat(ctx, histories)
    elif parsed.type == 'unknown':
      sendText('未知命令: /' + parsed.cmd + '，发送 /help 查看可用命令')
    elif parsed.type == 'easter':
      sendText(random_praise_text())
    elif parsed.type == 'chain':
      if chain.length == 1 and chain[0] in SYNC_COMMANDS:
        // 同步命令直接执行，立即返回结果
        result = sync_execute(chain[0])
        sendText(result)
      else:
        // 异步命令或链：入队
        task_id = cli_service.dispatch(userId, parsed, notify_context)
        sendText(f'任务 #{task_id} 已提交，使用 /status 查看进度')
    return  // 不进入 LLM
  else:
    handleChat(ctx, histories)  // 现有流程
```

### 3.4 边界情况

| 输入 | 处理 |
|------|------|
| `/HELP` | 归一化为小写 → `/help` |
| `/help extra args` | `/help` 不接受参数，忽略 |
| `/ls/check/kg/fix topic with spaces` | 命令链 [ls, check, kg, fix]，参数 "topic with spaces" 给 /fix（但当前 /fix 不用参数） |
| `/9`、`/99`、`/999` | 彩蛋 |
| `/unknown` | 返回提示 |
| `/ls//check`（空段） | 过滤空段 → [ls, check] |
| 只有 `/` | **不视为命令**，按普通文本走 LLM |
| 空文本/纯空白 | 不视为命令 |

---

## 4. Python 侧详细设计

### 4.1 模块结构

```
wiki_preprocessor/
├── operations.py           # 【新增】共享业务函数（从 web_ui.py 抽出）
├── cli_service.py          # 【新增】FastAPI 路由 + HTTP 端点
├── cli_tasks.py            # 【新增】任务执行器（每命令一个 async 函数）
├── cli_queue.py            # 【新增】per-user 任务队列 + 超时控制
├── web_ui.py               # 【修改】原 tab 改为从 operations.py 导入
└── ...（其他现有文件不变）
```

### 4.2 operations.py —— 共享函数抽离

从 web_ui.py 迁移以下纯逻辑函数：

- `run_lint(project_path, lint_type)` — Lint 检测
- `fix_orphan_pages(project_path)` — 修复孤立页面
- `run_dedup_detection(project_path)` — 重复实体检测
- `confirm_dedup_merge(...)` — 合并实体
- `enrich_wikilinks_all(project_path)` — 链接丰富
- `build_graph(project_path)` — 构建知识图谱
- `get_graph_insights(project_path)` — 获取图谱洞见
- `_load_runtime_config()` 等辅助函数

**目的**：web_ui.py 已 95KB，函数混在UI文件里不干净。抽出后 web_ui 和 cli_tasks 都从此导入，顺便让 web_ui 瘦身。

### 4.3 cli_queue.py —— 任务调度器

```python
@dataclass
class Task:
    task_id: str              # uuid
    user_id: str              # 微信 from_user_id 或 "web-admin"
    type: str                 # 'single' | 'chain'
    steps: list[str]          # 单命令 [cmd]; 链 [cmd1,cmd2,...]
    current_step: int         # 当前执行到第几步
    arg: str | None           # 传给最后一步的参数
    status: str               # 'queued' | 'running' | 'completed' | 'failed' | 'timeout'
    result_messages: list[str] # 每步的输出消息
    error: str | None
    created_at: datetime
    started_at: datetime | None
    completed_at: datetime | None
    timeout_seconds: int      # 整条任务的总超时
    notify_context: dict | None  # connect 回调所需信息

class TaskQueue:
    user_queues: dict[str, asyncio.Queue]
    user_workers: dict[str, asyncio.Task]
    _tasks: dict[str, Task]
    
    async def enqueue(task: Task) -> str: ...
    async def _run_user_worker(user_id: str): ...
    async def _execute_task(task: Task):
        # 外层用 asyncio.wait_for(_execute_task, timeout=...) 统一实现超时
        for i, step in enumerate(task.steps):
            task.current_step = i
            result = await STEP_HANDLERS[step](task, ...)
            task.result_messages.append(result)
        task.status = 'completed'
        await notify_connect(task)
    def get_user_tasks(user_id) -> list[Task]: ...
    def get_task(task_id) -> Task | None: ...
```

**超时实现**：`asyncio.wait_for(_execute_task, timeout=task.timeout_seconds)`，超时则取消并标记 timeout。

**链式超时**：链式任务的 `timeout_seconds = sum(各步超时)`。

### 4.4 cli_tasks.py —— 命令执行器

#### 同步命令处理器（直接返回结果，不入队）

```python
def cmd_help(user_settings) -> str: ...
def cmd_ls() -> str: ...
def cmd_status(user_id, task_id_filter) -> str:
    # 并行查询：本服务的任务 + connect 的 file_processor 队列
    ...
def cmd_quote_toggle(user_id) -> str: ...
```

#### 异步命令处理器

每个 async 函数签名统一：

```python
async def cmd_check(task: Task, context: dict) -> str: ...
async def cmd_kg(task: Task, context: dict) -> str: ...
async def cmd_fix(task: Task, context: dict) -> str: ...
```

#### cmd_check 实现

```python
async def cmd_check(task, context):
    project_path = "./my_wiki"
    structural = await asyncio.to_thread(run_lint, project_path, "structural")
    semantic = await asyncio.to_thread(run_lint, project_path, "semantic")
    dedup, _ = await asyncio.to_thread(run_dedup_detection, project_path)
    return format_check_report(structural, semantic, dedup)
```

**关键**：现有函数都是同步阻塞的（调 HTTP 到 llm_wiki_server），用 `asyncio.to_thread` 包装避免阻塞事件循环。

#### cmd_kg / cmd_fix

```python
_last_kg_result: dict[str, KgResult] = {}  # 模块级缓存 user_id -> /kg结果

async def cmd_kg(task, context):
    summary, _ = await asyncio.to_thread(build_graph, project_path)
    insights = await asyncio.to_thread(get_graph_insights, project_path)
    _last_kg_result[task.user_id] = KgResult(summary, insights)
    return format_kg_report(summary, insights)

async def cmd_fix(task, context):
    if task.user_id not in _last_kg_result:
        return "/fix 依赖 /kg，请先运行/kg"
    result = await asyncio.to_thread(enrich_wikilinks_all, project_path)
    return format_fix_report(result)
```

### 4.5 cli_service.py —— FastAPI 端点

挂载到 web_ui 的现有 FastAPI app：

```python
# web_ui.py main() 中
from wiki_preprocessor.cli_service import register_cli_endpoints
register_cli_endpoints(fastapi_app, task_queue)
```

**端点清单**：

| 方法 | 路径 | 用途 |
|------|------|------|
| POST | `/api/cli/dispatch` | 提交命令（单命令或链）；立即返回 taskId |
| GET | `/api/cli/tasks?user_id=xxx` | 查询用户任务列表（/status 实现） |
| GET | `/api/cli/task/{task_id}` | 查询单任务详情 |
| POST | `/api/cli/quote/toggle` | 切换 quote 模式（仅 connect 调用） |
| POST | `/api/cli/sync` | 同步命令直接执行（/help、/ls、/status、/quote） |

#### dispatch 请求示例

```json
POST /api/cli/dispatch
{
  "user_id": "wxid_xxx",
  "raw_text": "/check/kg/fix",
  "notify_context": {
    "api_base": "http://localhost:3000",
    "context_token": "...",
    "from_user_id": "wxid_xxx"
  }
}

Response:
{ "task_id": "abc123", "status": "queued" }
```

#### notify_connect 实现

```python
async def notify_connect(task: Task):
    if task.user_id == "web-admin": return  # web端不通知
    ctx = task.notify_context
    msg = format_task_result(task)  # 链任务汇总所有步输出
    try:
        async with httpx.AsyncClient() as client:
            await client.post(
                f"{ctx['api_base']}/api/internal/cli-notify",
                json={
                    "userId": ctx["from_user_id"],
                    "taskId": task.task_id,
                    "status": task.status,
                    "message": msg,
                    "contextToken": ctx.get("context_token"),
                },
                timeout=10,
            )
    except Exception:
        # token 可能过期；任务结果已保存，用户可通过 /status 查看
        logger.warning(f"notify_connect failed for task {task.task_id}")
```

### 4.6 错误处理

| 场景 | 处理 |
|------|------|
| 命令解析失败（未知命令） | dispatch 返回 400，由 connect 直接回复用户 |
| 任务超时 | 标记 timeout，通知用户"/X 超时（Nmin），建议缩小范围或稍后重试" |
| 任务异常 | 标记 failed，通知完整错误消息（截断到 1000 字符） |
| cli_service 不可达（connect 侧） | 直接回复用户"CLI 服务不可用，请稍后" |
| notify_connect 失败 | 任务状态依然存储，用户可通过 /status 或 web 查看 |

---

## 5. connect（Node.ts）侧改动

### 5.1 新增文件

| 文件 | 职责 |
|------|------|
| `connect/src/cli/router.ts` | 命令解析（含命令链、彩蛋）、HTTP 转发到 cli_service |
| `connect/src/cli/notify.ts` | 接收 cli_service 回调的内部 endpoint，调用 sender 发微信 |
| `connect/src/cli/types.ts` | 共享类型：Command、CommandChain、TaskStatus、UserSettings |

### 5.2 修改文件

| 文件 | 改动 |
|------|------|
| `connect/src/main.ts` | `handleMessage`/`handleChat` 前插入命令路由判断；启动 notify endpoint（复用现有 api.ts 的 HTTP 服务） |
| `connect/src/glm.ts` `chat()` | 返回 `citedArticles` 前，检查 `userSettings.get(userId).quoteEnabled`，false 时返回空数组 |
| `connect/src/store.ts` | 新增 per-user settings 持久化（quoteEnabled），存到 `connect/data/user_settings.json` |

### 5.3 命令解析逻辑

```ts
const KNOWN_COMMANDS = ['help','ls','check','kg','fix','status','quote'];
const SYNC_COMMANDS = ['help','ls','status','quote'];

const PRAISE_TEXTS = [
  'Praise Tzeentch!',
  '礼赞万变之主！',
  // ... 完整列表见命令规范
];

export function tryParseCommand(text: string): ParsedCommand | null {
  const trimmed = text.trim();
  if (!trimmed.startsWith('/')) return null;
  if (trimmed === '/') return null;  // 只有"/"，不视为命令
  
  // 彩蛋
  if (/^\/9+$/.test(trimmed)) {
    return { type: 'easter' };
  }
  
  // 命令链
  const [cmdPart, ...argParts] = trimmed.slice(1).split(/\s+/);
  const arg = argParts.join(' ');
  const cmdNames = cmdPart.split('/').filter(Boolean);
  
  for (const c of cmdNames) {
    if (!KNOWN_COMMANDS.includes(c.toLowerCase())) {
      return { type: 'unknown', cmd: c };
    }
  }
  
  return {
    type: 'chain',
    commands: cmdNames.map(c => c.toLowerCase()),
    arg: arg || null,
  };
}
```

### 5.4 回调机制

cli_service 完成任务后调用 connect 内部 endpoint：

```
POST http://localhost:<api_port>/api/internal/cli-notify
{
  "userId": "wxid_xxx",
  "taskId": "abc123",
  "status": "completed" | "failed" | "timeout",
  "message": "质量检测完成...",
  "contextToken": "..."
}
```

connect 收到后：
1. 找到该 userId 对应的 channel
2. 取 channel 内该 userId 最近一次的 contextToken（或请求中带的 token）
3. 调用 `sender.sendText(userId, contextToken, message)`
4. 若 context_token 过期导致发送失败，记录日志但不再重试（用户可主动 /status 查看）

### 5.5 quote 模式实现

```ts
// store.ts
interface UserSettings {
  quoteEnabled: boolean;
}

const settings = new Map<string, UserSettings>();  // userId -> settings

export function getUserSettings(userId: string): UserSettings {
  if (!settings.has(userId)) {
    settings.set(userId, loadFromDisk(userId) ?? { quoteEnabled: true });
  }
  return settings.get(userId)!;
}

// glm.ts chat() 中
const userSettings = getUserSettings(userId);
if (!userSettings.quoteEnabled) {
  return { reply, citedArticles: [] };
}
```

### 5.6 /status 的 connect 侧聚合

connect 收到 `/status` 时：
1. 并行查询：
   - cli_service: `GET /api/cli/tasks?user_id=xxx`
   - 本地 file_processor 队列状态
2. 合并返回

**决策**：file_processor 不上报到 cli_service，而是 connect 端聚合。原因：file_processor 状态实时变化，connect 自己查更准确。

---

## 6. 前端 CLI tab

### 6.1 位置

在 web_ui.py 的 `build_ui()` 中，"LLM 聊天"tab 前插入"CLI"tab。

### 6.2 布局

```
┌──────────────────────────────────────────────────┐
│  [文件预处理][知识编译][质量检测][知识图谱][深度研究]│
│  [CLI][LLM 聊天][审核队列][连接微信]              │
└──────────────────────────────────────────────────┘

CLI Tab:
┌────────────────────────────────────────────────┐
│  企业知识库 CLI Playground                       │
│                                                  │
│  ┌────────────────────────────────────────┐    │
│  │ 输入命令（如 /check 或 /ls/kg/fix）     │    │
│  │                                          │    │
│  │ [/执行]                                  │    │
│  └────────────────────────────────────────┘    │
│                                                  │
│  ─── 任务列表 ───                                │
│  #abc123  [/check]  进行中  2min                │
│  [#def456 刷新]                                  │
│                                                  │
│  ─── 输出 ───                                    │
│  > /check                                        │
│  任务 #abc123 已提交                             │
│                                                  │
│  [任务 #abc123 完成]                             │
│  质量检测完成...                                 │
│  ...                                             │
└────────────────────────────────────────────────┘
```

### 6.3 交互

1. **输入框 + 执行按钮**：用户输入命令，点击执行或回车
2. **任务列表**：当前 `web-admin` 用户的任务（不含微信用户的任务），点击任务ID查看详情
3. **输出区**：终端样式显示命令历史和结果

### 6.4 前后端数据流

- 前端 → cli_service: `POST /api/cli/dispatch { cmd, args, userId: "web-admin" }`
- 前端轮询: `GET /api/cli/tasks?user_id=web-admin`
- 完成结果通过轮询返回，前端展示（不经过 connect）

**Web 端用户**：固定 `web-admin`，不涉及 quote 模式（不通过微信发送）。

---

## 7. 实施阶段（高层）

> 详细步骤由后续 writing-plans 产出。这里仅列阶段。

### 阶段1：Python 侧基础设施
- 新建 `operations.py`，迁移共享函数；web_ui.py 改为从此导入
- 新建 `cli_queue.py`（TaskQueue、per-user worker、超时）
- 新建 `cli_tasks.py`（cmd_check/kg/fix 同步/异步函数）
- 新建 `cli_service.py`（FastAPI 端点）
- 在 web_ui.py main() 中挂载 cli endpoints

### 阶段2：同步命令（快赢）
- cmd_help, cmd_ls, cmd_status, cmd_quote 实现
- 单元测试：dispatch → 立即返回结果

### 阶段3：connect 侧命令路由
- 新建 `connect/src/cli/router.ts`（解析+彩蛋+命令链）
- 新建 `connect/src/cli/notify.ts`（内部 endpoint）
- 修改 `main.ts` 的 handleMessage，插入路由判断
- 修改 `glm.ts` 的 chat 支持 quoteEnabled
- 修改 `store.ts` 加 per-user settings

### 阶段4：异步命令打通
- cmd_check, cmd_kg, cmd_fix 完整实现
- connect 异步等待回调 + 错误/超时处理
- 集成测试：微信发 /check，收到任务已提交，最终收到报告

### 阶段5：命令链 + /status 聚合
- router 支持命令链解析
- cli_queue 支持链式任务串行执行
- /status 并行查 file_processor + cli_service

### 阶段6：前端 CLI tab
- web_ui.py 新增 CLI tab
- 输入框、任务列表、输出区
- 轮询 /api/cli/tasks 获取状态

### 阶段7：彩蛋 + 边界处理
- /9+ 彩蛋
- 只 `/` 不视为命令
- 大小写归一化、空段过滤

---

## 8. 测试策略

| 层次 | 内容 |
|------|------|
| 单元 | cli_queue 超时/取消/链式；router 解析各种边界；cmd_check 报告格式化 |
| 集成 | mock llm_wiki_server，验证 /check→报告→回调 connect |
| 端到端 | 实际微信账号发 `/check/kg/fix` 链，收到分段通知 |
| 边界 | token 过期、cli_service crash、connect 重启、空知识库、超大知识库 |

---

## 9. 风险与限制

| 风险 | 缓解 |
|------|------|
| llm_wiki_server 不支持并发 | per-user 串行 + 全局信号量限流 |
| 任务状态全内存，重启丢失 | MVP 接受；后续可持久化到 SQLite |
| 命令链中间失败中止 | 文档明确告知；未来可加 `\|\| continue` 语法 |
| context_token 过期 | notify 失败不重试；用户可 /status 主动查看 |
| /fix 依赖 /kg 结果在内存 | 重启后丢失；用户需重新 /kg |

---

## 10. 范围外（YAGNI）

以下功能本次明确不做，留待未来迭代：

- 命令权限分级（管理员/普通用户）
- 任务持久化（重启后恢复）
- 命令历史审计
- 命令取消（`/cancel <taskId>`）
- 命令链的 `|| continue` 容错语法
- 多知识库项目切换（当前固定 `./my_wiki`）
- Web 端的引用模式设置
- 命令补全/历史记录（前端 playground）
