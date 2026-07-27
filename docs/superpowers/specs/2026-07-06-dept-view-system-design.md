# 部门视图系统设计（ER 原教旨 · 字段撮合市场）

**日期**：2026-07-06
**作者**：常子安（实习生）+ Claude（brainstorming 协作）
**状态**：Spec（待实现）
**关联文档**：
- `doc/Wiki+TIGRAG设计方案.md`（远期架构）
- `docs/superpowers/specs/2026-06-30-casbin-enterprise-acl-design.md`（权限系统，一期暂不接入）
- `doc/架构设计/03-系统架构全景设计.md`（当前架构）

---

## 0. 一句话定位

> **视图 = ER 原教旨的 `CREATE VIEW`，不存数据。每个部门一个视图。部门 Agent 只能看自己视图的字段清单，从中挑回答员工问题所需的字段，请中台 Agent 取数。视图 SQL 由"LLM 起草 + 人审 + 固化"产生，知识库增量时主动重撮合。**

---

## 1. 背景与动机

### 1.1 业务场景

公司目前 7 人小团队，全员 admin，全员懂业务。不同部门（销售 / 品牌 / 风控 / 客服 / ...）面对同一份企业知识库，关心的是不同的字段子集与不同的字段视角：

- 销售部关心"客户名 / 订单金额 / 客户行业"
- 品牌部关心"品牌资产 / 权威标签 / 媒介覆盖"
- 风控部关心"风险等级 / 合规审查状态 / 法务备注"

如果每个部门都直接读全量 wiki，两个问题：
1. **认知过载**——LLM 上下文被无关字段污染，回答质量下降
2. **未来权限接入难**——一旦权限系统回归，所有部门代码都要重写

### 1.2 与权限系统的关系

- **一期**：全员 admin，不做权限系统
- **铁律**：视图 SQL **禁止引用** `scope / level / clearance / dept` 字段
- **理由**：不是现在防越权，是**防止未来权限系统接入时视图代码大改**。视图系统的语义里物理上不包含权限概念，权限系统升级、加维度时视图一行代码不用改
- **接缝预留**：所有视图执行通过 `ViewExecutor.run(view_name, user_ctx)` 入口，`user_ctx` 现在塞固定 admin，未来换成真实用户对象

### 1.3 与远期 Wiki+TIGRAG 方案的关系

远期 wiki 载体会从 md 迁到 PG SQL，并引入 TIGRAG 双路架构（路 A 读页挑源 + 路 B 图推理）。视图系统：

- **一期只服务路 A**（路 B 一期不做）
- **预留路 B 接缝**：`ViewExecutor` 支持临时表输入，未来路 B 的 PPR 输出可以塞进临时表供视图 JOIN
- **md → SQL 迁移零改动**：通过 `WikiSyncer` 抽象层兜底（详见 §3）

---

## 2. 核心设计原则

| 原则 | 含义 | 反例 |
|---|---|---|
| **ER 原教旨视图** | `CREATE VIEW` 语句，不存数据，每次查询时实时 SELECT | ❌ 物化视图作为最终交付（综合字段物化缓存除外，那是表） |
| **md 是唯一真相源** | 人类编辑 / git / LLM Wiki 编译器都改 md，DuckDB 是只读副本 | ❌ 视图执行结果反向写回 md |
| **LLM 当起草员，不当运行时** | LLM 只在"撮合时刻"参与，固化后视图是确定性 SQL | ❌ 员工每次提问都让 LLM 现写视图 |
| **运行时零 LLM**（综合字段除外） | 视图查询 = 纯 SQL 执行 | ❌ 视图执行时调 LLM 算字段值（综合字段通过物化缓存规避） |
| **最小披露** | 中台 Agent 只返回部门 Agent 实际请求的 i 个字段 | ❌ 一次性返回全部 M 个字段让部门 Agent 自己挑 |
| **视图 SQL 不引用权限字段** | 静态校验禁词 `scope / level / clearance / dept` | ❌ 视图里 `WHERE scope = '销售部'` |

---

## 3. 系统架构

### 3.1 全景图

