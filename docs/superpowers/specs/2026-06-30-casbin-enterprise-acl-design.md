# 基于 Casbin 的企业知识库权限设计（最终版）

日期: 2026-07-03

> 本文档是企业知识库权限系统的 spec 文档，含完整设计细节，供开发实现使用。

---

## 目录

- §1 权限模型总览
- §2 用户与组织（部门作为用户属性）
- §3 维度1：密级（Clearance / LBAC）
- §4 维度2：共享域（Scope）
- §5 维度3：操作类型（CRUDSM）
- §6 Casbin 配置
- §7 数据模型（SQLite + frontmatter + DuckDB）
- §8 权限判定流程
- §9 真实场景示例
- §10 上传与 chat 链路
- §11 搜索流程（基于 Casbin）
- §12 命令全集
- §13 全局操作日志（审计）
- §14 迁移与初始化
- §15 用户生命周期
- §16 实现改动文件清单
- §17 扩展性
- §18 风险点
- §19 参考资料

---

## 1. 权限模型总览

### 1.1 三维度 + 用户/文件元数据

```
┌─────────────────────────────────────────────────────┐
│      企业知识库权限体系                              │
│                                                      │
│  权限判定 = 三维度 + 用户/文件元数据                 │
│                                                      │
│  ┌─────────┐  ┌─────────┐  ┌─────────┐              │
│  │ 维度1   │  │ 维度2   │  │ 维度3   │              │
│  │  密级   │  │ 共享域   │  │ 操作类型 │              │
│  │ (LBAC)  │  │(Scope)  │  │(CRUDSM) │              │
│  └─────────┘  └─────────┘  └─────────┘              │
│                                                      │
│  + 用户元数据：user.dept（部门归属）                 │
│  + 特殊规则：creator-bypass（作者对自己的文件全权）  │
│  + 特权：admin（跳过所有密级/共享域检查）            │
└─────────────────────────────────────────────────────┘
```

### 1.2 关键概念（仅总览，细节见后续专章）

| 概念 | 说明 | 详细章节 |
|---|---|---|
| **密级（level）** | 1-5 数字，小=高密 | §3 |
| **共享域（scope）** | 文件可见的部门集合，如 `all` / `财务部` / `财务部,审计部` | §4 |
| **操作（CRUDSM）** | Create/Read/Update/Delete/Share/Move | §5 |
| **user.dept** | 用户所属部门 code 列表（逗号分隔字符串，如 "研发部,财务部"），作为权限判定的元数据 | §2 |
| **creator-bypass** | 文件作者对自己的文件拥有完整 CRUDSM 权限 | §5 |
| **admin** | `is_admin=True` 的用户，跳过所有密级/共享域检查 | §2、§5 |
| **视为同部门** | 同部门 ∪ 祖先 ∪ 后代 ∪ 共享域列表中部门 | §4、§5 |
| **上级** | 视为同部门 AND 用户密级数字 < 文件密级数字 | §5 |
| **部门树路径** | 从根部门到用户部门经过的所有部门（含自己） | §2、§5 |

### 1.3 权限判定核心思想

**重要：`file.dept` 字段已被删除**。文件的部门归属完全由 `file.scope` 表达。

```
旧设计（已废弃）：
  file.dept = "财务部", file.scope = "dept"
  → 含义：仅财务部可见

新设计：
  file.scope = "财务部"
  → 含义：仅财务部可见
  
  file.scope = "财务部,审计部"
  → 含义：财务部+审计部可见（部门打通）
  
  file.scope = "all"
  → 含义：全公司可见
```

**`dept` 字段只在 `users` 表中存在**（用户的部门归属），不在 `files` 表中存在。

### 1.4 关键不变量

- 用户 level 永远 ≥ 1
- 数字方向：小 = 高密
- admin 跳过所有密级/共享域检查（`is_admin` 独立于 level）
- 部门层级无环（parent_code 链可追溯到一个根部门）
- **铁律**：所有可见性过滤由代码强制执行，LLM 永远只看到过滤后的集合

### 1.5 密级保护范围

L3 保护：raw 文件 + wiki 页面 + embedding 全部过滤。图谱不过滤（内部技术模块，普通用户无法访问）。

---

## 2. 用户与组织

部门在本设计中**仅为用户的归属属性**（`user.dept`），不是独立的权限维度。一个用户可以同时归属多个部门（如"研发部,财务部"——既属于研发部又属于财务部）。

### 2.1 部门表结构

```sql
CREATE TABLE departments (
    code        TEXT PRIMARY KEY,           -- 如 "研发部-前端"
    name        TEXT NOT NULL,              -- 如 "前端组"
    parent_code TEXT,                       -- 父部门 code，根部门为 NULL
    created_at  TEXT NOT NULL,
    FOREIGN KEY (parent_code) REFERENCES departments(code)
);
```

### 2.2 用户的多部门属性

`users.dept` 存储为**逗号分隔字符串**（与 `files.scope` 保持一致）：

```
user.dept = "研发部"           → 单部门
user.dept = "研发部,财务部"    → 双部门（同时归属研发部和财务部）
user.dept = ""                 → 未分配（默认值）
```

**解析约定**：
- 字符串非空时按逗号分割为部门 code 列表
- 空白字符自动 strip
- 空字符串解析为空列表

### 2.3 部门层级示例

```
                    全公司
                       │
        ┌──────────────┼──────────────┐
        │              │              │
     研发部          市场部          财务部
        │
   ┌────┴────┐
   │         │
 前端组     后端组
```

对应数据：
```
研发部      parent=全公司
研发部-前端 parent=研发部
研发部-后端 parent=研发部
市场部      parent=全公司
财务部      parent=全公司
```

### 2.4 部门树辅助函数（实现层）

```python
def parse_user_depts(user) -> list[str]:
    """解析用户的部门列表"""
    if not user.dept:
        return []
    return [s.strip() for s in user.dept.split(",") if s.strip()]

def is_ancestor_or_same(ancestor_code: str, descendant_code: str) -> bool:
    """判断 ancestor_code 是否是 descendant_code 的祖先或自身"""

def dept_path(dept_code: str) -> list[str]:
    """返回从根部门到 dept_code 的路径（含自身）"""
    # 例：dept_path("研发部-前端") = ["全公司", "研发部", "研发部-前端"]

def user_dept_path_union(user) -> set[str]:
    """用户的多部门权限域并集：每个 dept 的祖先+自身+所有后代"""
    result = set()
    for dept in parse_user_depts(user):
        result.update(dept_path(dept))            # 祖先 + 自身
        result.update(get_all_descendants(dept))  # 所有后代（含多层子部门）
    return result

def is_same_branch(dept_a: str, dept_b: str) -> bool:
    """判断两个部门是否在同一分支（一方是另一方的祖先/后代）"""
    return is_ancestor_or_same(dept_a, dept_b) or is_ancestor_or_same(dept_b, dept_a)

def users_share_branch(user_a, user_b) -> bool:
    """两个用户是否在某个共同的部门分支上（任意 dept 对匹配即可）"""
    depts_a = parse_user_depts(user_a)
    depts_b = parse_user_depts(user_b)
    for a in depts_a:
        for b in depts_b:
            if is_same_branch(a, b):
                return True
    return False
```

### 2.5 部门树路径（用于 Create 权限）

**定义**：用户的「部门权限域」= 用户所有 dept 的**祖先 + 自身 + 所有后代**的并集。

**关键语义**：用户挂在某个部门，意味着 ta 是该部门（含其子部门）的成员/领导。领导挂在 `研发部`，则 ta 能在 `研发部`、`研发部-前端`、`研发部-后端`（所有后代）新增文件，也能在 `全公司`（祖先）新增。

**用途**：判断用户能否在某个目标部门新增文件。

```
用户的部门权限域（例：user.dept = "研发部,财务部"）：
  dept_path("研发部")      的祖先+自身+后代 = {全公司, 研发部, 研发部-前端, 研发部-后端}
  dept_path("财务部")      的祖先+自身+后代 = {全公司, 财务部, 财务部-结算组}
  并集 = {全公司, 研发部, 研发部-前端, 研发部-后端, 财务部, 财务部-结算组}

能新增文件的目标部门 = 并集中的任意部门
```

详见 §5 Create 权限。

### 2.6 同部门分支判定（用于 `/level` 提级约束）

**单部门场景**：

| 关系 | 是否同分支 | 说明 |
|------|----------|------|
| 同一部门 | ✅ | 研发部 ↔ 研发部 |
| 祖先/后代 | ✅ | 研发部 ↔ 前端组 |
| 兄弟部门 | ❌ | 前端组 ↔ 后端组（需走父部门研发部来提） |
| 不同分支 | ❌ | 研发部 ↔ 市场部 |

**多部门用户场景**：操作者和目标各有多个 dept，**只要存在一对 dept 同分支**，就视为同分支。

```
例：操作者 user.dept = "研发部,财务部"，目标 user.dept = "审计部"
  - 研发部 vs 审计部：不同分支 ❌
  - 财务部 vs 审计部：不同分支 ❌（财务部和审计部是兄弟，需走"全公司"）
  - 任意对都不同分支 → 同分支 ❌

例：操作者 user.dept = "研发部,财务部"，目标 user.dept = "财务部-结算组"
  - 研发部 vs 财务部-结算组：不同分支 ❌
  - 财务部 vs 财务部-结算组：祖先/后代 ✅
  - 存在一对同分支 → 同分支 ✅
```

### 2.7 admin 标志

`users.is_admin` 是独立标志，**权限判定时 admin 视为 level=1**（最高密级）。

- `is_admin=1` 的用户在 matcher 中短路通过，跳过所有密级/共享域检查（§6.1）
- **约定**：admin 用户的 `users.level` 字段应存 `1`（与权限语义一致）；若不为 1，权限判定层也按 1 处理（即 admin 能 /level 任何用户到任何密级，因为 new_level >= 1 恒成立）
- `/su` 命令成功时应同步设 `level=1, default_level=1`（确保降级 admin 后仍保持最高密）
- admin 的 CRUDSM 权限见 §5

### 2.8 默认部门隔离场景

```
┌─────────────────────────────────────────────────────────┐
│ 场景：研发部 vs 市场部                                   │
├─────────────────────────────────────────────────────────┤
│ 研发部小明（user.dept=研发部）上传技术方案：             │
│   - 默认 file.scope = "研发部"（继承 user.dept）         │
│   - level: 3                                             │
│                                                         │
│ 结果：                                                   │
│   ✅ 研发部同事能看到（密级≥3 + scope 含研发部）         │
│   ❌ 市场部看不到（scope 不含市场部）                    │
└─────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────┐
│ 场景：多部门用户                                         │
├─────────────────────────────────────────────────────────┤
│ 张三（user.dept="研发部,财务部", level=3）上传文件：     │
│   - 默认 file.scope = "研发部,财务部"（继承）            │
│   - level: 3                                             │
│                                                         │
│ 结果：                                                   │
│   ✅ 研发部 level≥3 的人能看（scope 含研发部）           │
│   ✅ 财务部 level≥3 的人能看（scope 含财务部）           │
│   ❌ 市场部看不到（scope 不含市场部）                    │
└─────────────────────────────────────────────────────────┘
```

### 2.9 未分配部门用户的可见性（边界）

新用户默认 `user.dept = ''`（空字符串），`parse_user_depts` 返回空列表。

