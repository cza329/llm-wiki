# 企业知识中台架构设计 · 第九章：API服务与Agent集成

---

## 9.1 API设计原则

- RESTful风格，资源化URL设计
- 所有API需要身份认证（Bearer Token）
- 支持流式响应（SSE）用于长时推理
- 统一错误码和响应格式
- 版本化API（/api/v1/）

---

## 9.2 核心API清单

### 9.2.1 知识查询API

```
# 事实型查询
POST /api/v1/knowledge/query
{
  "query": "GEO服务有哪些核心功能？",
  "query_type": "fact",              // fact/reasoning/strategy/provenance
  "context": {                       // 可选的对话上下文
    "session_id": "session-123",
    "previous_queries": []
  },
  "options": {
    "include_source": true,           // 返回来源追溯
    "include_confidence": true,       // 返回置信度
    "max_results": 5,
    "min_confidence": 0.7
  }
}

Response:
{
  "results": [
    {
      "content": "GEO智能优化服务包含三个核心功能：内容结构化引擎、权威信号建设、AI引用追踪...",
      "source": {
        "wiki_id": "wiki-product-geo-001",
        "wiki_title": "GEO智能优化服务",
        "source_document": "GEO产品手册_v3.0.pdf",
        "section": "核心功能"
      },
      "confidence": 0.92,
      "related_links": ["wiki-geo-strategy-002", "wiki-case-study-015"]
    }
  ],
  "meta": {
    "query_type": "fact",
    "engine": "wiki",
    "response_time_ms": 45,
    "total_results": 1
  }
}
```

### 9.2.2 推理查询API

```
# 推理型查询
POST /api/v1/knowledge/reason
{
  "query": "如何为重视成本控制的客户推荐GEO服务？",
  "reasoning_type": "multi_hop",      // single_hop/multi_hop/community/creative
  "max_hops": 3,
  "include_chain": true               // 返回推理链路
}

Response:
{
  "conclusion": "针对重视成本控制的客户，应从ROI角度切入...",
  "reasoning_chain": [
    {
      "step": 1,
      "type": "wiki_lookup",
      "content": "GEO服务定价信息",
      "source": "wiki-product-geo-001"
    },
    {
      "step": 2,
      "type": "graph_reasoning",
      "content": "GEO服务→适用场景→中小企业→成本敏感",
      "source": "neo4j:path-abc123"
    },
    {
      "step": 3,
      "type": "wiki_lookup",
      "content": "成本敏感客户推荐策略",
      "source": "wiki-strategy-cost-008"
    }
  ],
  "confidence": 0.82,
  "sources": ["wiki-product-geo-001", "wiki-strategy-cost-008", "neo4j:community-5"]
}
```

### 9.2.3 溯源查询API

```
GET /api/v1/knowledge/{wiki_id}/provenance

Response:
{
  "wiki_id": "wiki-product-geo-001",
  "current_version": 3,
  "provenance_chain": [
    {
      "type": "source_document",
      "name": "GEO产品手册_v3.0.pdf",
      "hash": "sha256:abc123...",
      "author": "产品团队",
      "created": "2026-05-15"
    },
    {
      "type": "compilation",
      "compiler": "knowledge-compiler-v1.0",
      "llm_model": "deepseek-v3",
      "compiled_at": "2026-06-05T10:30:00Z"
    },
    {
      "type": "review",
      "reviewer": "张三",
      "reviewed_at": "2026-06-05T14:00:00Z",
      "result": "approved"
    }
  ],
  "version_history": [
    {"version": 1, "date": "2026-05-20", "change": "初始编译"},
    {"version": 2, "date": "2026-05-28", "change": "补充竞品对比"},
    {"version": 3, "date": "2026-06-05", "change": "更新价格信息"}
  ]
}
```

### 9.2.4 Agent反馈API

```
POST /api/v1/feedback
{
  "agent_id": "geo-sales-agent-001",
  "query_id": "query-12345",
  "knowledge_ids": ["wiki-product-geo-001"],
  "feedback_type": "partial",
  "details": {
    "missing_info": "缺少中小企业定价方案",
    "suggestion": "补充中小企业专属优惠信息"
  },
  "task_outcome": "completed_with_limitation"
}
```

### 9.2.5 知识管理API

```
# 提交新文档编译
POST /api/v1/knowledge/compile
Content-Type: multipart/form-data
{
  file: <binary>,
  metadata: {
    "source": "产品团队",
    "priority": "high",
    "auto_publish_threshold": 85
  }
}

# 查询编译状态
GET /api/v1/knowledge/compile/{task_id}/status

# 获取知识质量报告
GET /api/v1/knowledge/{wiki_id}/quality

# 获取自检报告
GET /api/v1/check/reports?type=consistency&severity=high

# 获取使用统计
GET /api/v1/analytics/usage?period=7d&agent_id=geo-agent-001
```

