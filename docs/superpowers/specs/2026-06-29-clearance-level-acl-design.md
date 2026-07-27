# 企业知识库密级分层 ACL 设计

日期: 2026-06-29

## 1. 权限模型核心

### 1.1 LBAC + creator-bypass

采用 Lattice-Based Access Control (LBAC)，数字方向：**小 = 高密**。

- level=1 → 最高密（仅 clearance=1 可见，即 CEO/admin）
- level=N → 全员可见（N 随企业规模扩展）
- 初始 5 级（可扩展到任意 N）

核心规则：

```python
def can_read(user, file) -> bool:
    # creator-bypass: 自己的文件自己能看
    if file.creator == user.id:
        return True
    # LBAC: 用户 clearance 数字 ≤ 文件 level 才能看
    return user.clearance <= file.level

def can_classify(user, file, new_level) -> bool:
    # admin 全权
    if user.is_admin:
        return True
    # 必须当前能看见（不能改看不见的文件）
    if not can_read(user, file):
        return False
    # 新 level 必须 ≥ 自己 clearance（不能提到自己看不见的范围）
    return new_level >= user.clearance
```

### 1.2 概念定义

| 概念 | 说明 |
|---|---|
| clearance | 用户属性，整数，1=最高（admin），N=最低（全员），来自绑定的角色 |
| level | 文件属性，整数，1=最高密（仅 clearance=1 可见），N=公开 |
| role | 角色名，映射到 clearance 数字，可任意定义 |
| admin | 拥有 `is_admin=True` 标志的用户，绕过所有 classify 限制 |

### 1.3 关键不变量

- clearance 永远 ≥ 1，level 永远 ≥ 1
- 数字方向：小 = 高密
- admin.clearance = 1（除非显式 demote）
- **铁律**：所有可见性过滤由代码强制执行，LLM 永远只看到过滤后的集合

### 1.4 默认密级规则

上传时文件的默认 level = 创建者 clearance（向上透明、向下需主动降密）。

- 例：老三（clearance=3）上传文件 → level=3 → 老大(1)/老二(2)/老三(3) 都能看，老四(4) 不能看
- 老三可 `/classify foo.md 5` 降密让老四可见
- 老三不可 `/classify foo.md 1` 提密到自己 clearance 之上

### 1.5 可见性过滤

所有出口统一通过 `visible_chunks(user_clearance, all_chunks)` 过滤：

```python
def visible_chunks(user_clearance: int, chunks: List[Chunk]) -> List[Chunk]:
    return [c for c in chunks if c.level >= user_clearance]
```

**调用点清单（防漏）**：
- `hybrid_search()` — DuckDB 查询 WHERE 子句带 level 过滤
- `_chat_simple()` — 组装 LLM 上下文前过滤
- `/ls` — SQLite 查询 WHERE 子句带 level 过滤
- `/check` 报告 — 仅 admin，全量（不过滤）
- `/kg` `/fix` — 仅 admin，全量（不过滤）

**禁止**：直接读 raw 文件、直接查 DuckDB 不带 WHERE、直接遍历 sources 目录——必须经过封装函数。

### 1.6 密级保护范围

L3：raw + wiki 页面 + embedding 全过滤。图谱不过滤（内部技术模块，普通用户无法访问）。

---

## 2. 数据模型

### 2.1 SQLite：`my_wiki/acl/acl.db`

```sql
CREATE TABLE roles (
    name         TEXT PRIMARY KEY,
    clearance    INTEGER NOT NULL,
    description  TEXT,
    created_at   TEXT NOT NULL
);

CREATE TABLE users (
    wxid                    TEXT PRIMARY KEY,
    role                    TEXT NOT NULL,
    is_admin                INTEGER NOT NULL DEFAULT 0,
    default_classify_level  INTEGER NOT NULL DEFAULT 5,
    default_top_k           INTEGER NOT NULL DEFAULT 5,
    default_quote           INTEGER NOT NULL DEFAULT 0,
    created_at              TEXT NOT NULL,
    last_seen_at            TEXT NOT NULL,
    FOREIGN KEY (role) REFERENCES roles(name)
);

CREATE TABLE files (
    page_id        TEXT PRIMARY KEY,
    file_path      TEXT NOT NULL UNIQUE,
    creator        TEXT NOT NULL DEFAULT '',     -- 空=待 bootstrap admin 接管；逻辑引用 users.wxid，非外键（空值时无对应行）
    level          INTEGER NOT NULL,
    created_at     TEXT NOT NULL,
    classified_at  TEXT NOT NULL
);

CREATE TABLE config (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE INDEX idx_files_level ON files(level);
CREATE INDEX idx_files_creator ON files(creator);

-- 初始数据
INSERT INTO roles VALUES
  ('CEO', 1, ''), ('副总', 2, ''), ('总监', 3, ''),
  ('主管', 4, ''), ('员工', 5, '');
INSERT INTO config VALUES ('su_password', 'xiaolv');
```