**可见性规则**：
- ❌ 任何具体 scope（如 `"研发部"`、`"财务部,审计部"`）都**看不到**——空部门列表无法匹配任何 scope_dept
- ✅ 仅 `scope="all"` 的文件可见（仍受密级约束：默认 level=5 只能看 level≥5 文件）
- ❌ 不能 `/classify` `/scope share` 任何文件（既非作者也非上级/admin）
- ✅ 能上传文件，但 `file.scope = ''` 继承空字符串，等同于"无人可见"（仅作者+admin）

**实践含义**：未分配部门的用户基本只能看公司全员可见的公开文件。需 admin 或自助 `/nick` + 申请 `/dept` 后才有实际可用权限。

---

## 3. 维度1：密级（Clearance / LBAC）

### 3.1 密级定义（5 级）

数字方向：**小 = 高密**。

| 级别 | 名称 | 能看什么 |
|---|---|---|
| 1 | 最高密 | 能看所有文件（1,2,3,4,5） |
| 2 | 机密 | 能看 2,3,4,5 级文件 |
| 3 | 内部 | 能看 3,4,5 级文件 |
| 4 | 受限 | 能看 4,5 级文件 |
| 5 | 公开 | 只能看 5 级文件 |

**密级规则：**
```
文件的密级数字 ≥ 用户的密级数字 → 能看（密级维度通过）
文件的密级数字 < 用户的密级数字 → 不能看（密级维度拒绝）
```

### 3.2 密级存储

- `users.level` — 当前密级（可能是临时提级后的值）
- `users.default_level` — 永久密级（提级回退目标）
- `users.level_expires_at` — 临时提级到期时间，NULL = 永久
- `files.level` — 文件密级

### 3.3 默认密级规则

上传时文件的默认 level = 创建者 level（向上透明、向下需主动降密）。

- 例：level=3 的用户上传文件 → file.level = 3 → level 1/2/3 都能看，level 4/5 不能看
- 可 `/classify foo.md 5` 降密让全员可见
- 不可 `/classify foo.md 1` 提密到自己 level 之上（new_level 必须 ≥ user.level）

### 3.4 临时提级

用户密级可被同部门上级临时提升，默认 24h 到期：

```
/level 张三 3          → 张三 level 改为 3，24h 后自动回退
/level 张三 3 forever  → 张三 level 永久改为 3
```

**回退机制**：懒检查。每次请求时检查 `level_expires_at`，到期则回退到 `default_level`。

```python
def check_level_expiry(user: User):
    if user.level_expires_at and user.level_expires_at < now():
        user.level = user.default_level
        user.level_expires_at = None
        save(user)
```

### 3.5 `/level` 命令约束

提级/降级 `user.level` 时的约束（详见 §12 命令集）：

| 角色 | 约束 |
|------|------|
| admin | 无约束，可改任意用户、任意密级 |
| 非 admin | 1. 新密级数字 ≥ 自己密级数字（不能提到比自己更高密）<br>2. 操作者与目标用户必须存在任意一对同分支部门（多部门时只要有一对匹配即可） |

**数字方向说明**：大 = 低密，只能往更低密方向授权。

**同分支判定**：调用 `users_share_branch(operator, target)`（详见 §2.4）——操作者和目标各自的 dept 列表只要存在任意一对同分支（同部门/祖先/后代），就视为同分支。

举例（单部门）：
- 经理（level=3, dept=研发部）执行 `/level 小明 3`（小明 dept=研发部-前端）：3 ≥ 3 ✅ + 同分支 ✅（研发部 ↔ 研发部-前端）→ 允许
- 经理（level=3, dept=研发部）执行 `/level 小明 2`：2 ≥ 3 ❌ → 拒绝
- 研发部经理执行 `/level 市场小王 3`：3 ≥ 3 ✅ + 跨分支 ❌ → 拒绝

举例（多部门）：
- 操作者 dept=研发部,财务部，目标 dept=研发部-前端：✅（研发部 ↔ 研发部-前端 同分支）
- 操作者 dept=研发部,财务部，目标 dept=审计部：❌（没有一对同分支；财务部与审计部是兄弟）

### 3.6 密级扩展

level 数字无上限（30、50 都行），5 级只是初始默认。admin 用 `/level <昵称> <N> forever` 可设任意值。

---

## 4. 维度2：共享域（Scope）

### 4.1 scope 的本质

`file.scope` 是**文件可见的部门集合**，存储为一个字符串：

| scope 取值 | 含义 | 解析 |
|---|---|---|
| `"all"` | 全公司可见 | 任何 user.dept 都匹配 |
| `"财务部"` | 仅财务部可见 | user.dept 是财务部的祖先或自身时匹配 |
| `"财务部,审计部"` | 多部门可见（部门打通） | user.dept 是列表中任一部门的祖先或自身时匹配 |

**关键约定**：
- `scope="all"` 是保留关键字
- 不再有 `scope="dept"` 这个值（旧的简写已废弃，直接存具体部门 code）
- 多部门用逗号分隔，无空格（如 `fin,audit`）
- 上传时默认 scope = 创建者的部门 code（继承 `user.dept`），或创建者的 `default_scope` 若显式设置

### 4.2 scope 解析规则（实现层）

```python
def parse_scope(scope_str: str) -> list[str] | "ALL":
    """解析 scope 字符串，返回部门列表或 'ALL' 标志"""
    if scope_str == "all":
        return "ALL"
    return [s.strip() for s in scope_str.split(",") if s.strip()]

def user_dept_in_scope(user, file_scope: str) -> bool:
    """判断用户的任意部门是否在文件 scope 内（多部门适配）"""
    parsed = parse_scope(file_scope)
    if parsed == "ALL":
        return True
    user_depts = parse_user_depts(user)  # 用户可能有多个部门
    for user_dept in user_depts:
        if any(is_ancestor_or_same(dept, user_dept) for dept in parsed):
            return True
    return False
```

### 4.3 "视为同部门"的定义（关键概念）

权限判定（特别是 U/S/M）需要判断"操作者是否与文件视为同部门"：

```
视为同部门 = 用户的任意一个部门
           满足：是 file.scope 列表中某个部门的祖先或自身
```

注意：当 `file.scope = "all"` 时不视为打通（全公司可见 ≠ 同部门协作）。视为同部门只对 `file.scope` 是具体部门列表时生效。

```python
def is_treated_as_same_dept(user, file) -> bool:
    """用户的任意部门在 file.scope 列表中（多部门适配）"""
    parsed = parse_scope(file.scope)
    if parsed == "ALL":
        return False  # "all" 不算同部门
    user_depts = parse_user_depts(user)
    for user_dept in user_depts:
        if any(is_ancestor_or_same(dept, user_dept) for dept in parsed):
            return True
    return False
```

**用途**：
- U/S/M 权限判定中的"上级"判定
- 跨部门通过 scope 打通后，视为同部门协作
- 多部门用户场景：只要用户的任意一个部门在 scope 内，就视为同部门

### 4.4 共享域场景示例

```
财务部小张上传财务报表（user.dept = "财务部"）：

  默认 file.scope = "财务部"  （仅财务部可见）
    → 财务部人能看，其他部门看不到

  改为 file.scope = "all"  （全公司可见）
    → 所有人能看，但仍受密级限制

  改为 file.scope = "财务部,审计部"  （部门打通）
    → 财务部和审计部的人能看
    → 财务部/审计部的上级能 USM（改密级/改共享/移动）
    → 视为同部门协作
```

### 4.5 多部门打通的语义

**重要**：`scope = "财务部,审计部"` **不是只读视图**，而是"部门打通"——财务部和审计部的人把它当本部门文件看：

- 财务部/审计部的同级同事：只能读（同级不能协作改）
- 财务部/审计部的上级：能 U/S/M（改密级/改共享/移动）
- 文件作者：全权
- admin：全权

### 4.6 scope=all 时上级 U/S/M 失效（设计选择）

**规则**：当 `file.scope = "all"` 时，`is_treated_as_same_dept` 返回 False，原部门上级**失去**对该文件的 U/S/M 权。仅作者 + admin 能改。

**rationale**：
1. **scope 定义 ownership 域**：发到全域意味着发布后编辑权回归发布者（作者），不再归原部门
2. **权力对称**：若允许上级在 scope=all 后继续 U/S/M，上级也能恶意把 scope 改回窄域压制作者发声——权力双向，单点控制反而更安全
3. **滥用兜底**：作者恶意扩 scope=all 播敏感信息，由 admin + audit_log 兜底（不在权限模型层防御）
4. **罕见场景**：scope=all 主要是公司级公告，单点控制（作者+admin）符合 publish-then-edit 模型

**例外处理**：若上级发现作者的 scope=all 不当，可走 admin 介入（admin 跳过所有检查），或要求作者本人 `/scope share` 改回。

---

## 5. 维度3：操作类型（CRUDSM）

### 5.1 操作类型定义

| 操作 | 含义 | 对应命令 | 说明 |
|---|---|---|---|
| **C** (Create) | 新增文件 | 上传文件 | 目标部门必须在用户部门树路径上 |
| **R** (Read) | 读文件 | `/ls` `/chat` 搜索 | 走密级+共享域两维度判定 |
| **U** (Update) | 改文件属性 | `/classify`（改密级）、`/reassign`（改作者） | 见 §5.4 |
| **S** (Share) | 改共享域 | `/scope share` | 见 §5.5 |
| **D** (Delete) | 删文件 | `/delete` | 见 §5.6 |
| **M** (Move) | 移动文件 | `/move`（未来） | 见 §5.7 |

### 5.2 操作权限公式

```
C = (目标部门 ∈ 用户部门树路径) OR admin

R = 作者是你 OR admin OR (密级判定通过 AND 共享域判定通过)

U = 作者是你 OR admin OR (上级 AND 能 read)
    （例外：/reassign 改作者 仅作者+admin，上级不能）

S = 作者是你 OR admin OR (上级 AND 能 read)

D = 作者是你 OR admin
    （上级不能删下级文件）

M = 作者是你 OR admin OR (上级 AND 能 read)

上级 = 视为同部门 AND (用户密级数字 < 文件密级数字)
```

**重要**：U/S/M 中"上级"路径必须额外满足 `can_read`。如果上级本身看不到文件（例如密级不够或 scope 不允许），就不能改/移该文件。这是为了避免"上级通过 trial-and-error 改自己看不见的文件"。

注意：作者对自己的文件总是 can_read（creator-bypass），所以作者路径下 USM 不受 read 约束。admin 同理。

### 5.3 C (Create) 详解

**权限规则**：目标部门必须在用户的「部门权限域」内（多部门适配）。**部门权限域 = 祖先 + 自身 + 所有后代**。

| 用户部门 | 目标部门 | 能否新增 | 理由 |
|----------|---------|---------|------|
| 前端组 | 前端组 | ✅ | 自己 |
| 前端组 | 研发部（父部门） | ✅ | 祖先（在权限域内） |
| 前端组 | 全公司（根部门） | ✅ | 祖先（在权限域内） |
| 前端组 | 后端组（兄弟部门） | ❌ | 不在权限域（兄弟部门不算） |
| 前端组 | 财务部（跨分支） | ❌ | 不在权限域 |
| 研发部 | 前端组（子部门） | ✅ | **后代（领导能在子部门新增）** |
| 研发部 | 后端组（另一子部门） | ✅ | **后代（同上）** |
| 研发部 | 研发部 | ✅ | 自己 |
| 研发部 | 全公司（父部门） | ✅ | 祖先 |
| 研发部,财务部（多部门） | 财务部-结算组 | ✅ | 财务部的后代 |
| 研发部,财务部（多部门） | 市场部 | ❌ | 不在任一分支的权限域 |
| admin | 任意部门 | ✅ | admin 全权 |

