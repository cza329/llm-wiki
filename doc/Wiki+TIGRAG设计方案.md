LLM Wiki：GitHub Gist：https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f；nashusu/llm_wiki 开源项目：https://github.com/nashsu/llm_wiki
TIGRAG论文：Efficient Retrieval-Augmented Generation via Token Co-occurrence Graphs, arXiv:2606.30093

---

# Wiki + TIGRAG 企业知识中台 · 设计全景

## 一、总体架构（三层）

```
┌──────────────────────────────────────────────────────────────┐
│                    用户层（LLM 对话窗）                       │
│  人问 → LLM 接收 → 中台路由分发 → 返回答案 + 溯源引用       │
└──────────────────────┬───────────────────────────────────────┘
                       │
┌──────────────────────▼───────────────────────────────────────┐
│                   路由分发层（在线）                          │
│                                                              │
│  普通问（约 80%）                   复杂问（约 20%）         │
│  ┌────────────────────┐    ┌──────────────────────────────┐ │
│  │ 路 A：Wiki 读页挑源 │    │ 路 B：TIGRAG 推理 + 燃料注入 │ │
│  │ 零向量、轻量、grep  │    │ 向量仅用于 rerank + 超级chunk│ │
│  └────────┬───────────┘    └────────┬─────────────────────┘ │
└───────────┼──────────────────────────┼───────────────────────┘
            │                          │
┌───────────▼──────────────────────────▼───────────────────────┐
│                     索引与存储层（离线）                      │
│                                                              │
│  ┌─────────────────┐    ┌──────────────────────────────┐     │
│  │ Wiki 编译资产层  │    │ TIGRAG 检索索引层            │     │
│  │ PG：wiki_pages   │    │ PG：token 共现图 G_total    │     │
│  │ 人读级 md        │    │ 含 Wiki 定向边注入          │     │
│  │ 审计/版本/复利   │    │ 向量库：raw chunk emb       │     │
│  └────────┬─────────┘    │ 向量库：超级 chunk emb      │     │
│           │              └──────────────────────────────┘     │
│           └─────────── 燃料注入 ──────────────→               │
│              三处燃料位注入 TIGRAG                            │
└──────────────────────────────────────────────────────────────┘
```

---

## 二、离线侧：编译 + 建图 + 注入（一次做完，增量更新）

### 2.1 Wiki 编译（LLM，原教旨频度）

**输入**：新 raw doc（合同/研报/工单/手册）
**输出**：`wiki_pages` 表（PG）

每页包含：
- `canonical_name` + `aliases`（消歧标准名）
- `content_md`（人读级正文：摘要、属性列表、段落、争议点、时间线）
- `outlinks` / `backlinks`（LLM 认的语义链接）
- `source_files`（指向 raw/ 源文件路径列表）
- `version`、`compiled_by`、`human_edited`、`compiled_at`

**编译规则**：
- 高值子域（法务/合规/研报）：每新 doc → LLM 改 10-15 旧页（原教旨频度）
- 低值子域（客服工单）：降频，每 100 新 doc 批量重编一次受影响的 canonical 页

### 2.2 TIGRAG 建图（零 LLM，纯统计）

**输入**：raw doc chunk（6 句一切）
**过程**：
1. tokenize → 去停用词 → 滑窗 w=4 共现计数 → **G_base**（词共现加权无向图）
2. **Wiki 燃料注入 → G_total**（两处定向边，纯统计操作，零 LLM）

| 注入 | 来源 | 去向 | 权重原则 |
|---|---|---|---|
| ① canonical↔源 chunk 高频词 | wiki_pages.canonical + source_files | 该页挂的 raw chunk 里的 top 高频词 | 高于滑窗共现（×1.5） |
| ② canonical↔outlinks 锚 | wiki_pages.canonical + outlinks | outlinks 目标的 canonical | 高于注入①（×2.0） |

### 2.3 向量库构建（TIGRAG 原生 + 超级 chunk）

