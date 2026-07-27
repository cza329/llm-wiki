# 企业知识中台架构设计 · 第五章：GraphRAG知识图谱增强模块

---

## 5.1 模块定位

GraphRAG是本架构的**辅引擎**，在LLM Wiki编译产物的上层构建知识图谱，提供LLM Wiki无法单独实现的能力：

- 多跳推理（跨越多个知识点的推理链路）
- 隐含关系发现（图算法挖掘非显式关联）
- 一致性检测（社区检测发现矛盾知识）
- 全局理解（社区摘要提供宏观视角）

**技术选型**：Microsoft GraphRAG + Neo4j

---

## 5.2 GraphRAG核心流程

### 5.2.1 从Wiki到图谱的构建流程

```
Wiki层内容（已编译的Markdown文件）
  │
  ▼
[文本分块] 按段落/章节切分（保留Wiki链接结构）
  │
  ▼
[实体抽取] LLM识别每个块中的实体
  ├─ 实体类型：产品、概念、流程、角色、组织、事件...
  ├─ 实体属性：名称、描述、类型、来源Wiki页面
  └─ 利用Wiki已有的元数据辅助识别
  │
  ▼
[关系抽取] LLM识别实体间的关系
  ├─ 关系类型：属于、依赖、影响、引用、替代、竞争...
  ├─ 关系属性：强度、方向、描述、来源
  └─ 利用Wiki的backlink辅助发现关系
  │
  ▼
[图谱构建] 写入Neo4j图数据库
  ├─ 节点 = 实体（带属性）
  ├─ 边 = 关系（带属性）
  └─ 与Wiki页面建立双向引用
  │
  ▼
[社区检测] 层次化Leiden算法
  ├─ 发现知识社区（紧密相关的实体群）
  ├─ 多层次社区结构（L0→L1→L2...）
  └─ 每个社区生成摘要
  │
  ▼
[索引构建]
  ├─ 实体索引（局部检索用）
  ├─ 社区索引（全局检索用）
  └─ 关系索引（推理用）
```

### 5.2.2 图谱Schema设计

```cypher
// 实体节点类型
(:Product {
  id, name, description,
  wiki_page_id,          // 关联的Wiki页面
  confidence,            // 置信度
  created_at, updated_at
})

(:Concept {
  id, name, description,
  wiki_page_id,
  category
})

(:Process {
  id, name, description,
  wiki_page_id,
  steps                  // 流程步骤摘要
})

(:Person {
  id, name, role,
  department
})

(:Organization {
  id, name, type,
  department
})

(:Event {
  id, name, description,
  timestamp, type
})

// 关系类型
(:Product)-[:HAS_FEATURE {strength, source}]->(:Concept)
(:Product)-[:COMPETES_WITH {dimension, source}]->(:Product)
(:Process)-[:REQUIRES {source}]->(:Concept)
(:Process)-[:PRODUCES {source}]->(:Product)
(:Concept)-[:DEPENDS_ON {source}]->(:Concept)
(:Concept)-[:RELATES_TO {strength, source}]->(:Concept)
(:Person)-[:RESPONSIBLE_FOR {source}]->(:Process)
(:Organization)-[:OWNS {source}]->(:Product)
(:Event)-[:AFFECTS {source}]->(:Product)
(:Event)-[:TRIGGERS {source}]->(:Process)

// Wiki引用关系（双向绑定）
(:Product)-[:DOCUMENTED_IN {section}]->(:WikiPage)
(:Concept)-[:DOCUMENTED_IN {section}]->(:WikiPage)
(:Process)-[:DOCUMENTED_IN {section}]->(:WikiPage)
```

---

## 5.3 图推理能力

### 5.3.1 推理类型

```
1. 单跳推理（直接关系查询）
   Cypher: MATCH (p:Product)-[:HAS_FEATURE]->(c:Concept) WHERE p.name = 'GEO服务' RETURN c
   场景："GEO服务有哪些功能？"

2. 多跳推理（链路遍历）
   Cypher: MATCH path = (p:Product)-[:HAS_FEATURE*1..3]->(c:Concept)
           WHERE p.name = 'GEO服务' RETURN path
   场景："GEO服务的功能依赖哪些底层概念？"

3. 社区推理（社区内聚合）
   Cypher: MATCH (n)-[:BELONGS_TO_COMMUNITY]->(c:Community {level: 0})
           WHERE c.id = $community_id RETURN n
   场景："与GEO优化相关的所有知识领域是什么？"

4. 相似推理（结构相似性）
   Cypher: MATCH (p1:Product)-[r1]->(c1:Concept),
                 (p2:Product)-[r2]->(c2:Concept)
           WHERE p1.name = 'GEO服务' AND p2 <> p1
           RETURN p2, count(*) AS similarity ORDER BY similarity DESC LIMIT 5
   场景："与GEO服务结构类似的产品有哪些？"

5. 路径推理（因果/影响链）
   Cypher: MATCH path = shortestPath((e1:Event)-[:AFFECTS*..5]->(p:Product))
           WHERE e1.type = '算法更新' RETURN path
   场景："算法更新事件会影响哪些产品？影响路径是什么？"
```