```
┌─────────────────────────────────────────────────────────────────┐
│  部门员工（人类，全员 admin）                                    │
└────────────────────────────┬────────────────────────────────────┘
                             │ 自然语言提问
                             ▼
┌─────────────────────────────────────────────────────────────────┐
│  部门 Agent（每部门一个 LLM 实例）                               │
│                                                                 │
│  持有：                                                         │
│    - 本部门"字段清单"（M 个字段：名字 + 描述 + 类型）           │
│    - 字段清单从部门视图 SQL 的 SELECT 列派生                    │
│                                                                 │
│  工作（日常）：                                                 │
│    1. 员工提问                                                  │
│    2. LLM 从 M 个字段挑 i 个相关的                              │
│    3. 字段需求传给中台 Agent                                    │
│    4. 拿回数据，组织语言回答员工                                │
└────────────────────────────┬────────────────────────────────────┘
                             │ 字段需求 [field_A, field_C, ...]
                             ▼
┌─────────────────────────────────────────────────────────────────┐
│  中台 Agent                                                      │
│                                                                 │
│  持有：                                                         │
│    - 所有部门视图 SQL（views/dept_*.sql）                        │
│    - 静态校验器（禁词、依赖、语法）                             │
│    - ViewExecutor 入口                                          │
│                                                                 │
│  工作（日常）：                                                 │
│    1. 接收部门 Agent 的字段需求                                 │
│    2. 执行该部门视图 SQL，只 SELECT 请求的 i 个字段              │
│    3. 返回数据                                                   │
│                                                                 │
│  工作（撮合时刻，非日常）：                                     │
│    - 部门上报 K 个字段需求 → LLM 起草撮合 → 人审 → 固化         │
│    - 知识库新 wiki 页 → 主动提议补字段 → 人审                   │
└────────────────────────────┬────────────────────────────────────┘
                             │ CREATE VIEW / SELECT
                             ▼
┌─────────────────────────────────────────────────────────────────┐
│  DuckDB（视图执行引擎 + 物化缓存）                               │
│                                                                 │
│  抽象表（视图永远只引用这些）：                                  │
│    wiki_pages                                                    │
│    wiki_concepts                                                 │
│    wiki_methodologies                                            │
│    wiki_sources                                                  │
│                                                                 │
│  物化缓存（综合字段）：                                          │
│    wiki_compound_cache                                          │
│                                                                 │
│  部门视图（虚拟，CREATE VIEW 注册）：                            │
│    sales_view / brand_view / risk_view / ...                    │
└────────────────────────────┬────────────────────────────────────┘
                             │ WikiSyncer 单向同步
                             ▼
┌─────────────────────────────────────────────────────────────────┐
│  md 文件（唯一真相源）                                           │
│  my_wiki/wiki/concepts/*.md                                     │
│  my_wiki/wiki/methodologies/*.md                                │
│  my_wiki/wiki/sources/*.md                                      │
│                                                                 │
│  【未来迁移到 PG】只改 WikiSyncer，视图/Agent 零改动            │
└─────────────────────────────────────────────────────────────────┘
```

### 3.2 模块清单

| 模块 | 职责 | 一期是否实现 |
|---|---|---|
| **WikiSyncer** | md → DuckDB 抽象表的单向同步（启动全量 + watcher 增量） | ✅ |
| **ViewLoader** | 启动时扫描 `views/dept_*.sql`，注册进 DuckDB | ✅ |
| **ViewValidator** | 静态校验：禁词、字段存在性、依赖无环、语法 | ✅ |
| **ViewExecutor** | 视图执行入口，统一带 `user_ctx` 接缝 | ✅ |
| **CompoundCacheBuilder** | 综合字段物化缓存构建（md 同步时触发） | ✅ |
| **MatchingEngine** | LLM 起草撮合方案（K 个需求 → N 个候选 → M 个映射） | ✅ |
| **IncrementalMatcher** | 知识库新 wiki 页时，主动提议补充字段 | ✅ |
| **ExecutionLogger** | 记录每次视图执行的日志（SQLite） | ✅ |
| **ViewRouter** | 部门 Agent 的字段清单派生与小 LLM 字段挑选（一层封装） | ✅ |

### 3.3 数据流（日常查询）

```
1. 员工问销售部 Agent："这个月有什么大客户？"
2. 部门 Agent LLM 推理：
   - 看自己字段清单 [客户名, 订单金额, 客户摘要(综合), 客户行业]
   - 挑 i=2 个：[客户名, 客户摘要]
3. 部门 Agent → 中台 Agent：{"dept": "sales", "fields": ["客户名", "客户摘要"]}
4. 中台 Agent：
   - 执行 `sales_view`（视图 SQL 不动态改写，按已注册形态跑）
   - 在 Python 层把返回行**按字段名裁列**，只保留请求的 i 列（最小披露）
   - 返回数据
5. 部门 Agent 拿数据 → 组织语言 → 回答员工
```

> **最小披露实现说明**：视图 SQL 在注册时已固化，不在运行时改写。最小披露通过"执行后裁列"实现——DuckDB 跑完整视图 SQL，Python 层用列表推导保留请求字段。这样视图 SQL 始终稳定（便于审计、缓存 EXPLAIN 计划），最小披露是数据流契约不是 SQL 改写。

### 3.4 字段清单派生时机

部门 Agent 持有的"字段清单"（M 个字段名 + 描述）**在 ViewLoader 启动时一次性派生**：