- **Raw chunk embedding**：每个 raw chunk → embedding → 向量库（供路 B rerank 用）
- **超级 chunk embedding**：wiki_pages.content_md 正文切段（摘要/属性/关键段落）→ embedding → 向量库（供路 B 三处燃料位用）

---

## 三、在线侧：双路并行，按需路由

### 3.1 路由规则（MVP 先简单规则，后续可加意图分类）

| 判断依据 | 路由到 |
|---|---|
| query 含明确的 canonical 名（"数据安全法""请假流程"） | 路 A（Wiki 读页） |
| query 短、FAQ 类、定义类 | 路 A |
| query 含多实体 + 桥接词（"A 收购 B 后 C 产线市占率"） | 路 B（TIGRAG） |
| query 含数值/聚合/对比（"TOP10""变化""差异"） | 路 B |
| 两路都跑，取分数高者 | 兜底 |

---

### 3.2 路 A · 普通问（零向量，轻量，LLM 读页挑源）

```
用户问："请假流程是什么"

Step 1：LLM 读 index.md + wiki_pages（上下文窗口）
  → 识别"请假"→ canonical "leave_policy"页
  → 读该页整 md（摘要+属性+段落）
  → 判断"这页够答"或"需要跳源"

Step 2：如果够答（FAQ max）
  → 直接贴页摘要 + 溯源引用（source_files）
  → 结束

Step 3：如果不够（要细节）
  → LLM 从页的 source_files 选路径
  → tool_call 输出 "raw/policies/leave_policy_2024.md"
  → 代码 grep 路径 → cat 取源文件内容
  → LLM 读源文件内容 + 页摘要 → 拼答案

特点：
  ✅ 零向量（LLM 读 md 在上下文，grep 是文件名定位）
  ✅ 轻量（不需要 embedding、不需要向量库）
  ✅ 复利（第 1 人问编页 → 第 1000 人问直接读页）
```

---

### 3.3 路 B · 复杂多跳（TIGRAG 推理 + Wiki 燃料三处注入）

```
用户问："苹果收购后 iPhone 市占率变化"

【燃料位① · PPR 种子加权】
  Step 1：query NER → "苹果""收购""iPhone""市占率"
  Step 2：撞 wiki.canonical → "苹果(公司)"页命中
  Step 3：query emb × "苹果(公司)"页摘要段 emb = 0.85（高匹配）
  Step 4：→ canonical + outlinks("收购""iPhone""库克") 进 PPR 种子，权重 ×1.5
  （作用：PPR 起点更准，不漂移到"苹果(水果)"）

【燃料位② · PPR 扩散 + 候选池追加浓缩信息】
  Step 5：PPR 在 G_total（含 Wiki 定向边）上滚
  Step 6：滚出 raw chunk 列表（挂"苹果(公司)"和"收购"相关源的 chunk）
  Step 7：反查这些 raw chunk 挂的 wiki 页 → "苹果(公司)"页的超级 chunk 段（摘要/属性/争议）也拽进候选池
  Step 8：候选池 = {raw_chunks} ∪ {超级 chunk 段}，标 parent_page_id 簇
  （作用：LLM 读时"浓缩汁 + 原材料"一起端，Wiki定位、源文件验细节）

【燃料位③ · Rerank 混排】
  Step 9：BM25 × PPR 权重 → 动态截断 0.8
  Step 10：embedding cosine rerank（query × raw_emb 和 query × 超级chunk_emb 混排）
  Step 11：top-N 进 LLM

【LLM 读候选】
  Step 12：浓缩汁（超级 chunk "苹果(公司)"属性段"收购日期:2014、金额:30亿"）
          + 源文件（raw chunk "iPhone 市占率 2013-2015 逐年"段落）
  Step 13：拼答案"收购后市占从 15%→18%" + 溯源引用

特点：
  ✅ 向量仅用于 rerank 和超级 chunk 语义匹配（非首轮召回）
  ✅ 三处燃料位确保 Wiki 编译产物全程参与推理，不是撞中即止
  ✅ 比纯 TIGRAG 多跳更准（远程边 + 种子加权 + 汁料同簇）
```