**新增文件属性继承**：
- `file.creator = user.wxid`
- `file.level = user.level`（继承用户密级）
- `file.scope = user.dept`（继承用户完整的多部门字符串，如 "研发部,财务部"）
- 若用户设置 `user.default_scope` 则用该值
- 默认 target_dept 取 user.dept 全部（即 file.scope 继承所有部门）

### 5.4 U (Update) 详解

**包含命令**：`/classify`（改密级）、`/reassign`（改作者）

**权限规则**：
- `/classify`：作者 OR admin OR 上级
- `/reassign`：作者 OR admin（**上级不能改作者**，防止领导抢功）

**`/classify` 附加约束**：
- 必须能 read 该文件
- 新 level 必须 ≥ 自己 level（不能提到自己看不见的范围）
- admin 无约束

**上级 vs 同级判定**（关键）：
```
上级 = 视为同部门 AND (operator.level < file.level)
同级 = 视为同部门 AND (operator.level == file.level)
```

**铁律**：U/S/M（改属性）只有作者/admin/上级能做；**同级同事（含视为同部门的多部门同级）一律不能改属性**。

例：
- 经理（level=3）改员工文件（level=5, 同部门）：
  - 视为同部门？✅
  - 3 < 5？✅ → 上级
  - → 允许改密级

- 经理（level=3）改总监文件（level=2, 同部门）：
  - 视为同部门？✅
  - 3 < 2？❌ → 不是上级
  - level=3 == level=2？❌ → 也不是同级（密级差太大）
  - → 拒绝（既非上级又非同级，纯跨密级）

- 同部门同事（level=4, user.dept=研发部）改属性文件（level=4, scope=研发部）：
  - 视为同部门？✅
  - 4 < 4？❌ → 不是上级
  - 4 == 4？✅ → 同级
  - → 拒绝（**同级不能改属性**）

- 研发部经理改财务部文件（同密级或更高密）：
  - 视为同部门？❌（不同部门，scope 也不打通）
  - → 拒绝

### 5.5 S (Share) 详解

**包含命令**：`/scope share`

**权限规则**：作者 OR admin OR 上级（与 `/classify` 一致）

**业务约束**：改共享域后必须同步 SQLite + frontmatter + DuckDB（详见 §7）。

### 5.6 D (Delete) 详解

**包含命令**：`/delete`

**权限规则**：作者 OR admin

**关键约束**：上级**不能**删下级文件（防误删）。

### 5.7 M (Move) 详解

**包含命令**：`/move`（未来实现）

**权限规则**：作者 OR admin OR 上级（与 U 一致）

**语义**：改变文件的物理路径（同时可能改变 scope，若移动到不同部门目录）。

### 5.8 三维权限全景表

**维度说明**：
- **共享域**：all / 单部门 / 多部门（如 `财务部,审计部`）
- **密级差**：低密看高密（看不到）/ 同密级 / 高密看低密（能看到）
- **操作**：C/R/U/S/D/M

#### 表1：非作者、非 admin 的普通用户

| 共享域 | 密级差 | C | R | U | S | D | M | 判定条件 |
|-------|--------|---|---|---|---|---|---|---------|
| all | 低密看高密 | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | 密级不够看不到 |
| all | 同密级 | ✅ | ✅ | ❌ | ❌ | ❌ | ❌ | 能看到但只能读 |
| all | 高密看低密 | ✅ | ✅ | ❌ | ❌ | ❌ | ❌ | 能看到但只能读 |
| 单部门（同部门） | 低密看高密 | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | 密级不够看不到 |
| 单部门（同部门） | 同密级 | ✅ | ✅ | ❌ | ❌ | ❌ | ❌ | 能看到但只能读 |
| 单部门（同部门） | 高密看低密 | ✅ | ✅ | ✅ | ✅ | ❌ | ✅ | **上级能 USM，不能删** |
| 多部门（含本部门） | 低密看高密 | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | 密级不够看不到 |
| 多部门（含本部门） | 同密级 | ✅ | ✅ | ❌ | ❌ | ❌ | ❌ | 能看到但只能读 |
| 多部门（含本部门） | 高密看低密 | ✅ | ✅ | ✅ | ✅ | ❌ | ✅ | **上级能 USM（视同同部门）** |

#### 表2：作者（自己创建的文件）

| 共享域 | 密级差 | C | R | U | S | D | M | 判定条件 |
|-------|--------|---|---|---|---|---|---|---------|
| 任意 | 任意 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | **作者全权** |

#### 表3：admin

| 共享域 | 密级差 | C | R | U | S | D | M | 判定条件 |
|-------|--------|---|---|---|---|---|---|---------|
| 任意 | 任意 | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | **admin 全权** |

### 5.9 操作 → 用户身份权限矩阵

**列定义（重要）**：
- **作者**：file.creator == user.id
- **上级**：视为同部门（scope 多部门打通也含）+ 用户密级数字 < 文件密级数字 + 能 read
- **同级**：scope 包含用户部门，但不是上级（密级相等或不满足上级条件）
- **跨部门(scope=all)**：通过全公司可见看到，不在文件 scope 的部门列表中
- **跨部门(多部门打通)**：用户部门在 scope 多部门列表中，但不是作者/上级/同级（即 scope 显式列出本部门的"非上级"用户）

| 操作 | 命令 | 作者 | 上级 | 同级 | 跨部门(scope=all) | 跨部门(多部门打通) | admin |
|------|------|------|------|------|------------------|------------------|-------|
| C | 上传文件 | ✅ | ✅ | ✅ | 按部门树路径 | 按部门树路径 | ✅ |
| R | `/ls` `/chat` | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| U | `/classify` | ✅ | ✅ | ❌ | ❌ | ❌ | ✅ |
| U | `/reassign` | ✅ | ❌ | ❌ | ❌ | ❌ | ✅ |
| S | `/scope share` | ✅ | ✅ | ❌ | ❌ | ❌ | ✅ |
| D | `/delete` | ✅ | ❌ | ❌ | ❌ | ❌ | ✅ |
| M | `/move` | ✅ | ✅ | ❌ | ❌ | ❌ | ✅ |

**关键差异**：
- **上级**列：含"视为同部门"语义，包括同部门上级和通过 scope 打通的同部门上级
- **同级**列：scope 含本部门但密级不够或同级，不能改
- **跨部门(scope=all)**列：通过全公司可见看到，不能改
- **跨部门(多部门打通)**列：通过 scope 多部门看到，是"视为同部门"的非上级用户，仍不能改（因为不是上级）

### 5.10 关键发现

1. **跨部门共享域的打通语义**：`scope = "fin,audit"` 不是"只读视图"，而是"部门打通"——财务部和审计部的人把它当本部门文件看，上级能改/移，同级只能读，作者全权。

2. **同部门上级的特权**：单部门 scope + 高密看低密 = 唯一"非作者能改"的情况。

3. **all vs 单部门的区别**：
   - `all`：所有人都能读，但谁都不能改（除非作者/admin）
   - 单部门：本部门人能读，上级能改/移

4. **D（删除）最严格**：只有作者+admin 能删，上级也不能删下级文件（防误删）。

5. **`/reassign` 的特殊性**：虽然属于 U，但上级不能改作者（防止领导抢功）。

### 5.11 核心判定伪代码

```python
# ========== 辅助函数（多部门适配） ==========

def is_treated_as_same_dept(user, file) -> bool:
    """视为同部门：用户的任意部门在 file.scope 列表中"""
    parsed = parse_scope(file.scope)
    if parsed == "ALL":
        return False
    user_depts = parse_user_depts(user)
    for user_dept in user_depts:
        if any(is_ancestor_or_same(dept, user_dept) for dept in parsed):
            return True
    return False

def is_superior(user, file) -> bool:
    """上级：视为同部门 AND 用户密级数字 < 文件密级数字"""
    return is_treated_as_same_dept(user, file) and user.level < file.level

def is_on_dept_path(user, target_dept) -> bool:
    """部门权限域：target_dept 在用户的任意部门的分支内（祖先/自身/后代）"""
    user_depts = parse_user_depts(user)
    for user_dept in user_depts:
        # target 是 user_dept 的祖先或自身 OR user_dept 是 target 的祖先或自身
        if is_same_branch(user_dept, target_dept):
            return True
    return False

# ========== CRUDSM 判定 ==========

def can_create(user, target_dept) -> bool:
    """C：目标部门在用户的多部门树路径并集中"""
    if user.is_admin:
        return True
    return is_on_dept_path(user, target_dept)

def can_read(user, file) -> bool:
    """R：作者 OR admin OR (密级够 AND 任意部门在 scope 内)"""
    if file.creator == user.id:
        return True
    if user.is_admin:
        return True
    if file.level < user.level:
        return False
    return user_dept_in_scope(user, file.scope)

def can_update(user, file) -> bool:
    """U：/classify。作者+admin 直接通过；上级必须能 read 才能改"""
    if file.creator == user.id:
        return True
    if user.is_admin:
        return True
    if not can_read(user, file):
        return False  # 上级必须能看见才能改
    return is_superior(user, file)

def can_reassign(user, file) -> bool:
    """U 子操作：/reassign（上级不能改作者，仅作者+admin）"""
    if file.creator == user.id:
        return True
    if user.is_admin:
        return True
    return False

def can_share(user, file) -> bool:
    """S：/scope share。作者+admin 直接通过；上级必须能 read 才能改"""
    if file.creator == user.id:
        return True
    if user.is_admin:
        return True
    if not can_read(user, file):
        return False
    return is_superior(user, file)

def can_delete(user, file) -> bool:
    """D：仅作者+admin（上级不能删下级文件）"""
    if file.creator == user.id:
        return True
    if user.is_admin:
        return True
    return False

def can_move(user, file) -> bool:
    """M。作者+admin 直接通过；上级必须能 read 才能移"""
    if file.creator == user.id:
        return True
    if user.is_admin:
        return True
    if not can_read(user, file):
        return False
    return is_superior(user, file)

# ========== 附加约束 ==========

def can_classify(user, file, new_level) -> bool:
    """改密级：能 U + 新密级合理"""
    if not can_update(user, file):
        return False
    if user.is_admin:
        return True
    return new_level >= user.level

def can_level(operator, target, new_level) -> bool:
    """提级/降级用户密级（多部门适配：任意一对同分支即可）"""
    if operator.is_admin:
        return True
    if new_level < operator.level:
        return False
    if not users_share_branch(operator, target):
        return False
    return True
```

---

## 6. Casbin 配置

### 6.1 model.conf