```
启动流程：
  ViewLoader 扫描 views/dept_*.sql
    → 解析每个文件的 YAML 元信息（fields 块）
    → 写入 SQLite: dept_view_fields 表
    → 缓存到部门 Agent 进程内存

运行时（部门 Agent 挑字段）：
  只读 dept_view_fields 表（或内存缓存）
  不再回头解析 SQL 文件
```

字段清单的"刷新时机" = 视图 SQL 文件改动时，由 ViewLoader 重新派生 + 通知部门 Agent 重读缓存。

---

## 4. 数据模型

### 4.1 DuckDB 抽象表 schema（视图唯一可见的表）

视图 SQL **永远只引用**以下 4 张表的名字。这 4 张表由 `WikiSyncer` 从 md 同步而来。

#### `wiki_pages`（主表，所有 wiki 页统一视图）

| 字段 | 类型 | 说明 |
|---|---|---|
| `page_id` | TEXT PK | wiki 页唯一 id（md 文件路径 hash） |
| `canonical_name` | TEXT | 标准名（来自 frontmatter `title`，未来对接 PG 同名字段） |
| `aliases` | TEXT[] | 别名数组（未来字段，一期为空数组） |
| `content_md` | TEXT | 正文全文 |
| `description` | TEXT | frontmatter `description` |
| `type` | TEXT | frontmatter `type`（concept / methodology / source） |
| `tags` | TEXT[] | frontmatter `tags` |
| `related` | TEXT[] | frontmatter `related` |
| `source_files` | TEXT[] | frontmatter `sources` |
| `outlinks` | TEXT[] | 正文中识别出的链接（一期可空） |
| `backlinks` | TEXT[] | 反向链接（一期可空） |
| `version` | INTEGER | 版本号，初始 1，每次同步 +1 |
| `compiled_at` | TIMESTAMP | 同步时间 |
| `human_edited` | BOOLEAN | 是否人工编辑过（一期默认 false） |

#### `wiki_concepts` / `wiki_methodologies` / `wiki_sources`

每张是 `wiki_pages` 的"按 type 切片视图"（DuckDB 视图，不是物理表）：

```sql
CREATE VIEW wiki_concepts AS
SELECT * FROM wiki_pages WHERE type = 'concept';
```

提供给视图作者更直观的表名。

### 4.2 综合字段物化缓存表

```sql
CREATE TABLE wiki_compound_cache (
    page_id TEXT,                    -- 哪条 wiki 页
    field_name TEXT,                 -- 综合字段名（如 客户摘要）
    rendered_value TEXT,             -- LLM 渲染后的值
    template_id TEXT,                -- 模板 id（指向 wiki_compound_templates）
    template_version TEXT,           -- 模板版本（用于失效判断）
    computed_at TIMESTAMP,           -- 算的时间
    PRIMARY KEY (page_id, field_name)
);

CREATE TABLE wiki_compound_templates (
    template_id TEXT PK,
    template_text TEXT NOT NULL,     -- 如 "{canonical_name} 是 {industry} 客户，状态：{description}"
    variables TEXT[] NOT NULL,       -- 模板依赖的变量列表
    version TEXT NOT NULL,
    created_at TIMESTAMP,
    updated_at TIMESTAMP
);
```

**触发时机**：
- md 文件被 `WikiSyncer` 同步进 DuckDB 后
- 对每个使用综合字段的部门视图，检查该 page 是否被影响
- 若受影响：取模板 + 变量 → 调 LLM 渲染 → 写入 `wiki_compound_cache`

### 4.3 部门视图元数据（SQLite，注册表）

```sql
CREATE TABLE dept_views (
    dept_code TEXT PK,               -- 如 sales / brand / risk
    view_name TEXT NOT NULL,         -- 如 sales_view
    sql_file_path TEXT NOT NULL,     -- 如 views/dept_sales.sql
    status TEXT NOT NULL,            -- active / experimental / deprecated
    owner TEXT NOT NULL,             -- 负责人
    version INTEGER NOT NULL,        -- 视图定义版本
    created_at TIMESTAMP,
    updated_at TIMESTAMP
);

CREATE TABLE dept_view_fields (
    dept_code TEXT,
    field_name TEXT,                 -- 部门视图暴露的字段名（如 客户名）
    source_expr TEXT,                -- SQL 表达式（如 canonical_name 或 llm_render(...)）
    field_kind TEXT,                 -- raw（原始字段）/ compound（综合字段）
    description TEXT,                -- 字段含义（部门 Agent 用于挑选）
    template_id TEXT,                -- 仅当 field_kind=compound
    PRIMARY KEY (dept_code, field_name),
    FOREIGN KEY (dept_code) REFERENCES dept_views(dept_code)
);

CREATE TABLE dept_field_requests (
    request_id TEXT PK,
    dept_code TEXT,
    requested_field_name TEXT,       -- 部门上报的原始字段名
    requested_description TEXT,
    matched_field_name TEXT,         -- 撮合后映射到的视图字段（NULL 表示未撮合）
    status TEXT,                     -- pending / matched / unmatched / awaiting_review
    created_at TIMESTAMP,
    reviewed_by TEXT,
    reviewed_at TIMESTAMP
);

CREATE TABLE view_execution_log (
    log_id INTEGER PK,
    timestamp TIMESTAMP,
    dept_code TEXT,
    view_name TEXT,
    view_version INTEGER,
    user_ctx_json TEXT,              -- 一期写死 {"is_admin": true}
    fields_requested TEXT,           -- JSON 数组
    rows_returned INTEGER,
    execution_ms INTEGER,
    caller TEXT,                     -- dept_agent / middle_agent / cli
    status TEXT                      -- success / error / degraded
);
```

