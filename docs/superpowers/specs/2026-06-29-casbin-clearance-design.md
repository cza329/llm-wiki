# 基于 Casbin 的企业知识库多维度权限设计

日期: 2026-06-29

---

## 1. 权限体系总览

### 1.1 核心思想：四维度权限控制

```
┌─────────────────────────────────────────┐
│      企业知识库权限体系                   │
│                                           │
│  用户要访问文件 = 需要同时满足：          │
│                                           │
│  ┌─────────┐  ┌─────────┐  ┌─────────┐  │
│  │ 维度1   │  │ 维度2   │  │ 维度3   │  │
│  │ 角色    │  │ 部门    │  │ 密级    │  │
│  │ (RBAC) │  │(Domain) │  │ (LBAC)  │  │
│  └─────────┘  └─────────┘  └─────────┘  │
│       │            │            │        │
│       └────────────┼────────────┘        │
│                    │                     │
│            ┌───────▼───────┐             │
│            │  维度4：共享域  │             │
│            │  (文件可见范围) │             │
│            └───────────────┘             │
│                                          │
│  + 特殊规则：creator-bypass              │
│    （文件作者能看自己的所有文件）         │
└─────────────────────────────────────────┘
```

### 1.2 四个维度

| 维度 | 含义 | 例子 | 判定方式 |
|---|---|---|---|
| **角色** | 职位层级 | 高管/总监/经理/组长/员工 | Casbin `g()` 角色继承 |
| **部门** | 组织架构 | 研发部/市场部/财务部 | Casbin `g2()` 部门继承 |
| **密级** | 信息敏感度 | 1-5级（1最高） | 文件级 ≥ 用户级 |
| **共享域** | 文件可见范围 | all/部门/项目组 | `r.obj.Scope == r.sub.Dept` |

### 1.3 密级定义（5级）

| 级别 | 名称 | 说明 | 能看什么 |
|---|---|---|---|
| 1 | 高管 | 最高密级 | 能看所有文件（1,2,3,4,5） |
| 2 | 总监 | 高级管理层 | 能看2,3,4,5级文件 |
| 3 | 经理 | 中级管理层 | 能看3,4,5级文件 |
| 4 | 组长 | 基层管理 | 能看4,5级文件 |
| 5 | 员工 | 普通员工 | 只能看5级文件 |

**密级规则（小数字 = 高密）：**
```
文件的密级数字 ≥ 用户的密级数字 → 能看
文件的密级数字 < 用户的密级数字 → 不能看
```

---

## 2. 部门与共享域

### 2.1 部门层级

真实公司的部门不是平级的，支持层级继承：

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

**权限继承规则（自下而上）：**
- 前端组能看：前端组 + 研发部（父部门）的文件
- 后端组能看：后端组 + 研发部（父部门）的文件
- 研发部能看：研发部的文件（不包括子组专属文件）

### 2.2 共享域（文件可见范围）

每个文件有 `scope` 属性，决定谁能看到：

| 共享域 | 含义 | 例子 |
|---|---|---|
| `all` | 全公司可见 | CEO发的战略文档 |
| `dept` | 仅本部门可见（含子组） | 技术方案（仅研发部） |
| `研发部` | 仅指定部门可见 | 部门通知 |
| `研发部-前端` | 仅指定子组可见 | 前端组件文档 |
| `manager-*` | 所有经理可见（跨部门） | 管理层会议纪要 |

### 2.3 部门隔离场景示例

```
┌─────────────────────────────────────────────────────────┐
│ 场景：研发部 vs 市场部                                   │
├─────────────────────────────────────────────────────────┤
│                                                         │
│ 研发部小明上传技术方案：                                  │
│   - 密级：3（经理级）                                     │
│   - 部门：研发部                                         │
│   - 共享域：dept（仅本部门）                              │
│                                                         │
│ 结果：                                                   │
│   ✅ 研发部同事能看到（密级≥3 + 同部门）                  │
│   ❌ 市场部看不到（部门不同，即使密级够）                  │
│                                                         │
└─────────────────────────────────────────────────────────┘
```

---

## 3. Casbin 配置

### 3.1 model.conf