```ini
[request_definition]
r = sub, obj, act

[policy_definition]
p = sub, obj, act, eft

[role_definition]
g2 = _, _

[policy_effect]
e = some(where (p.eft == allow))

[matchers]
# 公共辅助（实现层函数，多部门适配）：
#   parse_user_depts(s) → list[dept_code]   （用户可能有多个部门）
#   parse_scope(o.Scope) → "ALL" | list[dept_code]
#   user_dept_in_scope(s, o.Scope) → bool   （用户的任意部门在 scope 内）
#   is_treated_as_same_dept(s, o) → bool    （用户的任意部门在 scope 列表中）
#   is_superior(s, o) → bool                （视为同部门 + 密级数字更小）
#   is_on_dept_path(s, o.TargetDept) → bool （target 在用户多部门权限域内：祖先/自身/后代）

# C: Create（新增文件）
m_create = r.act == "create" \
   && (r.sub.IsAdmin == true || is_on_dept_path(r.sub, r.obj.TargetDept))

# R: Read（读文件）
# 逻辑：作者 OR admin 直接通过；否则走密级 + 共享域判定
m_read = r.act == "read" \
   && (
       r.obj.Owner == r.sub.Id
       || r.sub.IsAdmin == true
       || (r.obj.Level >= r.sub.Level && user_dept_in_scope(r.sub, r.obj.Scope))
   )

# U: Update（/classify 改密级）
# 逻辑：作者 OR admin OR (上级 AND 能 read)
m_update = r.act == "update" \
   && (
       r.obj.Owner == r.sub.Id
       || r.sub.IsAdmin == true
       || (is_superior(r.sub, r.obj) && can_read(r.sub, r.obj))
   )

# S: Share（/scope share 改共享域）
m_share = r.act == "share" \
   && (
       r.obj.Owner == r.sub.Id
       || r.sub.IsAdmin == true
       || (is_superior(r.sub, r.obj) && can_read(r.sub, r.obj))
   )

# D: Delete（/delete 删文件）
# 逻辑：仅作者 OR admin（上级不能删）
m_delete = r.act == "delete" \
   && (r.obj.Owner == r.sub.Id || r.sub.IsAdmin == true)

# M: Move（/move 移动文件）
m_move = r.act == "move" \
   && (
       r.obj.Owner == r.sub.Id
       || r.sub.IsAdmin == true
       || (is_superior(r.sub, r.obj) && can_read(r.sub, r.obj))
   )

# 总 matcher（按 act 分发）
m = m_create || m_read || m_update || m_share || m_delete || m_move
```

### 6.2 关键规则解释

| 规则 | 含义 |
|---|---|
| `g2(r.sub.Dept, p.sub)` | 用户某个部门匹配（多部门时由实现层展开） |
| `r.obj.Owner == r.sub.Id` | creator-bypass（文件作者，直接通过） |
| `r.sub.IsAdmin == true` | admin 全权（直接通过） |
| `r.obj.Level >= r.sub.Level` | 密级判定（文件级 ≥ 用户级） |
| `user_dept_in_scope(r.sub, r.obj.Scope)` | 共享域判定（用户任意部门在 scope 内） |
| `is_superior(r.sub, r.obj) && can_read(r.sub, r.obj)` | 上级判定（视为同部门 + 密级数字更小 + 必须能 read） |
| `is_on_dept_path(r.sub, r.obj.TargetDept)` | Create 时目标部门在用户多部门权限域内（祖先/自身/后代，含跨多层子部门） |

**关键：作者和 admin 短路**。在 R/U/S/M 中，作者或 admin 直接通过，**不走后续密级/scope 判定**。这是因为作者对自己的文件拥有完整权限，与密级无关；admin 同理。

**多部门适配说明**：所有涉及 `r.sub.Dept` 的判定都通过辅助函数包装，实现层自动展开用户的多部门列表进行匹配。Casbin policy.csv 的 `g2, u:<wxid>, <dept>` 行允许一个用户绑定多行（每个 dept 一行），实现层在加载时聚合。

### 6.3 业务层额外约束（不在 Casbin 中表达）

以下约束由代码层强制，不在 Casbin matcher 中表达（避免 matcher 过于复杂）：

| 约束 | 实现位置 |
|------|----------|
| `/reassign` 上级不能改作者 | `can_reassign()` 函数 |
| `/classify` 新 level ≥ 自己 level | `can_classify()` 函数 |
| `/level` 提级约束（同分支+密级方向） | `can_level()` 函数 |

### 6.4 policy.csv

```csv
# 部门继承（g2 支持层级）
# 格式：g2, 子部门, 父部门
g2, 研发部, 全公司
g2, 研发部-前端, 研发部
g2, 研发部-后端, 研发部
g2, 市场部, 全公司
g2, 财务部, 全公司

# 用户→部门绑定（一个用户可绑多行，每行一个部门）
# 格式：g2, u:<wxid>, <dept_code>
g2, u:alice, 研发部
g2, u:bob, 市场部
g2, u:charlie, 研发部-前端
# 多部门用户示例：张三同时归属研发部和财务部
g2, u:zhangsan, 研发部
g2, u:zhangsan, 财务部
```

**注意**：实际部署中用户的部门绑定从 SQLite `users.dept` 字段读取（逗号分隔），由实现层展开为多行 g2 规则。policy.csv 仅作示例。

### 6.5 Casbin 使用注意

- Casbin 的 `r.sub` 是 User 对象（含 `Id`, `Dept`, `Level`, `IsAdmin`）
- Casbin 的 `r.obj` 是 File 对象（含 `Owner`, `Level`, `Scope`，Create 时含 `TargetDept`）
- matcher **不直接读 `r.sub.Dept`**；所有部门判定都通过辅助函数（`parse_user_depts` / `user_dept_in_scope` / `is_treated_as_same_dept` 等）展开用户多部门列表
- `r.sub.Dept` 字段仅作为辅助函数的输入存在，单独访问它无法正确处理多部门
- 辅助函数 `user_dept_in_scope` / `is_treated_as_same_dept` / `is_superior` / `is_on_dept_path` / `users_share_branch` 在 matcher 调用前预计算（或 matcher 内部调用），实现层负责展开用户多部门列表

---

## 7. 数据模型

### 7.1 SQLite：`my_wiki/acl/acl.db`

```sql
-- 部门表
CREATE TABLE departments (
    code        TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    parent_code TEXT,
    created_at  TEXT NOT NULL,
    FOREIGN KEY (parent_code) REFERENCES departments(code)
);

-- 用户表
CREATE TABLE users (
    wxid                    TEXT PRIMARY KEY,
    nick                    TEXT,                        -- 昵称，唯一，用于替代 wxid
    level                   INTEGER NOT NULL DEFAULT 5,  -- 当前密级（可能是临时提级后的值）
    default_level           INTEGER NOT NULL DEFAULT 5,  -- 永久密级（提级回退目标）
    level_expires_at        TEXT,                        -- 临时提级到期时间，NULL=永久
    dept                    TEXT NOT NULL DEFAULT '',    -- 用户所属部门 code 列表（逗号分隔，如 "研发部,财务部"）
    is_admin                INTEGER NOT NULL DEFAULT 0,
    default_scope           TEXT,                        -- 用户自定义默认 scope；NULL=继承 dept
    default_top_k           INTEGER NOT NULL DEFAULT 5,
    default_quote           INTEGER NOT NULL DEFAULT 0,
    created_at              TEXT NOT NULL,
    last_seen_at            TEXT NOT NULL
);

CREATE UNIQUE INDEX idx_users_nick ON users(nick) WHERE nick IS NOT NULL;

-- 源文件表（注意：已删除 dept 字段，scope 完全替代）
CREATE TABLE files (
    page_id        TEXT PRIMARY KEY,
    file_path      TEXT NOT NULL UNIQUE,
    creator        TEXT NOT NULL DEFAULT '',
    level          INTEGER NOT NULL,
    scope          TEXT NOT NULL DEFAULT '',   -- "all" / "财务部" / "财务部,审计部"
    created_at     TEXT NOT NULL,
    classified_at  TEXT NOT NULL
);

-- Wiki 页面 → 源文件映射
CREATE TABLE wiki_sources (
    wiki_page_id     TEXT NOT NULL,
    source_file_path TEXT NOT NULL,
    created_at       TEXT NOT NULL,
    PRIMARY KEY (wiki_page_id, source_file_path)
);

-- 全局操作日志（审计）
CREATE TABLE audit_log (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    actor_wxid      TEXT NOT NULL,                -- 操作者 wxid
    actor_nick      TEXT,                         -- 操作者昵称（快照）
    action          TEXT NOT NULL,                -- 命令名，如 /classify /delete /upload
    target_type     TEXT NOT NULL,                -- "file" / "user" / "dept" / "config"
    target_key      TEXT NOT NULL,                -- 文件路径 / 用户 wxid / 部门 code
    detail          TEXT,                         -- JSON 快照：变更前后的关键字段
    success         INTEGER NOT NULL,             -- 1=成功 0=失败
    error_msg       TEXT,                         -- 失败原因
    created_at      TEXT NOT NULL
);

CREATE INDEX idx_audit_actor ON audit_log(actor_wxid);
CREATE INDEX idx_audit_action ON audit_log(action);
CREATE INDEX idx_audit_target ON audit_log(target_type, target_key);
CREATE INDEX idx_audit_created ON audit_log(created_at);

-- 配置表
CREATE TABLE config (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE INDEX idx_files_level ON files(level);
CREATE INDEX idx_files_scope ON files(scope);
CREATE INDEX idx_files_creator ON files(creator);
CREATE INDEX idx_wiki_sources_page ON wiki_sources(wiki_page_id);
CREATE INDEX idx_wiki_sources_source ON wiki_sources(source_file_path);

-- 初始数据
INSERT INTO departments VALUES
  ('全公司', '全公司', NULL, datetime('now')),
  ('研发部', '研发部', '全公司', datetime('now')),
  ('研发部-前端', '前端组', '研发部', datetime('now')),
  ('研发部-后端', '后端组', '研发部', datetime('now')),
  ('市场部', '市场部', '全公司', datetime('now')),
  ('财务部', '财务部', '全公司', datetime('now'));

INSERT INTO config VALUES ('su_password', 'xiaolv');
```

### 7.2 文件 frontmatter（SQLite 的镜像）

```markdown
---
title: GEO完整操作流程手册
creator: o9cq803y27PGRBtqm2E11zofJ6kg@im.wechat
level: 3
scope: 财务部,审计部
classified_at: 2026-06-29T11:50:00+08:00
---

# 文档正文...
```

**注意**：frontmatter 不再含 `dept` 字段，仅含 `scope`。

### 7.3 真相源约定

- **SQLite 是真相源**：所有判定、查询走 SQLite
- **frontmatter 是镜像**：每次 `/classify` `/scope share` 同时更新两边；启动时若不一致以 SQLite 为准并修正 frontmatter

### 7.4 Embedding 索引（DuckDB）

当前 schema 加 2 列（去掉 dept）：
- `level INTEGER NOT NULL DEFAULT 5`
- `scope TEXT NOT NULL DEFAULT ''`

**操作**：
- 写入 chunk 时一并写入当时的 level/scope
- `/classify` 改密级时同步：`UPDATE chunks SET level=? WHERE page_id=?`
- `/scope share` 改共享域时同步：`UPDATE chunks SET scope=? WHERE page_id=?`
- 查询时配合 Casbin 过滤（详见 §11）

### 7.5 `/classify` 数据流

```
用户发 /classify foo.md 3
  ↓
权限检查（can_classify：作者 OR admin OR 上级；new_level ≥ 自己 level）
  ↓ 通过
SQLite: UPDATE files SET level=3 WHERE file_path='foo.md'
  ↓
frontmatter: 重写 foo.md 头部
  ↓
DuckDB: UPDATE chunks SET level=3 WHERE page_id=foo
  ↓
audit_log: INSERT 一条 /classify 操作记录
  ↓
回复: "✓ foo.md 密级改为 3"
```

### 7.6 `/scope share` 数据流