---

## 5. 视图定义规范

### 5.1 视图文件位置

```
企业知识库/
├── my_wiki/wiki/...          # wiki 内容（真相源）
├── views/                    # 视图定义（新增）
│   ├── dept_sales.sql
│   ├── dept_brand.sql
│   ├── dept_risk.sql
│   └── README.md             # 自动生成的视图索引
└── ...
```

### 5.2 视图文件格式

每个 `views/dept_<name>.sql` 文件由两部分组成：

```sql
-- =============== 元信息（YAML-in-SQL-comment） ===============
-- dept_code: sales
-- view_name: sales_view
-- description: 销售部视图——客户核心字段
-- status: active
-- owner: 常子安
-- version: 1
-- created: 2026-07-06
-- depends_on: [wiki_pages]
-- forbidden_fields_checked: true
--
-- fields:
--   客户名:
--     kind: raw
--     source: canonical_name
--     description: 客户的标准名称
--   客户备注:
--     kind: raw
--     source: description
--     description: 客户的备注说明（占位示例，对应 wiki_pages.description）
--   客户摘要:
--     kind: compound
--     template_id: customer_summary_v1
--     description: 一句话客户画像
--
-- unmatched_requests:
--   - requested: 风险等级
--     reason: 知识库尚无对应字段
-- =============== 视图 SQL ===============

-- 注意：本示例展示语法。一期 wiki_pages 的实际列集见 §4.1，
-- 若部门需求字段不在 schema 内（如 order_amount/industry），
-- 应在 dept_field_requests 标记为 unmatched，不应硬写进视图 SQL。

CREATE OR REPLACE VIEW sales_view AS
SELECT
    wp.canonical_name AS 客户名,
    wp.description AS 客户备注,                           -- 示例：用现有列
    wcc.rendered_value AS 客户摘要                        -- 与 §4.2 schema 对齐
FROM wiki_pages wp
LEFT JOIN wiki_compound_cache wcc
    ON wcc.page_id = wp.page_id
    AND wcc.field_name = '客户摘要'
WHERE wp.type = 'concept';
```

### 5.3 命名规范

| 项 | 规范 | 示例 |
|---|---|---|
| 视图文件 | `dept_<code>.sql` | `dept_sales.sql` |
| 视图名 | `<code>_view` | `sales_view` |
| 部门 code | 小写英文 | `sales / brand / risk / cs` |
| 字段名（视图输出） | 中文允许，对部门员工友好 | `客户名 / 订单金额` |
| 字段名（底层物理） | 蛇形英文，与 md frontmatter 对齐 | `canonical_name / order_amount` |
| 综合字段模板 id | `<语义>_v<N>` | `customer_summary_v1` |

### 5.4 静态校验规则（ViewValidator）

启动时与"撮合后固化前"都要跑：

| 规则 | 检查内容 | 失败处理 |
|---|---|---|
| R1 语法 | `EXPLAIN <view_sql>` 跑通 | 拒绝注册 |
| R2 表存在性 | `FROM/JOIN` 子句出现的表名 ∈ {wiki_pages, wiki_concepts, wiki_methodologies, wiki_sources, wiki_compound_cache} | 拒绝注册 |
| R3 禁词 | SQL 文本不含 `scope / level / clearance / dept`（作为列名或表名出现） | 拒绝注册 |
| R4 字段存在性 | SELECT 列引用的底层字段 ∈ 实际 schema | 拒绝注册 |
| R5 依赖无环 | 视图引用其他视图时（一期默认禁止） | 拒绝注册 |
| R6 输出含溯源 | SELECT 列里至少包含 `canonical_name` 或其别名（用于反查） | 警告，不拒绝 |
| R7 元信息完整 | YAML 块包含所有必填字段（dept_code / view_name / status / owner / version） | 拒绝注册 |

---

## 6. 撮合机制（MatchingEngine）

### 6.1 撮合的两种触发场景