```ini
[request_definition]
r = sub, obj, act

[policy_definition]
p = sub, obj, act, eft

[role_definition]
g = _, _
g2 = _, _

[policy_effect]
e = some(where (p.eft == allow))

[matchers]
m = g(r.sub.Role, p.sub) \
   && g2(r.sub.Dept, p.sub) \
   && (r.act == p.act || p.act == "*") \
   && (r.obj.Owner == r.sub.Id || r.obj.Level >= r.sub.Level) \
   && (r.obj.Scope == "all" || r.obj.Scope == r.sub.Dept || r.obj.Scope == r.sub.RoleDept)
```

**关键规则解释：**

| 规则 | 含义 |
|---|---|
| `g(r.sub.Role, p.sub)` | 用户角色匹配（支持继承） |
| `g2(r.sub.Dept, p.sub)` | 用户部门匹配（支持层级继承） |
| `r.obj.Owner == r.sub.Id` | creator-bypass（文件作者能看） |
| `r.obj.Level >= r.sub.Level` | 密级判定（文件级 ≥ 用户级） |
| `r.obj.Scope == "all"` | 全公司可见 |
| `r.obj.Scope == r.sub.Dept` | 部门可见 |
| `r.obj.Scope == r.sub.RoleDept` | 角色所属部门可见（如VP看所有部门） |

### 3.2 policy.csv

```csv
# 角色定义（密级1-5）
p, role:高管, file, read, allow
p, role:总监, file, read, allow
p, role:经理, file, read, allow
p, role:组长, file, read, allow
p, role:员工, file, read, allow

# admin特权
p, role:admin, file, *, allow

# 用户→角色绑定
g, u:alice, role:高管
g, u:bob, role:总监
g, u:charlie, role:员工

# 部门继承（支持层级）
g2, 研发部, 部门
g2, 研发部-前端, 研发部
g2, 研发部-后端, 研发部
g2, 市场部, 部门
g2, 财务部, 部门

# 用户→部门绑定
g2, u:alice, 研发部
g2, u:bob, 市场部
g2, u:charlie, 研发部-前端
```

---

## 4. 数据模型

### 4.1 SQLite：`my_wiki/acl/acl.db`

```sql
-- 部门表
CREATE TABLE departments (
    code        TEXT PRIMARY KEY,  -- 研发部, 市场部, 财务部
    name        TEXT NOT NULL,
    parent_code TEXT,               -- 支持部门层级
    created_at  TEXT NOT NULL,
    FOREIGN KEY (parent_code) REFERENCES departments(code)
);

-- 角色表
CREATE TABLE roles (
    name         TEXT PRIMARY KEY,
    level        INTEGER NOT NULL,  -- 密级1-5
    description  TEXT,
    created_at   TEXT NOT NULL
);

-- 用户表
CREATE TABLE users (
    wxid                    TEXT PRIMARY KEY,
    role                    TEXT NOT NULL,
    dept                    TEXT NOT NULL,
    is_admin                INTEGER NOT NULL DEFAULT 0,
    default_classify_level  INTEGER NOT NULL DEFAULT 5,
    default_scope           TEXT NOT NULL DEFAULT 'dept',  -- dept/all
    created_at              TEXT NOT NULL,
    last_seen_at            TEXT NOT NULL,
    FOREIGN KEY (role) REFERENCES roles(name),
    FOREIGN KEY (dept) REFERENCES departments(code)
);

-- 源文件表
CREATE TABLE files (
    page_id        TEXT PRIMARY KEY,
    file_path      TEXT NOT NULL UNIQUE,
    creator        TEXT NOT NULL DEFAULT '',
    level          INTEGER NOT NULL,      -- 密级1-5
    scope          TEXT NOT NULL DEFAULT 'dept',  -- 共享域
    dept           TEXT NOT NULL DEFAULT '',       -- 文件所属部门
    created_at     TEXT NOT NULL,
    classified_at  TEXT NOT NULL,
    FOREIGN KEY (dept) REFERENCES departments(code)
);

-- Wiki 页面 → 源文件映射
CREATE TABLE wiki_sources (
    wiki_page_id    TEXT NOT NULL,
    source_file_path TEXT NOT NULL,
    created_at      TEXT NOT NULL,
    PRIMARY KEY (wiki_page_id, source_file_path)
);

CREATE INDEX idx_files_level ON files(level);
CREATE INDEX idx_files_scope ON files(scope);
CREATE INDEX idx_wiki_sources_page ON wiki_sources(wiki_page_id);
CREATE INDEX idx_wiki_sources_source ON wiki_sources(source_file_path);

-- 配置表
CREATE TABLE config (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

-- 初始数据
INSERT INTO departments VALUES
  ('研发部', '研发部', NULL, datetime('now')),
  ('研发部-前端', '前端组', '研发部', datetime('now')),
  ('研发部-后端', '后端组', '研发部', datetime('now')),
  ('市场部', '市场部', NULL, datetime('now')),
  ('财务部', '财务部', NULL, datetime('now'));

INSERT INTO roles VALUES
  ('高管', 1, '最高管理层'),
  ('总监', 2, '部门总监'),
  ('经理', 3, '部门经理'),
  ('组长', 4, '团队组长'),
  ('员工', 5, '普通员工');

INSERT INTO config VALUES ('su_password', 'xiaolv');
```