### 5.3.2 推理结果验证

```
每次图推理的结果需要验证：

1. 路径有效性：推理链路中的每条边是否都有来源
2. 时效性检查：推理链路上的节点是否过时
3. 置信度传播：沿推理链路传播置信度
   最终置信度 = Π(每跳的置信度)
4. 冲突检测：推理结论是否与其他知识矛盾
```

---

## 5.4 与Wiki层的双向增强

### 5.4.1 正向流：Wiki → 图谱

```
触发时机：
  ├─ 新Wiki页面发布
  ├─ 已有Wiki页面更新
  └─ 定时全量重建（每周）

处理流程：
  1. 读取Wiki内容（Markdown + 元数据）
  2. 按段落分块（保留链接结构）
  3. LLM抽取实体和关系
  4. 与已有图谱合并（去重、更新）
  5. 重新运行社区检测
  6. 更新索引
```

### 5.4.2 反向流：图谱 → Wiki

```
图谱发现反馈给Wiki层的机制：

1. 新链接建议
   └─ 图谱发现A→B关系，但Wiki中A和B没有链接
      → 生成链接建议，进入审核队列

2. 冲突标记
   └─ 社区检测发现同一社区内存在矛盾属性
      → 标记冲突，通知自检引擎

3. 缺口发现
   └─ 图谱中某节点有大量入边但无对应Wiki页面
      → 生成知识缺口报告，通知演进引擎

4. 推理链文档化
   └─ 高频推理链路自动生成说明层文档
      → 保存到Wiki说明层
```

---

## 5.5 增量更新策略

GraphRAG全量重建成本高（需要LLM调用），需要增量更新策略：

```
更新触发策略：

1. 实时增量（新Wiki页面发布时）
   ├─ 仅处理新增/修改的Wiki页面
   ├─ 抽取新实体和关系
   ├─ 与已有图谱合并
   └─ 局部社区重检测

2. 批量增量（每日定时）
   ├─ 收集当天所有变更
   ├─ 分析影响范围
   ├─ 批量更新图谱
   └─ 重新生成受影响社区的摘要

3. 全量重建（每周定时）
   ├─ 重新处理所有Wiki内容
   ├─ 重建完整图谱
   ├─ 重新运行全局社区检测
   └─ 确保图谱与Wiki完全一致
```

---

## 5.6 GraphRAG配置

```yaml
# GraphRAG配置
graphrag:
  # LLM配置
  llm:
    model: "deepseek-v3"
    api_base: "https://api.deepseek.com"
    max_tokens: 4000
    temperature: 0.0

  # 实体抽取配置
  entity_extraction:
    max_entities_per_chunk: 50
    entity_types:
      - "产品"
      - "概念"
      - "流程"
      - "角色"
      - "组织"
      - "事件"
    overlap_tokens: 100

  # 关系抽取配置
  relation_extraction:
    max_relations_per_chunk: 30
    relation_types:
      - "属于"
      - "依赖"
      - "影响"
      - "引用"
      - "替代"
      - "竞争"
      - "包含"

  # 社区检测配置
  community_detection:
    algorithm: "leiden"
    max_levels: 3
    min_community_size: 5

  # Neo4j配置
  neo4j:
    uri: "bolt://localhost:7687"
    user: "neo4j"
    password: "${NEO4J_PASSWORD}"
    database: "knowledge_graph"

  # 增量更新配置
  incremental:
    daily_cron: "0 2 * * *"     # 每天凌晨2点
    weekly_full_rebuild: true    # 每周全量重建
```

---

## 5.7 图谱查询API

```
POST /api/v1/graph/query
{
  "query_type": "multi_hop",     // single_hop / multi_hop / community / path
  "start_entity": "GEO服务",
  "relation_types": ["HAS_FEATURE", "DEPENDS_ON"],
  "max_hops": 3,
  "filters": {
    "min_confidence": 0.8,
    "exclude_expired": true
  },
  "include_reasoning_chain": true,
  "include_source": true
}

Response:
{
  "results": [
    {
      "path": ["GEO服务", "HAS_FEATURE", "内容优化", "DEPENDS_ON", "NLP技术"],
      "confidence": 0.85,
      "sources": [
        {"wiki_id": "wiki-product-geo-001", "section": "核心功能"},
        {"wiki_id": "wiki-concept-nlp-005", "section": "技术依赖"}
      ]
    }
  ],
  "community_context": "...",
  "reasoning_chain": "GEO服务→内容优化功能→依赖NLP技术..."
}
```

---

**上一章：** [04-知识编译引擎](./04-知识编译引擎.md)
**下一章：** [06-四大核心能力实现](./06-四大核心能力实现.md)