```
【场景 A：初次撮合】
触发：新部门成立 / 部门上报新一批字段需求
流程：
  1. 部门 Agent 上报 K 个字段需求（字段名 + 描述）
     例：销售部 → [(客户名, "客户的标准名称"),
                  (订单金额, "该客户累计订单金额"),
                  (风险等级, "客户的风控等级")]
  2. 中台 Agent 跑 LLM 起草撮合方案：
     输入：
       - K 个需求
       - 知识库字段池（wiki_pages 所有列 + 已有综合字段）
     输出（JSON）：
       {
         "matched": [
           {"request": "客户名", "source": "canonical_name", "kind": "raw"},
           {"request": "订单金额", "source": "order_amount", "kind": "raw"}
         ],
         "unmatched": [
           {"request": "风险等级", "reason": "知识库无对应字段"}
         ],
         "compound_proposals": []
       }
  3. 写入 dept_field_requests 表，状态 = awaiting_review
  4. 部门 owner 人审：通过 / 拒绝 / 调整映射
  5. 通过的固化进 dept_view_fields + 视图 SQL 文件
  6. ViewLoader 重新加载视图

【场景 B：增量撮合（B1 你选的）】
触发：WikiSyncer 同步了新 wiki 页（新增字段 / 新增 type）
流程：
  1. WikiSyncer 同步完成 → 触发 IncrementalMatcher 钩子
  2. 扫描所有 dept_field_requests 状态 = unmatched 的记录
  3. 对每条 unmatched，跑 LLM 检查"新 wiki 页能不能补上"
  4. 若能补上：
     - 创建一条新的 dept_field_requests（status = awaiting_review）
     - 通知部门 owner review
  5. 部门 owner 通过 → 固化 → 视图 SQL 更新
```

### 6.2 LLM 起草撮合方案的 Prompt 模板

```
[System]
你是企业知识中台的字段撮合引擎。
任务：把部门字段需求映射到知识库实际字段。

可用知识库字段池：
  wiki_pages 表列：
    canonical_name, content_md, description, tags, related,
    source_files, type, version
  （未来 wiki 迁到 PG 时会扩展，但视图 SQL 引用列名不变）

已注册综合字段模板：
  {templates列表：template_id + variables + 描述}

约束：
  - 禁止映射到 scope / level / clearance / dept（权限字段，未来由权限系统管）
  - 字段名语义相近即可（如"客户名" ≈ canonical_name）
  - 找不到匹配时返回 unmatched，不要瞎编

[User]
部门：sales
需求字段（K=3）：
  1. 客户名（客户的标准名称）
  2. 订单金额（该客户累计订单金额）
  3. 风险等级（客户的风控等级）

输出 JSON：
  {
    "matched": [
      {"request": "...", "source": "...", "kind": "raw|compound",
       "template_id": "(若 compound)", "rationale": "..."}
    ],
    "unmatched": [
      {"request": "...", "reason": "..."}
    ]
  }
```

### 6.3 综合字段模板的管理

```python
# 综合字段模板示例
{
    "template_id": "customer_summary_v1",
    "template_text": "{canonical_name} 是来自 {industry} 的客户，当前状态：{description}。",
    "variables": ["canonical_name", "industry", "description"],
    "version": "v1"
}

# 模板更新流程
# 1. 修改 template_text 或 variables → version +1（如 v1 → v2）
# 2. 触发 CompoundCacheBuilder 重新渲染所有受影响 page
# 3. 渲染完成 → wiki_compound_cache 更新
# 4. 视图查询自动读到新值
```

---

## 7. ViewExecutor 与接缝

### 7.1 接口签名

```python
from typing import Optional, Sequence
from dataclasses import dataclass

@dataclass
class UserCtx:
    """视图执行上下文。一期全员 admin，未来权限系统接入时扩展字段。"""
    user_id: str
    is_admin: bool = True            # 一期写死 True
    # 未来扩展：clearance / dept / scope 等


class ViewExecutor:
    def run(
        self,
        view_name: str,
        user_ctx: UserCtx,
        fields: Optional[Sequence[str]] = None,  # 最小披露：只取这些字段
        extra_inputs: Optional[dict] = None,      # 未来路 B 接缝：临时表输入
    ) -> list[dict]:
        """
        执行视图，返回 JSON 行。
        - view_name: 如 'sales_view'
        - user_ctx: 一期固定 admin；未来权限系统套权限过滤
        - fields: None=全部字段；list=只取这些（最小披露）
        - extra_inputs: 一期不用；未来路 B PPR 输出塞这里
        """
        # 1. 校验 view_name 已注册
        # 2. 校验 fields（如有）∈ 该视图暴露的字段集
        # 3. 执行 SQL（含 user_ctx 未来的权限沙箱）
        # 4. 记 ExecutionLogger
        # 5. 返回结果
```

### 7.2 路由层（ViewRouter）