### 2.2 文件 frontmatter（SQLite 的镜像）

```markdown
---
title: GEO完整操作流程手册
creator: o9cq803y27PGRBtqm2E11zofJ6kg@im.wechat
level: 3
classified_at: 2026-06-29T11:50:00+08:00
---

# 文档正文...
```

### 2.3 真相源约定

- **SQLite 是真相源**：所有判定、查询走 SQLite
- **frontmatter 是镜像**：每次 `/classify` 同时更新两边；启动时若不一致以 SQLite 为准并修正 frontmatter

### 2.4 Embedding 索引（DuckDB）

当前 schema 加 1 列：`level INTEGER NOT NULL DEFAULT 5`

- 写入 chunk 时一并写入当时的 level
- `/classify` 改密级时同步：`UPDATE chunks SET level=? WHERE page_id=?`
- 查询时直接过滤：`WHERE level >= ?`（参数：user.clearance）

### 2.5 `/classify` 数据流

```
用户发 /classify foo.md 3
  ↓
权限检查（can_classify）
  ↓ 通过
SQLite: UPDATE files SET level=3 WHERE file_path='foo.md'
  ↓
frontmatter: 重写 foo.md 头部
  ↓
DuckDB: UPDATE chunks SET level=3 WHERE page_id=foo
  ↓
回复: "✓ foo.md 密级改为 3"
```

---

## 3. 命令全集

### 3.1 普通用户（生产者 + 消费者）

| 命令 | 行为 |
|---|---|
| `/help` | 显示当前用户可见命令（不含 /check /kg /fix /sudo） |
| `/ls` | 列出自己 `can_read` 的文件 |
| `/whoami` | 自己的 wxid / role / clearance / default_classify_level |
| `/classify [文件名] <level>` | 改密级（不带文件名=最近上传的，权限：can_classify） |
| `/default classify <level>` | 改默认上传密级（约束：level ≥ 自己 clearance） |
| `/default top <N>` | 改默认 top_k（1-50） |
| `/default quote on|off` | 改默认引用开关 |
| `/top <N>` | 临时设本次会话 top_k（覆盖 default） |
| `/quote` | 临时切换本次会话引用模式（覆盖 default） |
| `/su <password>` | 提权 admin（失败静默，不泄露密码存在） |

**注**：`/top` 和 `/quote` 保留单次命令行为，同时新增 `/default top`、`/default quote` 持久化偏好。临时值优先于 default。

### 3.2 admin（除上述所有命令外，额外可用）

| 命令 | 行为 |
|---|---|
| `/help` | 显示全部命令（含 /check /kg /fix /sudo） |
| `/check` | 全量质量检查（仅 admin，全量数据） |
| `/kg` | 全量图谱构建（仅 admin） |
| `/fix` | 全量链接丰富（仅 admin） |
| `/status` | 查看任务进度（仅 admin） |
| `/classify [文件名] <level>` | admin 可改任意文件、任意 level（无约束） |
| `/sudo whoami` | 自己的 wxid |
| `/sudo users` | 列出所有用户（wxid/role/clearance/is_admin/最后活跃） |
| `/sudo roles` | 列出角色（name → clearance） |
| `/sudo set_role <wxid> <role>` | 改用户角色 |
| `/sudo add_role <name> <clearance>` | 新增角色（扩展层级） |
| `/sudo del_role <name>` | 删角色（已绑用户则拒绝） |
| `/sudo demote [wxid] [role]` | 降级（省 wxid=降自己，省 role=降到 员工） |
| `/sudo delete <文件名>` | 删任意文件（含 raw + wiki + embedding + SQLite） |
| `/sudo reassign <文件名> <wxid>` | 改文件 creator（如角色裁撤时转移文件所有权） |
| `/sudo set_su_password <new>` | 改 su 密码 |