### 4.2 Wiki 页面可见规则（关键）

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

## 5. 权限判定流程

### 5.1 判定顺序

```
用户要访问文件 → 权限判定器（Casbin） → 能否访问？
                      │
        ┌─────────────┼─────────────┐
        │             │             │
    第一步检查      第二步检查    第三步检查
        │             │             │
   ┌────▼────┐   ┌────▼────┐   ┌────▼────┐
   │作者是你？ │   │密级够吗？ │   │部门对吗？ │
   └────┬────┘   └────┬────┘   └────┬────┘
        │             │             │
    ✅直接通过     ❌拒绝        ❌拒绝
    │             （密级不够）  （部门不对）
    │             │             │
    └─────────────┴─────────────┘
                  │
            ✅全部通过 → 允许访问
            ❌任一不通过 → 拒绝访问
```

### 5.2 判定表

| 检查项 | 规则 | 结果 |
|---|---|---|
| **作者** | `r.obj.Owner == r.sub.Id` | ✅通过（作者通吃） |
| **密级** | `r.obj.Level >= r.sub.Level` | ❌拒绝（密级不够） |
| **共享域** | `r.obj.Scope == "all" \|\| r.obj.Scope == r.sub.Dept` | ❌拒绝（部门不对） |
| **角色** | `g(r.sub.Role, p.sub)` | ❌拒绝（角色无权限） |

---

## 6. 真实场景示例

### 6.1 场景1：新员工入职

```
小明（新员工）第一天上班：

1. HR给他开账号：
   - 角色：员工（密级5）
   - 部门：研发部-前端
   - 默认密级：5
   - 默认共享域：dept（部门可见）

2. 小明上传第一个文档：
   - 文件：前端开发规范.md
   - 自动继承：密级5，部门"研发部-前端"，共享域dept

3. 谁能看到？
   ✅ 小明自己（作者）
   ✅ 前端组同事（同一部门）
   ✅ 后端组同事（同一父部门）
   ✅ 研发部领导（父部门）
   ❌ 市场部（不同部门）
   ❌ 财务部（不同部门）
```

### 6.2 场景2：跨部门共享

```
小明写了一个前端组件，想共享给后端组：

文件当前状态：
- 作者：小明
- 部门：研发部-前端
- 共享域：dept（仅前端组可见）

执行命令：/scope share 前端组件.md 研发部-后端

文件状态变更：
- 共享域：研发部-后端（现在后端组也能看到）

结果：
✅ 前端组能看
✅ 后端组能看
❌ 研发部其他组不能看
❌ 市场部不能看
```

### 6.3 场景3：机密财务报表

```
财务部小张上传财务报表：

文件属性：
- 作者：小张
- 部门：财务部
- 密级：2（总监级）
- 共享域：dept

密级判定：
┌──────────────┬───────┬──────────────────────┐
│ 谁来看        │ 用户级│ 判定结果              │
├──────────────┼───────┼──────────────────────┤
│ 小明（研发）  │ 5     │ 2 ≥ 5？❌不能看        │
│              │       │ → 密级不够（主因）    │
├──────────────┼───────┼──────────────────────┤
│ 财务部同事   │ 5     │ 2 ≥ 5？❌不能看        │
│              │       │ → 密级不够           │
├──────────────┼───────┼──────────────────────┤
│ 财务总监     │ 2     │ 2 ≥ 2？✅能看         │
│              │       │ → 密级够 + 同部门    │
├──────────────┼───────┼──────────────────────┤
│ 高管         │ 1     │ 2 ≥ 1？✅能看         │
│              │       │ → 密级够             │
└──────────────┴───────┴──────────────────────┘
```