部门 Agent 挑字段时调用：

```python
class ViewRouter:
    """部门 Agent 用：给定员工问题 + 本部门字段清单，挑出 i 个相关字段。"""

    def pick_fields(
        self,
        dept_code: str,
        employee_question: str,
        top_k: int = 3,
    ) -> list[dict]:
        """
        返回：[{field_name, description, confidence}, ...]
        """
        # 1. 从 dept_view_fields 读出本部门所有字段名+描述
        # 2. 小 LLM (qwen3-flash / glm-air) + 关键词规则
        #    双层匹配：规则粗筛 → 模型精排
        # 3. 返回 top_k 个候选字段
```

---

## 8. 同步策略

### 8.1 WikiSyncer 触发时机

| 触发 | 同步范围 | 综合字段缓存 | 增量撮合 |
|---|---|---|---|
| 启动 | 全量 | 全量重建 | 跑一次检查 |
| md 文件改动（watcher） | 改动文件 + 反向链接页 | 受影响 page 重算 | 跑一次检查 |
| LLM Wiki 编译器输出 | 新增/变更页 | 受影响 page 重算 | 跑一次检查 |
| CLI 手动 `python -m view_system sync --file ...` | 指定文件 | 受影响 page 重算 | 跑一次检查 |

### 8.2 CLI 命令

```bash
# 全量重建（慎用）
python -m view_system sync --rebuild

# 增量同步某个 md 文件
python -m view_system sync --file my_wiki/wiki/concepts/认知资产.md

# 查看同步状态
python -m view_system sync --status

# 手动跑某个视图（不同步，直接执行）
python -m view_system run sales_view --fields 客户名,客户摘要

# 触发撮合检查（手动跑 IncrementalMatcher）
python -m view_system match --check

# 部门上报新需求
python -m view_system match --request --dept sales \
    --field "客户生命周期阶段" \
    --desc "客户当前所处的生命周期阶段（潜客/活跃/流失）"
```

---

## 9. 错误处理

| 错误类别 | 具体场景 | 处理 |
|---|---|---|
| **静态错误（注册时拒绝）** | | |
| SQL 语法错 | EXPLAIN 失败 | 拒绝注册，启动报错 |
| 引用不存在的表/字段 | R2/R4 校验 | 拒绝注册 |
| 含禁词 | R3 校验 | 拒绝注册 |
| 元信息不完整 | R7 校验 | 拒绝注册 |
| **运行时错误** | | |
| 视图执行超时 | > 5 秒（可配） | 降级返回 default_view（最小字段集），记日志 |
| 视图执行报错 | SQL runtime error | 降级返回 default_view，记日志 |
| 综合字段缓存缺失 | 物化表里没这条 | 返回 null + 警告日志（不阻塞查询） |
| WikiSyncer 同步失败 | md 解析错 / DuckDB 写失败 | 重试 3 次 → 失败记日志 → 退化到上次同步版本 |
| 字段需求超出视图暴露 | 部门 Agent 挑了视图里没有的字段 | 返回错误 + 列出可用字段集 |
| **撮合错误** | | |
| LLM 输出格式错 | JSON 解析失败 | 重试 1 次 → 仍失败标记 status=needs_human |
| LLM 撮合不合理 | 人审兜底 | 部门 owner 拒绝/调整 |

---

## 10. 审计与版本

### 10.1 执行日志

每次 `ViewExecutor.run()` 必记一条 `view_execution_log`（schema 见 §4.3）。

### 10.2 视图定义变更

- 一期**不做版本化机制**（git 即版本）
- 视图 SQL 改了 → 直接 `CREATE OR REPLACE VIEW` + git commit
- 改坏了 → `git revert`

### 10.3 综合字段模板变更

模板必须版本化（`template_version`），因为缓存失效依赖版本号判断。

### 10.4 default_view（兜底视图）

`default_view` 在视图执行失败 / 超时 / 字段请求无效时降级返回。一期定义：

```sql
CREATE VIEW default_view AS
SELECT
    canonical_name,
    description,
    type,
    source_files
FROM wiki_pages;
```

字段集最小、稳定、不含综合字段（避免缓存依赖）。`ViewExecutor` 降级路径：
- 找不到部门视图 → 跑 `default_view`
- 视图执行报错 / 超时 → 跑 `default_view`
- 部门 Agent 请求的字段名不存在 → 返回错误 + 同时附 `default_view` 的字段清单供重试

---

## 10.5 部署形态