### 3.3 /check /kg /fix 的密级过滤

这三个命令**仅 admin 可调用**，对全量数据操作（不做密级过滤）：
- 它们维护 wiki/graph 质量，需要看到所有内容
- admin clearance=1 全可见
- 普通用户 `/help` 不显示这三个命令

普通用户**访问不到 wiki 目录、访问不到 graph**，只能在 chat 里被 LLM 引用——chat 走 `visible_chunks` 过滤——L3 保护链完整。

### 3.4 文件名匹配规则

- `/classify <文件名>` 支持模糊匹配
- 多个匹配 → 列出候选让用户重发
- 0 个匹配 → 报错

### 3.5 /su 安全设计

- 失败静默：返回 `/su` 帮助信息，不暴露"密码错误"
- 成功：写入 `is_admin=1`，永久（除非被 demote）
- 密码存 SQLite config 表（`key='su_password'`），明文

---

## 4. 迁移与初始化

### 4.1 启动时自动迁移（幂等）

`web_ui.py` 启动时检测 ACL 系统是否已初始化，未初始化则执行：

1. 创建 `my_wiki/acl/acl.db`
2. 插入 5 个默认角色 + su_password config
3. 扫描 `my_wiki/raw/sources/*.md`：
   - 有 frontmatter 且含 level/creator → 跳过
   - 缺字段 → 迁移为 `creator=''`, `level=3`
4. SQLite files 表插入对应行
5. 同步 DuckDB chunks 表 level=3（按 page_id UPDATE）
6. 日志："ACL 迁移完成：N 个文件标记为待接管 / level=3"

### 4.2 现有文档迁移

2 个 GEO 文档：`creator=''`（空，待 bootstrap admin 接管）、`level=3`。

首个 `/su xiaolv` 成功的真实用户成为 bootstrap admin，**此时回填所有迁移文件的 creator 为该用户 wxid**。

在首个 admin 出现前，迁移文件 creator-bypass 不生效（空 creator 永不匹配），靠 level=3 兜底。

### 4.3 角色/层级扩展

`/sudo add_role <name> <clearance>` 可任意扩展：
- clearance 数字无上限（30、50 都行）
- 5 级只是初始默认
- clearance 可重复（多角色同级）

### 4.4 数据一致性校验（启动时）

- 所有 frontmatter 的 level/creator 与 SQLite files 表一致 → 不一致以 SQLite 为准重写 frontmatter
- DuckDB chunks 表 level 与 SQLite files 表一致 → 不一致以 SQLite 为准 UPDATE DuckDB

### 4.5 回滚

删掉 `acl.db` 即可回滚到无 ACL 版本。frontmatter 留着不影响旧代码。DuckDB 多一列 level 旧代码读不到也兼容。回滚前先备份 `my_wiki/`。

---

## 5. 用户生命周期

```
[新 wxid 出现] → users 表插入：role='员工', clearance=5, is_admin=0
  ↓
[正常使用：上传 / 查询 / chat]
  ↓
（可选）admin /sudo set_role 提权
  ↓
（可选）用户 /su xiaolv 自助变 admin
  ↓
（可选）admin /sudo demote 降权（含 self-demote）
```

新 wxid 自动最低级（clearance=5），无需审批。admin 用 `/sudo set_role` 主动赋权。

---

## 6. 上传链路

```
微信收到文件 →
  下载到 my_wiki/raw/sources/ →
  查 users 表得 default_classify_level →
  生成 frontmatter: creator=<wxid>, level=<default_classify_level>
  →
  调 llm_wiki_server 生成 wiki →
  embed 时读 frontmatter.level 写进 DuckDB →
  SQLite files 表插一行 →
  回复："✓ <文件名> 已录入（密级 <level>）"
```

---

## 7. chat 链路