---

## 四、数据流全景（一张图讲完）

```
raw doc 进来
  │
  ├─→ [Wiki 编译器] → wiki_pages（canonical + md + outlinks + source_files + version）
  │       │
  │       ├─→ 燃料位①：canonical + outlinks → 注 TIGRAG 图（定向边）
  │       ├─→ 燃料位②：md 正文切段 → 超级 chunk emb → 向量库
  │       └─→ 燃料位③：source_files → 反查 raw chunk 时追加浓缩信息
  │
  └─→ [TIGRAG 建图器] → G_base（滑窗共现）→ 加 Wiki 定向边 → G_total
       │
       └─→ raw chunk emb → 向量库（供 rerank）

用户 query 进来
  │
  ├─→ 路由判断
  │     ├─ 普通问 → 路 A：LLM 读 wiki_pages → tool_call 源路径 → grep 取 raw → 答
  │     └─ 复杂问 → 路 B：PPR 种子加权（燃料①）→ PPR 滚 → 追加浓缩信息（燃料②）→ rerank（燃料③）→ 答
  │
  └─→ 答案 + 溯源引用返回
```

---

## 五、关键设计原则（PM 决策备忘）

| 原则 | 含义 | 影响 |
|---|---|---|
| **路 A 零向量** | 普通问不走 embedding、不走向量库 | 符合你"轻量、grep 文件名"初衷 |
| **路 B 向量仅辅助** | 向量只用于 rerank 和超级 chunk 语义匹配，不是首轮召回 | 比朴素 RAG 轻一档（朴素 RAG 是向量首轮 + rerank 二轮） |
| **Wiki 燃料三处注入** | canonical/outlines/source_files 注图；正文切段注候选池；页摘要注种子加权 | 不是"撞库"，是全程参与推理 |
| **超级 chunk 不进图** | 不进 token 共现图，只进候选池（避免 LLM 二手料污染图） | 稳，PPR 滚的还是 raw chunk |
| **子域分级编译** | 高值原教旨频度，低值降频 | 控制编译 LLM 成本 |
| **人工审计独立** | wiki_pages SQL版本 + diff + human_edited 标志，前端渲染 | 你自会做，架构预留接口 |

---

## 六、MVP 版本建议（第一阶段）

| 模块 | MVP 做啥 | 不做啥 |
|---|---|---|
| Wiki 编译 | 高值子域原教旨频度，低值子域只编 initial | 低值子域 delta 编译（第二版） |
| TIGRAG 建图 | G_base + Wiki 定向边注入（两处） | 超级 chunk 进候选池（第二版） |
| 路 A | LLM 读 wiki 页 + tool_call 源路径 + grep 取 raw | file-back 复利（第三版） |
| 路 B | PPR 种子加权（燃料①）+ PPR 滚 + rerank | 超级 chunk 拽汁（燃料②③第二版） |
| 向量库 | raw chunk emb（TIGRAG 原生必需） | 超级 chunk emb（第二版） |
| 路由 | 规则路由（canonical 命中/实体数/数值词） | 意图分类模型（第三版） |

**MVP 核心链路**：
- 普通问：路 A 零向量 ✅
- 复杂问：路 B PPR + Wiki 种子加权 + rerank ✅（向量仅 rerank 一处）
- 超级 chunk 燃料：第二版再加，MVP 先跑通基础 TIGRAG

---

## 七、一句话收

> **路 A（Wiki 读页挑源 + grep 取 raw）= 零向量、轻量、复利，管 80% 普通问；路 B（TIGRAG PPR + Wiki 燃料三处注入 + 超级 chunk 向量辅助）= 向量仅辅助 rerank、Wiki 编译产物全程参与推理、不是撞库是燃料，管 20% 复杂多跳。两路同库不同轨，离线编译一次、在线双路并行。**