```
用户发 /scope share foo.md 财务部,审计部
  ↓
权限检查（can_share：作者 OR admin OR 上级）
  ↓ 通过
SQLite: UPDATE files SET scope='财务部,审计部' WHERE file_path='foo.md'
  ↓
frontmatter: 重写 foo.md 头部
  ↓
DuckDB: UPDATE chunks SET scope='财务部,审计部' WHERE page_id=foo
  ↓
audit_log: INSERT 一条 /scope share 操作记录
  ↓
回复: "✓ foo.md 共享范围改为 财务部,审计部"
```

### 7.7 Wiki 页面可见规则（关键）

**Wiki 页面可见 = 它的所有组成源文件都可见（AND 逻辑）**

```
Wiki 页面 "GEO 完整操作手册" = 由 3 个源文件合并：
  - GEO 操作手册.md
  - GEO 常见问题.md
  - GEO 注意事项.md

用户能看前两个，但不能看第三个
  ↓
结果：Wiki 页面不可见（不是全部源文件都可见）
```

---

## 8. 权限判定流程

### 8.1 总流程（按操作类型分发）

```
用户发命令 →
  ↓
解析命令 → 确定 CRUDSM 操作类型（C/R/U/S/D/M）
  ↓
加载 user 对象（懒检查 level_expires_at）
  ↓
加载 file 对象（如果是文件操作）
  ↓
按操作类型分发：
  ┌──────────────────────────────────────┐
  │ C → can_create(user, target_dept)    │
  │ R → can_read(user, file)             │
  │ U → can_update(user, file)           │
  │     + can_classify/can_reassign 附加约束│
  │ S → can_share(user, file)            │
  │ D → can_delete(user, file)           │
  │ M → can_move(user, file)             │
  └──────────────────────────────────────┘
  ↓
返回判定结果（true / false）
```

### 8.2 R（读）判定的三维度检查

```
要读文件 → can_read(user, file)
            ↓
    ┌──────────┴──────────┐
    │                     │
第一步：你是作者？        （是 → 直接通过）
    │                     │
（否）              第二步：你是 admin？
    │                     │
（否）              （是 → 直接通过）
    │                     │
（否）              第三步：密级够吗？
    │                     │
    │           file.level ≥ user.level？
    │                     │
    │              （否 → 拒绝：密级不够）
    │                     │
（是）              第四步：共享域对吗？
    │                     │
    │          user_dept_in_scope(user, file.scope)？
    │          （用户的任意部门在 scope 内）
    │                     │
    │              （否 → 拒绝：部门不在 scope）
    │                     │
（是）→ 允许读
```

### 8.3 R 判定表

| 检查项 | 规则 | 通过 | 拒绝 |
|---|---|---|---|
| 作者 | `file.creator == user.id` | ✅ 通过（作者通吃） | - |
| admin | `user.is_admin == true` | ✅ 通过（admin 全权） | - |
| 密级 | `file.level >= user.level` | - | ❌ 拒绝（密级不够） |
| 共享域 | `user_dept_in_scope(user, file.scope)` | ✅ 通过 | ❌ 拒绝（用户的任意部门都不在 scope） |

### 8.4 U/S/M 判定的"上级"检查

```
要改/共享/移文件 → can_update/can_share/can_move(user, file)
                    ↓
        ┌──────────┴──────────┐
        │                     │
你是作者？              你是 admin？
  ✅允许                  ✅允许
        │                     │
        │              ┌──────┴──────┐
        │              │             │
        │         是上级吗？       其他
        │              │             │
        │           ✅允许          ❌拒绝
        │
      判定上级：
        ├─ is_treated_as_same_dept(user, file)？
        │  （scope 不是 all + 用户的任意部门匹配 scope 列表）
        └─ user.level < file.level？
```

### 8.5 D 判定（仅作者+admin）

```
要删文件 → can_delete(user, file)
            ↓
    ┌──────────┴──────────┐
    │                     │
你是作者？              你是 admin？
  ✅允许                  ✅允许
    │                     │
    │              其他全部 ❌拒绝
    │              （上级也不能删）
```

### 8.6 批量可见性过滤

所有出口统一通过 Casbin 批量判定 `visible_files(user, all_files)` 过滤：

```python
def visible_files(user: User, files: list[File]) -> list[File]:
    check_level_expiry(user)
    requests = [(user, f, "read") for f in files]
    results = enforcer.batch_enforce(requests)
    return [f for f, ok in zip(files, results) if ok]

def visible_pages(user: User, files: list[File]) -> set[str]:
    vis_files = visible_files(user, files)
    vis_paths = {f.file_path for f in vis_files}
    pages = set()
    for page_id, srcs in wiki_sources_grouped.items():
        if srcs.issubset(vis_paths):
            pages.add(page_id)
    return pages
```

**调用点清单（防漏）**：
- `hybrid_search()` — 关键词 + 向量检索范围限定在 visible_pages
- `_chat_simple()` — 组装 LLM 上下文前过滤
- `/ls` — SQLite 查询走 Casbin 批量判定
- `/check` 报告 — 仅 admin，全量（不过滤）
- `/kg` `/fix` — 仅 admin，全量（不过滤）

**禁止**：直接读 raw 文件、直接查 DuckDB 不带过滤、直接遍历 sources 目录——必须经过封装函数。

---

## 9. 真实场景示例

### 9.1 场景1：新员工入职

```
小明第一天上班：

1. 首次通过微信连接 → 自动创建账号：
   - level: 5（最低）
   - dept: ''（未分配）
   - nick: NULL（未设昵称）

2. admin 操作：
   /nick o9cq... 小明
   /dept 小明 研发部-前端
   /level 小明 4 forever

3. 小明上传第一个文档：
   - 自动继承：file.level=4, file.scope=研发部-前端, creator=小明
   - file.scope=研发部-前端 含义：仅研发部-前端的人可见

4. 谁能看到（R 判定）？
   ✅ 小明自己（作者，creator-bypass）
   ✅ 前端组同事（user.dept=研发部-前端，scope=研发部-前端 → 同一节点 ✅）
   ❌ 后端组同事（user.dept=研发部-后端，scope=研发部-前端 → 不匹配）
   ❌ 研发部领导（user.dept=研发部，scope=研发部-前端
       → is_ancestor_or_same(研发部-前端, 研发部)？
       → 研发部-前端 不是 研发部 的祖先 → ❌）
       注：上级看不到下级子组的文件（除非作者改 scope）
   ❌ 市场部（scope 不含市场部）

关键发现：scope=研发部-前端 的文件，只有研发部-前端 的人能看，连研发部经理都看不到。
如果想让经理看到，作者需 /scope share foo.md 研发部（扩大 scope 到父部门）。
```

### 9.2 场景2：临时提级

```
研发部经理（level=3）让员工小明（level=5）临时看 3 级文件：

/level 小明 3
  → 小明 level 改为 3，24h 后自动回退到 5
  → 回复："✓ 小明 密级提至 3（24h 后回退至 5）"

/level 小明 3 forever
  → 小明 level 永久改为 3
  → 回复："✓ 小明 密级提至 3（永久）"
```

### 9.3 场景3：机密财务报表

```
财务部小张（user.dept=财务部）上传财务报表：

文件属性：
- creator: 小张
- level: 2
- scope: 财务部  （继承 user.dept）

完整 R 判定（密级 + 共享域）：
┌──────────────────┬───────┬──────────┬──────────────────────────┐
│ 谁来看            │ 用户级│ 用户部门  │ 判定结果                  │
├──────────────────┼───────┼──────────┼──────────────────────────┤
│ 小明（研发部）    │ 5     │ 研发部   │ ❌不能看                  │
│                  │       │          │ → 密级不够(2<5)          │
├──────────────────┼───────┼──────────┼──────────────────────────┤
│ 财务部同事(5级)   │ 5     │ 财务部   │ ❌不能看                  │
│                  │       │          │ → 密级不够(2<5)          │
│                  │       │          │ → 虽然同部门，但密级先卡  │
├──────────────────┼───────┼──────────┼──────────────────────────┤
│ 财务部经理(3级)   │ 3     │ 财务部   │ ❌不能看                  │
│                  │       │          │ → 密级不够(2<3)          │
│                  │       │          │ → 虽然同部门，但密级先卡  │
├──────────────────┼───────┼──────────┼──────────────────────────┤
│ 财务总监(2级)     │ 2     │ 财务部   │ ✅能看                    │
│                  │       │          │ → 密级够(2≥2) + 同部门   │
├──────────────────┼───────┼──────────┼──────────────────────────┤
│ 非财务部高管(1级) │ 1     │ 研发部   │ ❌不能看                  │
│                  │       │          │ → 密级够(2≥1)            │
│                  │       │          │ → 但 scope=财务部，不在  │
├──────────────────┼───────┼──────────┼──────────────────────────┤
│ 财务部高管(1级)   │ 1     │ 财务部   │ ✅能看                    │
│                  │       │          │ → 密级够(2≥1) + 同部门   │
├──────────────────┼───────┼──────────┼──────────────────────────┤
│ admin            │ -     │ 任意     │ ✅能看                    │
│                  │       │          │ → admin 跳过所有检查      │
└──────────────────┴───────┴──────────┴──────────────────────────┘

关键发现：密级够 ≠ 能看！共享域是第二道门槛。
非财务部的高管即使密级最高，也看不到 scope=财务部 的文件。
```

### 9.4 场景4：高管如何看财务报表

```
如果高管确实需要看财务报表，有几种方式：

方式1：改文件 scope 为 all
  /scope share 财务报表.md all
  → 全公司可见（但密级 2 仍然限制只有 level≤2 的人能看）

方式2：改文件 scope 为指定部门
  /scope share 财务报表.md 研发部
  → 研发部 level≤2 的人也能看

方式3：改文件 scope 为多部门（部门打通）
  /scope share 财务报表.md 财务部,审计部,研发部
  → 三个部门 level≤2 的人都能看
  → 这三个部门的上级能 USM（改密级/共享/移动）

方式4：admin 直接看
  admin 跳过所有检查，无需改文件属性
```

### 9.5 场景5：跨部门提级被拒

```
研发部经理（level=3）想给市场部员工提级：

/level 市场小王 3
  → ❌ 拒绝：市场小王不在研发部或其子部门
  → 需要市场部自己的经理来提，或 admin 操作
```

### 9.6 场景6：上级改下级文件密级（U 权限）