| 组件 | 跑在哪 | 说明 |
|---|---|---|
| DuckDB | 主进程内嵌（in-process） | Python `duckdb.connect('kb_views.duckdb')`，与 SQLite 同进程 |
| SQLite | 主进程内嵌 | 已有，新增 3 张表（dept_views / dept_view_fields / view_execution_log / dept_field_requests） |
| md 文件 | 本地文件系统 | 已有 `my_wiki/wiki/` |
| 视图定义 | 本地 git 文件 | 新增 `views/dept_*.sql` |
| WikiSyncer watcher | 后台线程 | 用 `watchdog` 库监 md 改动 |
| 部门 Agent / 中台 Agent | 与主进程同（一期） | 一期 CLI 调用即可；未来可拆独立服务 |

**一期不做分布式部署**。单机单进程，7 人小团队通过 CLI 或本地 API 访问。

---

## 11. 与远期架构的兼容性

### 11.1 md → PG SQL 迁移

**改动范围**：只改 `WikiSyncer` 一个模块。

```python
# 一期 WikiSyncer（伪代码）
class WikiSyncer:
    def sync(self):
        for md_file in glob('my_wiki/wiki/**/*.md'):
            page = parse_md(md_file)        # 解析 frontmatter + 正文
            duckdb.execute(
                "INSERT INTO wiki_pages ...",
                page
            )

# 未来 WikiSyncer（md 换成 PG）
class WikiSyncer:
    def sync(self):
        rows = postgres.query("SELECT * FROM wiki_pages")  # 直接读 PG
        duckdb.execute("INSERT INTO wiki_pages ...", rows)
```

**零改动部分**：
- 所有视图 SQL（仍然 `SELECT ... FROM wiki_pages`）
- 所有部门 Agent 代码
- 所有中台 Agent 代码
- ViewExecutor / ViewValidator / ViewRouter
- 综合字段物化缓存

### 11.2 TIGRAG 路 B 接入

一期不做路 B，但预留接缝：

```python
# 未来路 B 接入视图系统
result = view_executor.run(
    view_name="ppr_chunk_to_wiki",
    user_ctx=admin_ctx,
    extra_inputs={
        "ppr_output": ppr_result_dataframe   # 喂入 PPR 输出
    },
)
```

`extra_inputs` 参数一期不被任何视图使用，但 API 已留。未来路 B 的"反查 wiki 页"视图可以这样写：

```sql
-- views/ppr_chunk_to_wiki.sql（二期）
CREATE VIEW ppr_chunk_to_wiki AS
SELECT
    ppr.chunk_text,
    wp.canonical_name,
    wp.description AS brief,
    wp.source_files
FROM ppr_output ppr              -- 这是临时表，由 extra_inputs 注入
LEFT JOIN wiki_pages wp
    ON wp.source_files contains ppr.source_file;
```

### 11.3 权限系统接入

```python
# 未来 ViewExecutor.run() 加权限沙箱（一期不做）
def run(self, view_name, user_ctx, fields=None, extra_inputs=None):
    # 1. 视图静态校验（不变）
    # 2. 【新增】权限前置过滤：把 user_ctx 的 clearance/dept 转成 SQL WHERE
    #    套在视图 SQL 外面
    # 3. 执行（不变）
    # 4. 记日志（不变）
```

视图 SQL 一行不改——这就是"视图不引用权限字段"红利的兑现。

---

## 12. 一期不做但预留扩展点

| 扩展点 | 一期处理 | 未来实现方式 |
|---|---|---|
| 业务私有字段（D 方案） | 不做 | 加 `business_fields` 侧车表，视图 SQL LEFT JOIN |
| 视图嵌套 | 禁止 | 一期 R5 拒绝；未来放开到深度 ≤ 2 |
| 路 B 视图 | API 预留 `extra_inputs` | 二期实现 PPR 输出注入 |
| 视图版本化 | git 兜底 | 未来在 `dept_views.version` 字段上加机制 |
| 权限沙箱 | API 预留 `user_ctx` | 未来在 ViewExecutor 内部加权限过滤 |
| 业务字段跨部门共享 | 一部门一视图 | 未来加 `shared_views` 命名空间 |

---

## 13. 一期实施范围（MVP）

### 13.1 必做

按优先级 + 工时估算排序（假设 1 个实习生全职，每周 5 工作日）：

| 优先级 | 模块 | 估算工时 | 备注 |
|---|---|---|---|
| P0 | DuckDB 抽象表 schema + WikiSyncer（md → DuckDB） | 3 天 | 地基，最早完成 |
| P0 | ViewLoader + ViewValidator（7 项静态校验） | 2 天 | 含 R1-R7 全部规则 |
| P0 | ViewExecutor（含 user_ctx 接缝 + 执行后裁列） | 1.5 天 | 最小披露的关键 |
| P0 | ExecutionLogger + SQLite 表 | 1 天 | 简单但必须 |
| P0 | default_view 注册 | 0.5 天 | |
| P1 | CLI 命令（sync / run） | 1 天 | |
| P1 | 1 个真实部门视图落地（建议从销售部开始，字段最直观） | 1 天 | 端到端验证 |
| P2 | CompoundCacheBuilder + 综合字段模板 | 2 天 | 含 LLM 渲染调用 |
| P2 | MatchingEngine（LLM 起草撮合） | 2 天 | 含 prompt 工程 |
| P3 | IncrementalMatcher（增量重撮合） | 1.5 天 | |
| P3 | ViewRouter（部门 Agent 字段挑选） | 1.5 天 | 小 LLM + 关键词 |
| P3 | 第 2、3 个部门视图 | 1.5 天 | |