**小明不能看的主因：密级不够（5 > 2）**

即使小明在财务部，也看不了，因为密级是第一道门槛。

---

## 7. 搜索流程（基于 Casbin）

### 7.1 完整流程

```
用户问问题 →
  ↓
【Step A】拿所有源文件 metadata
  SELECT page_id, file_path, creator, level, scope, dept FROM files
  ↓
【Step B】Casbin 批量判定源文件
  enforcer.batch_enforce([
    (user, {id: "file1", type: "file", level: 3, owner: "wxid_a", scope: "dept", dept: "研发部"}, "read"),
    (user, {id: "file2", type: "file", level: 2, owner: "wxid_b", scope: "all", dept: ""}, "read"),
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

### 7.2 性能

- 1000 个源文件 → Casbin 批量判定 → < 10ms
- 假设 100 个可见 → 聚合到 50 个可见 Wiki 页面
- 关键词搜索 50 个文件（而不是 1000 个）
- 向量检索在 50 个页面范围内（而不是全部）

**总延时增加 < 20ms**，相比 LLM 调用（500-2000ms）可忽略。

---

## 8. 命令全集

### 8.1 普通用户

| 命令 | 行为 |
|---|---|
| `/help` | 显示当前用户可见命令（不含 /check /kg /fix /sudo） |
| `/ls` | 列出自己 `can_read` 的文件 |
| `/whoami` | 自己的 wxid / role / level / dept / default_classify_level |
| `/classify [文件名] <level>` | 改密级（不带文件名=最近上传的） |
| `/scope <文件名>` | 查看文件共享范围 |
| `/scope share <文件名> <scope>` | 改共享范围（dept/all/<dept-code>） |
| `/default classify <level>` | 改默认上传密级 |
| `/default scope <scope>` | 改默认上传范围 |
| `/default top <N>` | 改默认 top_k（1-50） |
| `/default quote on\|off` | 改默认引用开关 |
| `/top <N>` | 临时设本次会话 top_k |
| `/quote` | 临时切换本次会话引用模式 |
| `/su <password>` | 提权 admin（失败静默） |

### 8.2 admin

| 命令 | 行为 |
|---|---|
| `/help` | 显示全部命令（含 /check /kg /fix /sudo） |
| `/check` | 全量质量检查（仅 admin，全量数据） |
| `/kg` | 全量图谱构建（仅 admin） |
| `/fix` | 全量链接丰富（仅 admin） |
| `/status` | 查看任务进度（仅 admin） |
| `/classify [文件名] <level>` | admin 可改任意文件、任意 level |
| `/sudo whoami` | 自己的 wxid |
| `/sudo users` | 列出所有用户 |
| `/sudo depts` | 列出所有部门 |
| `/sudo roles` | 列出角色 |
| `/sudo set_role <wxid> <role>` | 改用户角色 |
| `/sudo set_dept <wxid> <dept>` | 改用户部门 |
| `/sudo add_role <name> <level>` | 新增角色 |
| `/sudo del_role <name>` | 删角色 |
| `/sudo add_dept <code> <name> [parent]` | 新增部门 |
| `/sudo demote [wxid] [role]` | 降级（省 wxid=降自己，省 role=降到 员工） |
| `/sudo delete <文件名>` | 删任意文件 |
| `/sudo reassign <文件名> <wxid>` | 改文件 creator |
| `/sudo set_su_password <new>` | 改 su 密码 |

---

## 9. 迁移与初始化

### 9.1 启动时自动迁移（幂等）

`web_ui.py` 启动时检测 ACL 系统是否已初始化，未初始化则执行：

1. 创建 `my_wiki/acl/acl.db`
2. 插入 5 个默认角色 + 5 个默认部门 + su_password config
3. 扫描 `my_wiki/raw/sources/*.md`：
   - 有 frontmatter 且含 level/creator → 跳过
   - 缺字段 → 迁移为 `creator=''`, `level=5`, `scope='dept', dept=''`
4. SQLite files 表插入对应行
5. 同步 DuckDB chunks 表 level=5（按 page_id UPDATE）
6. 初始化 Casbin：
   - 创建 `acl/policy/model.conf`
   - 创建 `acl/policy/policy.csv`
   - 加载 Casbin enforcer
7. 日志："ACL 迁移完成：N 个文件标记为待接管 / level=5"

### 9.2 现有文档迁移

2 个 GEO 文档：`creator=''`（空，待 bootstrap admin 接管）、`level=5`, `scope='dept', dept=''`。

首个 `/su xiaolv` 成功的真实用户成为 bootstrap admin，**此时回填所有迁移文件的 creator 为该用户 wxid**。

---

## 10. 实现改动文件清单

### 10.1 新增文件

| 文件 | 作用 |
|---|---|
| `wiki_preprocessor/acl/__init__.py` | 模块入口 |
| `wiki_preprocessor/acl/db.py` | SQLite 连接、schema 初始化 |
| `wiki_preprocessor/acl/models.py` | User/File/Role/Department dataclass |
| `wiki_preprocessor/acl/casbin_adapter.py` | Casbin 集成（转换格式、批量判定） |
| `wiki_preprocessor/acl/commands.py` | 命令实现 |
| `wiki_preprocessor/acl/bootstrap.py` | 启动迁移 |
| `wiki_preprocessor/acl/policy/model.conf` | Casbin 模型定义 |
| `wiki_preprocessor/acl/policy/policy.csv` | Casbin 策略定义 |
| `tests/test_acl_casbin.py` | Casbin 规则单测 |

### 10.2 修改文件

| 文件 | 改动 |
|---|---|
| `wiki_preprocessor/hybrid_search.py` | 加 Casbin 过滤逻辑、page_ids 参数 |
| `wiki_preprocessor/embedding.py` | search_by_embedding 加 page_ids 参数 |
| `wiki_preprocessor/cli_tasks.py` | /ls 等命令加 Casbin 过滤 |
| `wiki_preprocessor/web_ui.py` | 启动时初始化 Casbin |
| `connect/src/main.ts` | 动态白名单 |
| `requirements.txt` | 加 `casbin` 依赖 |

### 10.3 实现顺序

```
Phase 1: acl 模块骨架 + Casbin 集成
  db.py + models.py + casbin_adapter.py + model.conf + policy.csv
  ↓
Phase 2: 启动迁移
  bootstrap.py + 现有 2 文档迁移
  ↓
Phase 3: 命令实现
  commands.py + cli_service.py 路由 + cli_tasks.py 改 /ls
  ↓
Phase 4: 搜索链路改造
  hybrid_search 加 Casbin 过滤 + embedding 加 page_ids 参数
  ↓
Phase 5: connect 桥改造
  main.ts 动态白名单
  ↓
Phase 6: 端到端测试
  双微信号场景验证
```

---

## 11. 风险点

1. **Casbin 学习曲线**：团队需要熟悉 CONF 配置语法，但比手写权限代码易维护
2. **Wiki 页面可见判定**：AND 逻辑要求所有源文件都可见，可能让部分内容无法检索（正确行为）
3. **回滚前需备份**：删 acl.db 即可回滚，但操作前需备份 my_wiki/

---

## 12. 扩展性

### 12.1 项目维度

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
    role         TEXT NOT NULL,
    PRIMARY KEY (project_code, wxid),
    FOREIGN KEY (project_code) REFERENCES projects(code)
);
```

Model 增加：

```ini
[role_definition]
g = _, _
g2 = _, _
g3 = _, _     # 项目继承

[matchers]
m = g(r.sub.Role, p.sub) \
   && g2(r.sub.Dept, p.sub) \
   && g3(r.sub.Project, p.sub) \
   && ...
```

### 12.2 时间维度（临时权限）

```sql
CREATE TABLE temporal_permissions (
    wxid      TEXT NOT NULL,
    file_path TEXT NOT NULL,
    start_at  TEXT NOT NULL,
    end_at    TEXT NOT NULL,
    PRIMARY KEY (wxid, file_path)
);
```

---

## 13. 参考资料

- [Apache Casbin 官网](https://casbin.org/)
- [Casbin GitHub](https://github.com/apache/casbin)
- [Casbin 模型语法](https://casbin.org/docs/syntax-for-models/)
- [Casbin 模型库](https://v3.casbin.org/gallery)
- [Casbin 中文文档](https://v1.casbin.org/docs/zh-CN/syntax-for-models)