```
前提：小明（level=5, user.dept=研发部-前端）上传 foo.md：
  - creator: 小明
  - level: 5
  - scope: 研发部-前端  （继承 user.dept）

注意：此时研发部经理（user.dept=研发部）看不到 foo.md！
  → user_dept_in_scope(经理, "研发部-前端")？
  → 经理的部门列表 ["研发部"]，scope 列表 ["研发部-前端"]
  → 对每对组合检查 is_ancestor_or_same(scope_dept, user_dept)：
    → is_ancestor_or_same("研发部-前端", "研发部")？
    → "研发部-前端" 不是 "研发部" 的祖先或自身 → False
  → 任意组合都不通过 → ❌
  → 经理 R 判定失败

为了让经理能看，小明扩大 scope：
  /scope share foo.md 研发部
  → file.scope = "研发部"

现在经理（level=3, user.dept=研发部）能 read foo.md：
  → user_dept_in_scope(经理, "研发部")？
  → 经理的部门列表 ["研发部"]，scope 列表 ["研发部"]
  → is_ancestor_or_same("研发部", "研发部") = True ✅
  → 密级 5 >= 3 ✅
  → R 通过

经理执行 /classify foo.md 4（降密让更多人看）：
  → can_classify(经理, foo.md, 4)？
    → can_update(经理, foo.md)？
      → 不是作者，不是 admin
      → can_read？✅（如上）
      → is_superior(经理, foo.md)？
        → is_treated_as_same_dept(经理, foo.md)？✅
          （scope 不是 all + 经理的任意部门 ["研发部"] 在 scope ["研发部"] 中）
        → user.level=3 < file.level=5？✅
        → True
      → ✅ 通过
    → new_level=4 >= user.level=3？✅
  → ✅ 允许
  → 执行：file.level 改为 4
  → audit_log 记录

反例：经理试图改 foo.md 到 level=2（提到自己级别之上）
  → can_classify(经理, foo.md, 2)？
    → can_update ✅（同上）
    → new_level=2 >= user.level=3？❌
  → ❌ 拒绝（不能提到自己看不见的密级）

反例：研发部同级同事（level=4, user.dept=研发部）想改 foo.md（level=4, scope=研发部）
  → can_update(同事, foo.md)？
    → 不是作者，不是 admin
    → can_read？✅（同部门 + 密级 4>=4）
    → is_superior(同事, foo.md)？
      → is_treated_as_same_dept？✅
      → user.level=4 < file.level=4？❌（4 == 4，不是上级）
    → False
  → ❌ 拒绝（**同级同事不能改属性**）

  注：is_superior 要求 strict inequality（user.level < file.level）。
  同部门同密级 = 同级 → 一律拒绝 U/S/M。
  如需修改属性，要么作者本人改，要么找上级（user.level < file.level）改，要么 admin 介入。
```

### 9.7 场景7：多部门打通协作

```
财务部和审计部联合审计项目：

财务总监（level=2, user.dept=财务部）上传审计方案：
  /scope share 审计方案.md 财务部,审计部
  → file.scope = "财务部,审计部"

谁能 R？
  ✅ 财务部 level≥2 的人（scope 含财务部 + 密级够）
  ✅ 审计部 level≥2 的人（scope 含审计部 + 密级够）
  ❌ 研发部任何人（scope 不含研发部）

谁能 U/S/M？
  ✅ 作者（财务总监）
  ✅ admin
  ✅ 财务部/审计部的上级（level<2 的同部门人，视为同部门）
  ❌ 财务部/审计部的同级（level=2，不是上级）
  ❌ 跨部门通过 scope 看到的人（非作者、非 admin、非上级）

谁能 D？
  ✅ 作者（财务总监）
  ✅ admin
  ❌ 其他所有人（包括上级）
```

### 9.8 场景8：作者改自己文件（仍受密级约束）

```
小明（level=5, user.dept=研发部-前端）上传 foo.md：
  → file.creator=小明, file.level=5, file.scope=研发部-前端

注：作者对自己的文件 CRUDSM 全权（不需要走密级/scope 判定），
    但 /classify 仍有"new_level ≥ 自己 level"的业务约束（不能提到自己看不见的密级）。

小明改密级：/classify foo.md 3
  → can_classify(小明, foo.md, 3)？
    → can_update？✅（作者）
    → new_level=3 ≥ user.level=5？❌（3<5，不能提到比自己更高密）
  → ❌ 拒绝（业务层约束：new_level 必须 ≥ 自己 level）

小明改密级：/classify foo.md 5
  → can_classify(小明, foo.md, 5)？
    → ✅（作者 + new_level=5 ≥ 5）
  → 执行

小明改 scope：/scope share foo.md all
  → can_share(小明, foo.md)？✅（作者）
  → 执行：file.scope = "all"

小明删文件：/delete foo.md
  → can_delete(小明, foo.md)？✅（作者）
  → 执行
```

### 9.9 场景9：多部门用户（双部门归属）

```
张三同时归属研发部和财务部：
  user.dept = "研发部,财务部"
  user.level = 3

场景9.1：张三上传文件
  默认继承：file.scope = "研发部,财务部"，file.level = 3
  谁能 read？
    ✅ 研发部 level≤3 的人（user_dept_in_scope 通过研发部）
    ✅ 财务部 level≤3 的人（user_dept_in_scope 通过财务部）
    ❌ 市场部任何人（用户的研发部/财务部都不匹配 → scope 不在）

场景9.2：张三执行 /level 提级某员工
  张三想提级小李（user.dept=研发部-前端）到 level=3
    → can_level(张三, 小李, 3)？
      → 3 >= 3 ✅
      → users_share_branch(张三, 小李)？
        → 研发部 vs 研发部-前端：祖先/后代 ✅
      → ✅ 允许

  张三想提级小王（user.dept=财务部-结算组）到 level=3
    → can_level(张三, 小王, 3)？
      → 3 >= 3 ✅
      → users_share_branch(张三, 小王)？
        → 研发部 vs 财务部-结算组：不同分支 ❌
        → 财务部 vs 财务部-结算组：祖先/后代 ✅
        → 存在一对同分支 → ✅
      → ✅ 允许

  张三想提级小赵（user.dept=审计部）到 level=3
    → can_level(张三, 小赵, 3)？
      → 3 >= 3 ✅
      → users_share_branch(张三, 小赵)？
        → 研发部 vs 审计部：❌
        → 财务部 vs 审计部：❌（兄弟部门，需走"全公司"父节点）
        → 任意对都不同分支 → ❌
      → ❌ 拒绝

场景9.3：张三执行 /create 新增文件到财务部-结算组
  → can_create(张三, target=财务部-结算组)？
    → is_on_dept_path(张三, 财务部-结算组)？
      → 张三的部门权限域 = 研发部分支 ∪ 财务部分支
        = {全公司, 研发部, 研发部-前端, 研发部-后端, 财务部, 财务部-结算组}
      → "财务部-结算组" 在权限域中？✅（财务部的后代）
    → ✅ 允许（领导能在子部门新增，详见 §5.3）

  注：部门权限域含祖先+自身+所有后代。挂在"财务部"的领导能在"财务部-结算组"新增，
      但不能在"市场部"或"研发部-前端"（不在自己分支上）新增。

场景9.4：张三无法作为上级改下级（非自身分支的）文件
  某员工（user.dept=财务部-结算组, level=5）上传文件 foo.md：
    file.creator=员工, file.level=5, file.scope=财务部-结算组

  张三想 /classify foo.md 4（降密）：
    → can_update(张三, foo.md)？
      → 不是作者，不是 admin
      → can_read(张三, foo.md)？
        → user_dept_in_scope(张三, 财务部-结算组)？
          → parsed scope = ["财务部-结算组"]
          → 张三的部门 = ["研发部", "财务部"]
          → 对每对 (scope_dept, user_dept) 检查 is_ancestor_or_same：
            → ("财务部-结算组", "研发部")？❌
            → ("财务部-结算组", "财务部")？❌（财务部-结算组 不是 财务部 的祖先/自身，
               反过来才是，但函数判断方向反了）
          → 任意部门都不匹配 → ❌
        → ❌ 张三 read 不到该文件
      → ❌ 拒绝改

  注：read 判定用的是 user_dept_in_scope（用户部门是 scope 的祖先或自身），
      不是 is_on_dept_path（含后代）。张三的"财务部"是"财务部-结算组"的祖先，
      但 user_dept_in_scope 反向检查：scope_dept 必须是 user_dept 的祖先或自身。
      张三看不到子部门员工上传的"只对子部门可见"的文件——这是预期行为。
      如需让张三看到，员工需 /scope share foo.md 财务部 把 scope 扩到祖先。
```

---

## 10. 上传与 chat 链路

### 10.1 上传链路

```
微信收到文件 →
  下载到 my_wiki/raw/sources/ →
  查 users 表得 user 对象 →
  can_create(user, target_dept=parse_user_depts(user)的并集首项)？
    （默认 target_dept 取 user 部门路径并集中的一个部门，肯定在路径上 → 允许）
  →
  生成 frontmatter:
    creator = <wxid>
    level = <user.level>
    scope = <user.default_scope 或 user.dept>
      - 多部门用户：scope 继承完整多部门字符串（如 user.dept="研发部,财务部" → scope="研发部,财务部"）
      - 单部门用户：scope 继承单部门 code
      - 设了 default_scope：用 default_scope（覆盖继承）
  →
  调 llm_wiki_server 生成 wiki →
  embed 时读 frontmatter.level/scope 写进 DuckDB →
  SQLite files 表插一行 →
  wiki_sources 表登记 Wiki→source 映射 →
  audit_log 记录上传操作 →
  回复："✓ <文件名> 已录入（密级 <level>，scope <scope>）"
```

### 10.2 chat 链路

```
微信问问题 →
  解析 wxid → 查 users 表得 user 对象 →
  懒检查 level_expires_at（到期则回退）→
  hybrid_search 时：
    Step A: 取所有源文件 metadata
    Step B: Casbin 批量判定 → visible_files
    Step C: 查 wiki_sources 映射
    Step D: 聚合到 visible_pages（AND 逻辑）
    Step E: 关键词搜索在 visible_pages 范围内
    Step F: 向量搜索在 visible_pages 范围内
    Step G: RRF 合并
  →
  候选 chunk 全部满足"该用户能看见"
  →
  LLM 生成回复（LLM 不感知密级/scope，只看到过滤后的集合）
  →
  audit_log 记录查询（可选，仅记录元数据不记内容）
```

**关键不变量**：LLM 永远只看到 Casbin 过滤后的集合。即使 LLM 被注入恶意指令，也无法访问未授权文件。

---

## 11. 搜索流程（基于 Casbin）

### 11.1 完整流程

```
用户问问题 →
  ↓
【Step A】拿所有源文件 metadata
  SELECT page_id, file_path, creator, level, scope FROM files
  ↓
【Step B】Casbin 批量判定源文件
  enforcer.batch_enforce([
    (user, {Owner: "wxid_a", Level: 3, Scope: "研发部"}, "read"),
    (user, {Owner: "wxid_b", Level: 2, Scope: "all"}, "read"),
    ...
  ])
  → 得到可见源文件集合 visible_files
  ↓
【Step C】查 Wiki 页面 → 源文件映射
  SELECT wiki_page_id, source_file_path FROM wiki_sources
  ↓
【Step D】聚合到 Wiki 页面级别（AND 逻辑）
  对每个 Wiki 页面:
    它的源文件列表 = [file1, file2, file3]
    如果 {file1, file2, file3} ⊆ visible_files
      → 加入 visible_pages
  ↓
  得到 visible_pages
  ↓
【Step E】关键词搜索（在 visible_pages 范围内）
  for page in visible_pages:
    读取内容 → 关键词匹配 → 打分
  ↓
【Step F】向量搜索（在 visible_pages 范围内）
  search_by_embedding(page_ids=visible_pages)
  ↓
【Step G】合并结果
  关键词 + 向量 → RRF → 返回
```

### 11.2 性能

- 1000 个源文件 → Casbin 批量判定 → < 10ms
- 假设 100 个可见 → 聚合到 50 个可见 Wiki 页面
- 关键词搜索 50 个文件（而不是 1000 个）
- 向量检索在 50 个页面范围内（而不是全部）

**总延时增加 < 20ms**，相比 LLM 调用（500-2000ms）可忽略。

---

## 12. 命令全集

### 12.1 设计原则