**总计估算：约 19 工作日（≈ 4 周）**

### 13.2 MVP 砍项建议（如果 4 周不够）

按"砍了不影响主链路验证"排序：
1. **P3 全部砍**（4 天）—— IncrementalMatcher / ViewRouter / 多部门视图先不做，二期再说
2. **P2 砍 MatchingEngine**（2 天）—— 改成"管理员手工写视图 SQL"，跳过 LLM 撮合
3. **P2 砍 CompoundCacheBuilder**（2 天）—— 一期禁用综合字段，所有视图字段都是 raw

最激进砍法：**只做 P0 + P1 + 1 个部门视图** ≈ 8.5 天（不到 2 周），主链路（md → DuckDB → 视图 → 部门/中台 Agent 数据流）能跑通。

### 13.3 不做（一期）

- 路 B 任何模块
- 权限系统接入
- 视图嵌套
- 业务私有字段
- 视图版本化机制
- GUI 管理界面（CLI 够用）

---

## 13.4 测试策略

### 单元测试（必做）

| 模块 | 测试覆盖 |
|---|---|
| WikiSyncer | md 解析、frontmatter 提取、DuckDB 写入幂等、增量同步正确性 |
| ViewValidator | 7 条规则（R1-R7）各造反例验证拒绝注册；正例验证通过 |
| ViewExecutor | 正常执行、字段裁列、超时降级、错误降级、user_ctx 透传 |
| CompoundCacheBuilder | 模板渲染、增量更新、版本失效重算 |

### 撮合黄金集（建议）

构造 10-20 条 `(部门需求, 知识库字段池, 期望撮合结果)` 黄金样本，作为 MatchingEngine 的回归测试集。LLM 输出不稳定，用"撮合结果命中率 ≥ 80%"作为通过线。

### 端到端测试（必做）

构造 1 条完整数据流：
```
准备 3 条测试 md → sync → 注册 1 个测试视图 → 模拟部门 Agent 请求字段
→ 验证返回数据 + 验证 execution_log
```

放在 `tests/test_view_system_e2e.py`。

---

## 14. 风险点

| 风险 | 缓解 |
|---|---|
| LLM 撮合不准（语义错配） | 人审兜底；静态校验拒绝引用不存在字段 |
| 综合字段模板渲染贵（每次同步都要调 LLM） | 模板固化 + 增量渲染（只算受影响 page）+ 模板版本化避免无效重算 |
| WikiSyncer 同步延迟（员工改了 md 但视图没刷新） | watcher 实时增量；CLI 手动同步；日志可见 |
| 部门 Agent 挑字段挑错 | 返回 top-3 候选；最小披露减少污染；后期加反馈机制 |
| 一期不做权限，未来接入成本被低估 | user_ctx 接缝 + 禁词静态校验（双保险） |
| 视图 SQL 写错导致全员工具瘫痪 | 视图注册必须通过 7 项静态校验；保留 default_view 兜底 |

---

## 15. 术语表

| 术语 | 定义 |
|---|---|
| **视图（View）** | ER 原教旨的 `CREATE VIEW`，命名的 SELECT，不存数据 |
| **抽象表** | 视图 SQL 永远只引用的固定表名集合：wiki_pages / wiki_concepts / wiki_methodologies / wiki_sources |
| **WikiSyncer** | md → DuckDB 抽象表的单向同步模块 |
| **部门 Agent** | 每部门一个 LLM 实例，持有本部门字段清单，挑字段 |
| **中台 Agent** | 视图执行 + 撮合引擎 + 与部门 Agent 协调 |
| **撮合（Matching）** | 把部门上报的字段需求映射到知识库实际字段的过程 |
| **综合字段（Compound Field）** | 由 LLM 模板渲染而成的派生字段，物化缓存 |
| **最小披露** | 中台 Agent 只返回部门 Agent 实际请求的 i 个字段，不返回 M 个全部 |
| **禁词** | 视图 SQL 不允许引用的字段：scope / level / clearance / dept |
| **user_ctx** | ViewExecutor 的执行上下文参数，一期塞 admin，未来塞真实用户对象 |

---

## 16. 下一步

1. **本 spec 经用户 review 通过** → 进入 `writing-plans` 阶段
2. 写实施 plan（拆任务、定依赖、给测试清单）
3. 按 plan 落地代码