---

## 9.3 Agent集成模式

### 9.3.1 集成架构

```
┌──────────────────────────────────────────────────┐
│                   AI Agent层                      │
│                                                    │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐       │
│  │客服Agent  │  │销售Agent  │  │GEO Agent │       │
│  └─────┬────┘  └─────┬────┘  └─────┬────┘       │
│        │             │             │               │
│        └─────────────┼─────────────┘               │
│                      │                              │
│              ┌───────┴───────┐                     │
│              │ Knowledge SDK │ ← 自研SDK           │
│              │  (统一接入层)  │                     │
│              └───────┬───────┘                     │
└──────────────────────┼────────────────────────────┘
                       │
                       ▼
              知识中台 API (HTTP/HTTPS)
```

### 9.3.2 Knowledge SDK设计

```python
# knowledge_sdk.py（Agent端SDK，伪代码）

class KnowledgeClient:
    """知识中台统一SDK"""

    def __init__(self, api_base: str, api_key: str):
        self.api_base = api_base
        self.api_key = api_key
        self.session_id = str(uuid4())

    def query(self, question: str, **kwargs) -> KnowledgeResponse:
        """事实型查询"""
        return self._post("/knowledge/query", {
            "query": question,
            "query_type": "fact",
            "context": {"session_id": self.session_id},
            **kwargs
        })

    def reason(self, question: str, reasoning_type: str = "multi_hop") -> ReasoningResponse:
        """推理型查询"""
        return self._post("/knowledge/reason", {
            "query": question,
            "reasoning_type": reasoning_type,
            "include_chain": True
        })

    def provenance(self, wiki_id: str) -> ProvenanceResponse:
        """溯源查询"""
        return self._get(f"/knowledge/{wiki_id}/provenance")

    def feedback(self, query_id: str, knowledge_ids: list,
                 feedback_type: str, details: dict = None):
        """上报使用反馈"""
        return self._post("/feedback", {
            "agent_id": self.agent_id,
            "query_id": query_id,
            "knowledge_ids": knowledge_ids,
            "feedback_type": feedback_type,
            "details": details
        })
```

### 9.3.3 Agent使用示例

```python
# GEO销售Agent使用示例

client = KnowledgeClient(
    api_base="https://knowledge.company.com",
    api_key="agent-geo-sales-xxx"
)

# 场景1：客户问产品功能
response = client.query("GEO服务的核心功能有哪些？")
for result in response.results:
    print(result.content)
    print(f"来源：{result.source.wiki_title}")
    print(f"置信度：{result.confidence}")

# 场景2：客户需要推荐策略
response = client.reason("如何为重视成本的客户推荐GEO服务？")
print(response.conclusion)
for step in response.reasoning_chain:
    print(f"推理步骤{step.step}: {step.content}")

# 场景3：客户质疑信息来源
prov = client.provenance("wiki-product-geo-001")
for item in prov.provenance_chain:
    print(f"{item.type}: {item.name if hasattr(item, 'name') else item.result}")

# 场景4：Agent反馈知识不完整
client.feedback(
    query_id=response.query_id,
    knowledge_ids=["wiki-product-geo-001"],
    feedback_type="partial",
    details={"missing_info": "缺少中小企业定价方案"}
)
```

---

## 9.4 GEO业务专用集成

### 9.4.1 GEO Agent知识需求

```
GEO Agent需要的知识类型：

1. 产品知识（核心）
   ├─ GEO服务功能详情
   ├─ 定价信息
   ├─ 与竞品对比
   └─ 技术实现原理

2. 策略知识（关键）
   ├─ GEO优化方法论
   ├─ 不同行业的GEO策略
   ├─ 效果评估方法
   └─ 常见问题应对

3. 案例知识（说服力）
   ├─ 成功案例集
   ├─ 效果数据
   ├─ 客户证言
   └─ 行业标杆

4. 行业知识（专业性）
   ├─ AI技术趋势
   ├─ 搜索算法变化
   ├─ 竞品动态
   └─ 政策法规
```

### 9.4.2 知识域隔离

```
知识域权限设计：

每个Agent只能访问其被授权的知识域：

GEO客服Agent：
  ├─ 产品知识（只读）
  ├─ FAQ知识（只读）
  └─ 案例知识（只读）

GEO销售Agent：
  ├─ 产品知识（只读）
  ├─ 策略知识（只读）
  ├─ 案例知识（只读）
  ├─ 竞品知识（只读）
  └─ 定价知识（只读，需额外授权）

GEO优化Agent：
  ├─ 策略知识（只读）
  ├─ 技术知识（只读）
  ├─ 行业知识（只读）
  └─ 优化效果数据（读写）
```

---

**上一章：** [08-数据架构与流水线](./08-数据架构与流水线.md)
**下一章：** [10-质量治理与监控](./10-质量治理与监控.md)