- **无下划线**：所有命令名用单词或空格分隔，禁止下划线（手机输入困难）
- **无 `/sudo` 前缀**：admin 是独立标志，路由层基于 `is_admin` 鉴权
- **昵称替代 wxid**：admin 操作时用昵称，不用 wxid
- **`/help` 动态过滤**：根据 `is_admin` 显示不同命令集

### 12.2 全员可用命令（普通用户 + admin）

| 命令 | 行为 | 权限 |
|---|---|---|
| `/help` | 显示当前用户可见命令 | 任何人 |
| `/ls` | 列出自己 can_read 的文件 | 任何人 |
| `/whoami` | 自己的 nick / level / dept / is_admin | 任何人 |
| `/nick <名称>` | 给自己设昵称（唯一，不可重复） | 任何人 |
| `/classify [文件名] <level>` | 改密级（不带文件名=最近上传的） | 作者+admin+上级；new_level ≥ 自己 level |
| `/scope <文件名>` | 查看文件共享范围 | 任何人（但只能看到自己能 read 的文件） |
| `/scope share <文件名> <scope>` | 改共享范围 | 作者+admin+上级 |
| `/default classify <level>` | 改默认上传密级 | 自己（约束：level ≥ 自己 level） |
| `/default scope <scope>` | 改默认上传范围 | 自己 |
| `/default top <N>` | 改默认 top_k（1-50） | 自己 |
| `/default quote on\|off` | 改默认引用开关 | 自己 |
| `/top <N>` | 临时设本次会话 top_k（覆盖 default） | 自己 |
| `/quote` | 临时切换本次会话引用模式（覆盖 default） | 自己 |
| `/level <昵称> <N> [forever]` | 改用户密级 | admin 无约束；非 admin：新密级 ≥ 自己 + 同部门分支 |
| `/su <password>` | 提权 admin（失败静默；已 admin 则无操作） | 任何人 |

**`/level` 约束详解**：

- admin：无约束，可改任意用户、任意密级
- 非 admin：
  - 新密级数字 ≥ 自己密级数字（只能往更低密方向授权，不能提到比自己更高密）
  - 目标用户须与自己**任意一对**同部门分支（同一部门、祖先部门、或后代部门）
    - 多部门场景：操作者和目标各有多个 dept，**只要存在任意一对** dept 同分支即可（详见 §2.6 `users_share_branch`）

举例：
- 研发部经理（level=3）执行 `/level 小明 3`
  - 3 ≥ 3？✅（密级约束通过）
  - 小明在研发部-前端，经理在研发部？✅（同部门分支）
  - → 允许

- 研发部经理（level=3）执行 `/level 小明 2`
  - 2 ≥ 3？❌（不能提到比自己更高密）
  - → 拒绝

- 研发部经理（level=3）执行 `/level 市场小王 3`
  - 3 ≥ 3？✅（密级约束通过）
  - 小王在市场部，经理在研发部？❌（不同部门分支）
  - → 拒绝

- 多部门操作者：张三（dept="研发部,财务部", level=3）执行 `/level 小王 3`（小王 dept=财务部-结算组）
  - 3 ≥ 3？✅
  - users_share_branch？
    - 研发部 vs 财务部-结算组：❌
    - 财务部 vs 财务部-结算组：✅（祖先/后代）
    - 存在一对同分支 → ✅
  - → 允许

**注**：`/top` 和 `/quote` 保留单次命令行为，同时新增 `/default top`、`/default quote` 持久化偏好。临时值优先于 default。

### 12.3 admin 专用命令

| 命令 | 行为 | 权限 |
|---|---|---|
| `/check` | 全量质量检查（全量数据，不过滤） | admin |
| `/kg` | 全量图谱构建 | admin |
| `/fix` | 全量链接丰富 | admin |
| `/status` | 查看任务进度 | admin |
| `/classify [文件名] <level>` | admin 可改任意文件、任意 level（无约束） | admin |
| `/users` | 列出所有用户（nick/level/dept/is_admin/最后活跃） | admin |
| `/depts` | 列出所有部门（code/name/parent） | admin |
| `/level <昵称> <N> [forever]` | 改用户密级（admin 无约束） | admin |
| `/dept <昵称> <部门code>` | 改用户部门。支持单部门（如 `研发部`）或多部门逗号分隔（如 `研发部,财务部`）。会**覆盖**用户原有部门 | admin |
| `/add dept <code> <name> [parent]` | 新增部门 | admin |
| `/del dept <code>` | 删部门（已绑用户/文件则拒绝） | admin |
| `/delete <文件名>` | 删任意文件（含 raw + wiki + embedding + SQLite + wiki_sources） | admin（或作者） |
| `/reassign <文件名> <昵称>` | 改文件 creator | admin（或作者；**上级不能改作者**） |
| `/audit [过滤条件]` | 查询操作日志（§13） | admin |
| `/set su password <new>` | 改 su 密码 | admin |

### 12.4 /check /kg /fix 的密级过滤

这三个命令**仅 admin 可调用**，对全量数据操作（不做密级过滤）：
- 它们维护 wiki/graph 质量，需要看到所有内容
- admin 跳过所有密级检查
- 普通用户 `/help` 不显示这三个命令

普通用户**访问不到 wiki 目录、访问不到 graph**，只能在 chat 里被 LLM 引用——chat 走 Casbin 过滤——L3 保护链完整。

### 12.5 文件名匹配规则

- `/classify <文件名>` `/scope <文件名>` `/delete <文件名>` `/reassign <文件名>` 支持模糊匹配
- 多个匹配 → 列出候选让用户重发
- 0 个匹配 → 报错

### 12.6 /su 安全设计

- 失败静默：返回 `/su` 帮助信息，不暴露"密码错误"
- 成功：写入 `is_admin=1`，永久（除非被降权）
- 已 admin 再调 `/su` 无操作
- 密码存 SQLite config 表（`key='su_password'`），明文

---

## 13. 全局操作日志（审计）

### 13.1 设计原则

**所有写操作都必须记日志**。不仅是 CRUDSM 操作，而是**全部**操作（含失败的尝试）。

理由：
- 权限系统是企业的安全核心，必须有完整审计链
- 上级改下级文件密级可能被滥用（例：经理把员工文件密级从 5 改到 1，员工就看不到了）
- 用户密级变更、部门变更、文件删除等敏感操作需可追溯
- admin 的所有操作需可追溯（admin 权限大，滥用风险高）

### 13.2 日志存储

存 SQLite `audit_log` 表（详见 §7.1 schema）。

### 13.3 记录点清单

| 操作 | action 字段 | target_type | 必记字段 |
|------|------------|-------------|---------|
| 上传文件 | `upload` | `file` | file_path, level, scope, creator |
| `/classify` | `/classify` | `file` | file_path, old_level, new_level |
| `/scope share` | `/scope share` | `file` | file_path, old_scope, new_scope |
| `/reassign` | `/reassign` | `file` | file_path, old_creator, new_creator |
| `/delete` | `/delete` | `file` | file_path |
| `/move`（未来） | `/move` | `file` | file_path, old_path, new_path |
| `/level` | `/level` | `user` | target_wxid, old_level, new_level, expires_at |
| `/dept` | `/dept` | `user` | target_wxid, old_dept, new_dept（多部门存逗号分隔字符串，如 "研发部,财务部"） |
| `/nick` | `/nick` | `user` | wxid, old_nick, new_nick |
| `/default classify` | `/default classify` | `user` | wxid, old_default_level, new_default_level |
| `/default scope` | `/default scope` | `user` | wxid, old_default_scope, new_default_scope |
| `/default top` | `/default top` | `user` | wxid, old_default_top_k, new_default_top_k |
| `/default quote` | `/default quote` | `user` | wxid, old_default_quote, new_default_quote |
| `/add dept` | `/add dept` | `dept` | code, name, parent_code |
| `/del dept` | `/del dept` | `dept` | code |
| `/su` | `/su` | `config` | success（成功/失败） |
| `/set su password` | `/set su password` | `config` | - |
| 命令权限拒绝 | `<command>` | 对应 target | success=0, error_msg |

**不记录的操作**（只读/会话级）：
- `/help` `/whoami` `/ls` `/scope <file>`（查看，非修改）
- `/top <N>` `/quote`（会话级临时设置，不持久化）
- chat 查询本身（可选记录元数据，不记内容）

### 13.4 查询命令

```
/audit                         → 最近 100 条
/audit user=小明               → 小明相关的所有操作（作为 actor 或 target）
/audit action=/delete          → 所有删除操作
/audit action=/classify        → 所有改密级操作
/audit file=foo.md             → foo.md 的所有变更
/audit since=2026-07-01        → 某时间之后
```

`/audit` 仅 admin 可用。

### 13.5 日志保留策略

- 默认保留 1 年（可配置）
- 超期自动归档到 `audit_archive.db`
- 归档可手动清理

---

## 14. 迁移与初始化

### 14.1 启动时自动迁移（幂等）

`web_ui.py` 启动时检测 ACL 系统是否已初始化，未初始化则执行：

1. 创建 `my_wiki/acl/acl.db`
2. 插入 6 个默认部门（含根"全公司"）+ su_password config
3. 扫描 `my_wiki/raw/sources/*.md`：
   - 有 frontmatter 且含 level/creator → 跳过
   - 缺字段 → 迁移为 `creator=''`, `level=5`, `scope=''`
4. SQLite files 表插入对应行
5. 同步 DuckDB chunks 表 level=5, scope=''
6. 初始化 Casbin：
   - 创建 `acl/policy/model.conf`
   - 创建 `acl/policy/policy.csv`
   - 加载 Casbin enforcer
7. 日志："ACL 迁移完成：N 个文件标记为待接管 / level=5"

### 14.2 旧 schema 迁移（从带 file.dept 的版本）

如果 acl.db 已存在且 files 表含 `dept` 字段：

1. 读取每个文件的 `dept` 和 `scope`
2. 转换规则：
   - `scope="all"` → 保持 `scope="all"`
   - `scope="dept"` 且 `dept=<X>` → `scope=<X>`（具体部门 code）
   - `scope="<X>,<Y>"`（多部门）且 `dept=<Z>` → `scope="<X>,<Y>"`（dept 字段被吸收）
3. 写回 files 表新 schema（不含 dept 字段）
4. 同步 frontmatter（删除 dept 行）
5. 同步 DuckDB（删除 dept 列）

### 14.3 users.dept 单部门值兼容（无需迁移）

旧版本 `users.dept` 字段只支持单部门 code（如 `"研发部"`），新版本支持多部门逗号分隔字符串。**单部门值天然兼容**：

- 旧值 `"研发部"` → `parse_user_depts()` 解析为 `["研发部"]`（1 元素列表）
- 等价于该用户只归属一个部门

**无需迁移**：所有单部门用户在多部门逻辑下行为完全等价（任意 dept 匹配 = 唯一那个 dept 匹配）。

### 14.4 现有文档迁移

2 个 GEO 文档：`creator=''`（空，待 bootstrap admin 接管）、`level=5`, `scope=''`。

首个 `/su xiaolv` 成功的真实用户成为 bootstrap admin，**此时回填所有迁移文件的 creator 为该用户 wxid**。

在首个 admin 出现前，迁移文件 creator-bypass 不生效（空 creator 永不匹配），靠 level=5 兜底。

### 14.5 数据一致性校验（启动时）

- 所有 frontmatter 的 level/scope/creator 与 SQLite files 表一致 → 不一致以 SQLite 为准重写 frontmatter
- DuckDB chunks 表 level/scope 与 SQLite files 表一致 → 不一致以 SQLite 为准 UPDATE DuckDB
- wiki_sources 表与实际 wiki 目录一致 → 缺失则补登记
- 临时提级到期用户 → 回退到 default_level