```
微信问问题 →
  解析 wxid → 查 users 表得 clearance →
  hybrid_search 时 DuckDB WHERE level >= clearance
  →
  候选 chunk 全部满足"该用户能看见"
  →
  LLM 生成回复（LLM 不感知密级，只看到过滤后的集合）
```

---

## 8. 实现改动文件清单

### 8.1 新增文件

| 文件 | 作用 |
|---|---|
| `wiki_preprocessor/acl/__init__.py` | 模块入口 |
| `wiki_preprocessor/acl/db.py` | SQLite 连接管理、schema 初始化、迁移 |
| `wiki_preprocessor/acl/models.py` | User / File / Role dataclass |
| `wiki_preprocessor/acl/rules.py` | can_read / can_classify / visible_chunks 核心规则 |
| `wiki_preprocessor/acl/frontmatter.py` | frontmatter 读写、与 SQLite 同步 |
| `wiki_preprocessor/acl/commands.py` | /classify /whoami /su /sudo 命令实现 |
| `wiki_preprocessor/acl/bootstrap.py` | 启动时迁移逻辑 |
| `tests/test_acl_rules.py` | 核心规则单测 |
| `tests/test_acl_commands.py` | 命令行为单测 |

### 8.2 修改文件

| 文件 | 改动 |
|---|---|
| `wiki_preprocessor/web_ui.py` | 启动时调 acl.bootstrap.run()；/api/cli/dispatch 注入 user_id；/api/chat 注入 clearance 到 hybrid_search |
| `wiki_preprocessor/cli_service.py` | KNOWN_COMMANDS 加新命令；dispatch 按 admin 状态过滤可见命令；普通用户调 /check /kg /fix /sudo 拒绝 |
| `wiki_preprocessor/cli_tasks.py` | cmd_ls() 改成按可见性过滤；新增 cmd_classify / cmd_whoami / cmd_su 等 |
| `wiki_preprocessor/cli_queue.py` | DEFAULT_TIMEOUTS 加新命令超时 |
| `wiki_preprocessor/embedding.py` | DuckDB schema 加 level 列；embed_page 写入 level；search_by_embedding 加 user_clearance 参数 + WHERE 过滤 |
| `wiki_preprocessor/hybrid_search.py` | hybrid_search() 加 user_clearance 参数，传递到 embedding 层 |
| `wiki_preprocessor/operations.py` | 新加 delete_file()（admin 用） |
| `wiki_preprocessor/chat_logger.py` | 上传链路写 frontmatter |
| `connect/src/main.ts` | main.ts:202 白名单改：动态加入（自动最低级），新 wxid 写入 SQLite |
| `connect/src/cli/types.ts` | KNOWN_COMMANDS 加新命令 |
| `connect/src/cli/router.ts` | 路由支持 /sudo /default 子命令 |
| `config.yaml` | 加 acl.default_clearance: 5 |

### 8.3 实现顺序

```
Phase 1: acl 模块骨架
  db.py + models.py + rules.py + 单测
  ↓
Phase 2: 启动迁移
  bootstrap.py + frontmatter.py + 现有 2 文档迁移
  ↓
Phase 3: 命令实现
  commands.py + cli_service.py 路由 + cli_tasks.py 改 /ls
  ↓
Phase 4: chat 链路集成
  hybrid_search 加 clearance 参数 + embedding WHERE 过滤
  ↓
Phase 5: connect 桥改造
  main.ts 动态白名单 + 上传链路写 frontmatter
  ↓
Phase 6: 端到端测试
  双微信号场景验证
```

---

## 9. 风险点

1. **embedding WHERE 性能**：DuckDB 加 WHERE 过滤后查询性能可能下降。Mitigation：level 列加索引。
2. **/check /kg /fix 全量操作**：admin 跑时会读所有密级文件。如果 admin 把敏感内容输出到 chat 是预期行为（admin clearance=1 全可见）。
3. **bootstrap 时序**：迁移文件 creator='' 在首个 admin 出现前 creator-bypass 不生效，靠 level=3 兜底（已确认可接受）。
4. **wxid 隐私**：`/sudo users` 会暴露所有用户 wxid，仅 admin 可见（可接受）。
5. **回滚前需备份**：删 acl.db 即可回滚，但操作前需备份 my_wiki/。