### 14.6 回滚

删掉 `acl.db` + `acl/policy/` 即可回滚到无 ACL 版本。frontmatter 留着不影响旧代码。DuckDB 多出来的 level/scope 列旧代码读不到也兼容。回滚前先备份 `my_wiki/`。

---

## 15. 用户生命周期

```
[新 wxid 出现] → users 表插入：level=5, default_level=5, dept='', is_admin=0
  ↓
[正常使用：上传 / 查询 / chat]
  ↓
（可选）给自己设昵称 /nick 小明
（可选）admin /dept 小明 研发部-前端              ← 单部门
（可选）admin /dept 小明 研发部,财务部            ← 多部门（同属研发部和财务部）
（可选）admin /level 小明 4 forever
（可选）同部门上级 /level 小明 3（临时 24h）
       ↑ 多部门上级：dept=研发部,财务部 的上级可对小明提级
         （任意一对同分支即可，详见 §2.6）
  ↓
（可选）用户 /su xiaolv 自助变 admin
  ↓
（可选）admin /level 小明 5（降回原级）
```

新 wxid 自动最低级（level=5, dept=''），无需审批。admin 或同部门上级主动赋权。

**多部门用户要点**：
- `dept=''`（空）= 未分配，`parse_user_depts()` 返回空列表
- 多部门用逗号分隔存储（`"研发部,财务部"`），无空格
- 多部门用户上传文件时 `file.scope` 继承完整字符串
- 多部门用户的所有 CRUDSM 判定都通过辅助函数自动展开多部门

---

## 16. 实现改动文件清单

### 16.1 新增文件

| 文件 | 作用 |
|---|---|
| `wiki_preprocessor/acl/__init__.py` | 模块入口 |
| `wiki_preprocessor/acl/db.py` | SQLite 连接管理、schema 初始化、迁移 |
| `wiki_preprocessor/acl/models.py` | User / File / Department dataclass |
| `wiki_preprocessor/acl/casbin_adapter.py` | Casbin 集成：转换格式、批量判定、enforcer 单例、辅助函数（user_dept_in_scope / is_treated_as_same_dept / is_superior / is_on_dept_path / users_share_branch / parse_user_depts / user_dept_path_union） |
| `wiki_preprocessor/acl/rules.py` | can_create / can_read / can_update / can_reassign / can_share / can_delete / can_move / can_classify / can_level / visible_files / visible_pages / check_level_expiry |
| `wiki_preprocessor/acl/frontmatter.py` | frontmatter 读写、与 SQLite 同步 |
| `wiki_preprocessor/acl/commands.py` | 命令实现（/classify /scope /level /nick /su 等） |
| `wiki_preprocessor/acl/bootstrap.py` | 启动时迁移逻辑 |
| `wiki_preprocessor/acl/audit.py` | 操作日志记录与查询 |
| `wiki_preprocessor/acl/policy/model.conf` | Casbin 模型定义 |
| `wiki_preprocessor/acl/policy/policy.csv` | Casbin 策略定义 |
| `tests/test_acl_casbin.py` | Casbin 规则单测 |
| `tests/test_acl_rules.py` | 业务规则单测（CRUDSM 各场景） |
| `tests/test_acl_commands.py` | 命令行为单测 |
| `tests/test_acl_audit.py` | 日志记录单测 |

### 16.2 修改文件

| 文件 | 改动 |
|---|---|
| `wiki_preprocessor/web_ui.py` | 启动时调 acl.bootstrap.run()；/api/cli/dispatch 注入 user_id；/api/chat 注入 user 对象到 hybrid_search |
| `wiki_preprocessor/cli_service.py` | KNOWN_COMMANDS 加 /level /nick /dept /audit 等新命令；dispatch 按 is_admin 状态过滤可见命令；普通用户调 admin 专用命令直接拒绝 |
| `wiki_preprocessor/cli_tasks.py` | cmd_ls() 改成走 visible_files；新增 cmd_classify / cmd_scope / cmd_level / cmd_nick / cmd_su / cmd_audit 等；每个命令调用前后写 audit_log |
| `wiki_preprocessor/cli_queue.py` | DEFAULT_TIMEOUTS 加新命令超时 |
| `wiki_preprocessor/embedding.py` | DuckDB schema 加 level/scope 列（去掉 dept）；embed_page 写入；search_by_embedding 加 page_ids 参数 |
| `wiki_preprocessor/hybrid_search.py` | hybrid_search() 加 user 参数，先走 visible_pages 再检索 |
| `wiki_preprocessor/operations.py` | 新加 delete_file()（含 wiki_sources 清理） |
| `wiki_preprocessor/chat_logger.py` | 上传链路写 frontmatter（含 level/scope，不含 dept） |
| `connect/src/main.ts` | main.ts:202 白名单改：动态加入（自动 level=5 + dept=''），新 wxid 写入 SQLite |
| `connect/src/cli/types.ts` | KNOWN_COMMANDS 加新命令 |
| `connect/src/cli/router.ts` | 路由支持 /default /scope /level /audit 子命令；admin 命令扁平化；昵称解析 |
| `config.yaml` | 加 acl.default_level: 5, acl.default_scope: null（NULL=继承 dept） |
| `requirements.txt` | 加 `casbin` 依赖 |

### 16.3 实现顺序

```
Phase 1: acl 模块骨架 + Casbin 集成
  db.py + models.py + casbin_adapter.py + rules.py + model.conf + policy.csv + 单测
  ↓
Phase 2: 启动迁移
  bootstrap.py + frontmatter.py + 现有 2 文档迁移 + 旧 schema 迁移（file.dept → scope）
  ↓
Phase 3: 命令实现 + 日志
  commands.py + audit.py + cli_service.py 路由 + cli_tasks.py 改 /ls + /scope /level /nick /audit
  ↓
Phase 4: 搜索链路改造
  hybrid_search 加 Casbin 过滤 + embedding 加 page_ids 参数 + wiki_sources 维护
  ↓
Phase 5: connect 桥改造
  main.ts 动态白名单 + 上传链路写 frontmatter（含 scope，不含 dept）+ 昵称解析
  ↓
Phase 6: 端到端测试
  双微信号场景验证 + 跨部门权限隔离验证 + 临时提级回退验证 + CRUDSM 各场景验证 + 日志记录验证
```

---

## 17. 扩展性

### 17.1 项目维度

如果未来需要"项目级"权限（跨部门的临时团队）：

```sql
CREATE TABLE projects (
    code       TEXT PRIMARY KEY,
    name       TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE project_members (
    project_code TEXT NOT NULL,
    wxid         TEXT NOT NULL,
    created_at   TEXT NOT NULL,
    PRIMARY KEY (project_code, wxid),
    FOREIGN KEY (project_code) REFERENCES projects(code)
);
```

Casbin Model 增加 `g3` 项目继承，文件 scope 可加入项目 code（如 `scope="project:alpha"`）。

### 17.2 时间维度（临时权限）

当前已通过 `level_expires_at` + 懒检查实现临时提级。未来可扩展到文件级临时授权（如临时给某用户 R 权限 24h）。

### 17.3 操作类型扩展

当前 CRUDSM 6 种操作。未来可扩展（如 `P` = Print 导出、`E` = Export 下载等），Casbin matcher 加新分支即可。

---

## 18. 风险点

1. **全局操作日志**：所有写操作必须记日志（§13），不仅是 CRUDSM，而是全部操作。上级改下级文件密级可能被滥用，日志是唯一追溯手段。日志存储需考虑磁盘占用（默认保留 1 年）。

2. **Casbin 学习曲线**：团队需要熟悉 CONF 配置语法，但比手写权限代码易维护。

3. **Casbin 批量判定性能**：1000 个源文件批量判定 < 10ms，可接受；超过 10k 文件需要加索引或缓存。

4. **Wiki 页面可见判定**：AND 逻辑要求所有源文件都可见，可能让部分内容无法检索（正确行为）。

5. **/check /kg /fix 全量操作**：admin 跑时会读所有密级文件。如果 admin 把敏感内容输出到 chat 是预期行为（admin 跳过密级检查）。

6. **bootstrap 时序**：迁移文件 creator='' 在首个 admin 出现前 creator-bypass 不生效，靠 level=5 兜底（已确认可接受）。

7. **部门层级循环**：parent_code 链需在 add_dept 时检测无环。

8. **wxid 隐私**：`/users` 会暴露所有用户 wxid，仅 admin 可见（可接受）。

9. **回滚前需备份**：删 acl.db 即可回滚，但操作前需备份 my_wiki/。

10. **临时提级遗漏**：懒检查依赖用户请求触发，如果用户 24h 内不活跃则到期后下次请求才回退（可接受，不影响安全性）。

11. **昵称唯一性**：昵称冲突时需提示换一个，避免歧义。

12. **scope 多部门解析**：scope 字符串解析依赖逗号分隔，需处理空格、大小写、无效部门 code 等边界情况。

13. **旧 schema 迁移失败**：从 file.dept 迁移到 scope 时，若旧文件的 scope="dept" + dept=X，需正确转换为 scope=X。迁移失败需有回滚机制。

14. **审计日志膨胀**：长期运行后 audit_log 表可能很大，需定期归档（§13.5）。

15. **su_password 明文存储**：su_password 在 config 表中明文存储（§7.1、§12.6）。任何能读 SQLite 的人（如数据库运维）都能看到。如果部署环境不可信，需要改为 hash 存储（如 bcrypt）+ 防爆破限速。

16. **scope 部门 code 拼写错误**：用户手输 `fin,audit` 时若拼写错（如 `fin,audiit`），scope 不匹配会导致权限静默失败。建议 `/scope share` 时校验每个 dept code 是否存在，不存在则拒绝并提示可用部门列表。

17. **多部门用户权限放大风险**：多部门用户（如 `dept="研发部,财务部"`）在每个 dept 下都获得该 dept 的权限（read 范围、create 范围、对下级用户的 /level 提权范围）。
    - 例：张三（dept="研发部,财务部", level=3）能 read 研发部和财务部的所有 level≥3 文件，能给研发部和财务部的下属员工提级
    - 风险：如果用户被错误赋予敏感部门归属（如同时拥有"研发部,审计部"），可能跨越业务边界
    - 缓解：`/dept` 命令仅 admin 可用；admin 修改前需确认用户的实际工作职责；audit_log 记录 dept 变更便于追溯

18. **多部门 dept 字段格式异常**：`users.dept` 是逗号分隔字符串，需防御以下异常输入：
    - 重复部门（如 "研发部,研发部"）→ 实现层应去重
    - 不存在的部门 code（如 "研发部,foo"）→ `/dept` 命令应在写入前校验每个 code 是否存在于 departments 表
    - 中间空格（如 "研发部, 财务部"）→ `parse_user_depts()` 已 strip，但写入时建议规范化
    - 推荐实现：`/dept` 命令在保存前调用 `validate_dept_codes()` 校验所有 code 存在且去重

---

## 19. 参考资料

- [Apache Casbin 官网](https://casbin.org/)
- [Casbin GitHub](https://github.com/apache/casbin)
- [Casbin 模型语法](https://casbin.org/docs/syntax-for-models/)
- [Casbin 模型库](https://v3.casbin.org/gallery)
- [Casbin 中文文档](https://v1.casbin.org/docs/zh-CN/syntax-for-models)
