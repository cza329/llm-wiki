## [2026-06-12] ingest | [[AI Voice Assistant Project]] Documentation

Ingested `[[AI-Voice-assistant_README]].md` to expand the wiki's coverage of voice-enabled agentic systems.

**New Entities Added:**
- **AI Voice Assistant Project**: A comprehensive case study of a local, voice-first personal agent.
- **[[Groq]]**: Documented as a critical low-latency inference engine for real-time voice interaction.
- **[[Deepgram]]**: Added as the primary service for Speech-to-Text and Text-to-Speech processing.
- **[[Tavily]]**: Included as a specialized search API optimized for AI agent tool calling.

**New Concepts Defined:**
- **[[Agentic Workflow]]**: Detailed the pattern of intent recognition leading to autonomous tool execution.
- **[[Voice-First Interaction]]**: Established the design paradigm requiring strict latency management and audio-only state tracking.
- **[[Local Knowledge Base]]**: Defined the architecture for hybrid [[RAG]] systems that combine public web data with private local documents.

**Key Insights:**
- The source highlights a "hybrid agent" architecture capable of managing both public information (via Tavily) and private user context (via local file indexing).
- Significant emphasis was placed on the modular dependency stack, noting the trade-off between high functionality (Google Workspace, multiple LLMs) and setup complexity (six distinct API keys).
- The integration of Groq specifically addresses the latency bottleneck inherent in multi-step voice pipelines (STT → LLM → TTS).

**Updated Pages:**
- `wiki/index.md`: Updated with new entity and concept links.
- `wiki/overview.md`: Expanded to reflect the new focus on voice-first productivity agents and hybrid RAG implementations.

## [2026-06-12] ingest | Fabric 框架与模块化提示词工程

本次更新引入了 **[[Fabric Framework]]** 及其相关概念，重点解决了 AI 的“整合问题”。主要新增内容包括：
- **实体页面**：[[Fabric Framework]]（开源 AI 增强框架）、[[Daniel Miessler]]（项目创始人）。
- **概念页面**：[[Patterns Library]]（模块化 Prompt 库）、[[AI Augmentation]]（AI 增强哲学）。
- **来源文档**：[[fabric_README.zh]]（Fabric 项目官方中文文档）。

Fabric 展示了如何通过将 Prompt 模块化为单一职责的 `Patterns`，并利用 Go 语言重构提供高性能 CLI 和 REST API，从而将 AI 能力无缝嵌入现有工作流。其核心特性包括支持多后端路由、Ollama 兼容模式以及混合管理模式（内置库 + 自定义库）。此次更新扩展了 Wiki 对 [[Agentic Workflow]] 的理解，从动态工具调用延伸至基于预定义模式的标准化工作流。

## [2026-06-12] ingest | [[常子安毕业实习报告]]：双模式搜索与多 Agent 协同架构

## [2026-06-12] ingest | Ανάλυση Υβριδικού Μοντέλου LSTM-Attention για Χρηματοοικονομικές Προβλέψεις

Προστέθηκε η πηγή [[Ashy_LSTM-ATTENTION]], μια ερευνητική μελέτη που αξιολογεί την απόδοση υβριδικών μοντέλων βαθιάς μάθησης (LSTM με μηχανισμό προσοχής) στην πρόβλεψη των ινδικών χρηματιστηριακών δεικτών [[NIFTY 50]] και [[BSE SENSEX]]. Η ανάλυση κάλυψε τρία τμήματα του εγγράφου, επιβεβαιώνοντας τη στατιστική υπεροχή του προτεινόμενου μοντέλου έναντι των baseline αρχιτεκτονικών (Vanilla LSTM, GRU, Transformer) σε δεδομένα 13 ετών, συμπεριλαμβανομένης της περιόδου της πανδημίας COVID.

Εισήχθησαν νέες οντότητες όπως οι συγγραφείς [[Ashy Sebastian]] και [[Dr. Veerta Tantia]], καθώς και οι δείκτες [[NIFTY 50]] και [[BSE SENSEX]]. Εμπλουτίστηκε το λεξιλόγιο εννοιών με κρίσιμες μεθοδολογίες όπως η [[Rolling Window Analysis]], η [[COVID Regime Analysis]] και η [[Exogenous Data Integration]]. Ιδιαίτερη έμφαση δόθηκε στη μετάβαση από καθαρά στατιστικά μετρικά σφάλματος σε οικονομικά μετρικά κερδοφορίας ([[Profitability Metrics in Forecasting]], [[Sharpe Ratio]]), θέτοντας νέα κριτήρια για την αξιολόγηση πρακτικών Agentic Systems στον χρηματοοικονομικό τομέα. Οι περιορισμοί της μελέτης σχετικά με την έλλειψη εξωγενών δεδομένων συνδέθηκαν άμεσα με τις δυνατότητες του [[Tavily]] και του [[Agentic Workflow]] για μελλοντικές επεκτάσεις του wiki.

## [2026-06-12] ingest | 基于深度学习的股价预测：[[多频异构数据融合]]研究

## [2026-06-12] ingest | 成都鹰至科技数字营销与预测模型案例

## [2026-06-15] ingest | [[AAO]] Framework Integration
Added documentation for the [[Adaptive Asset Optimization]] (AAO) framework, bridging deep learning prediction models with executable trading logic. Introduced new concept page [[Adaptive Asset Optimization]] and updated index/overview to reflect the transition from forecasting to portfolio management strategies in the A-share and emerging market contexts.

## [2026-06-15] ingest | [[Anti-Ranking Philosophy]] and Do Not Rank Source
Added new source [[不要排名]] ("Do Not Rank"), which critiques the use of ordinal ranking systems in quantitative finance and digital marketing. Derived the concept [[Anti-Ranking Philosophy]], emphasizing absolute metrics over relative leaderboards to prevent metric gaming and overfitting. Updated index and overview to reflect this methodological shift in evaluating model performance.

## [2026-06-15] ingest | Unifying Voice-Enabled Agentic Workflows
Added comprehensive synthesis of voice interfaces, standardized prompt frameworks (Fabric), and multi-agent systems ([[FinRobot]], [[R&D-Agent-Quant]]) for quantitative finance and digital marketing. Created new concept pages for **[[Unified Agentic Workflows]]** and **[[Deep Search Agents]]**, distinguishing them from traditional RAG. Added entity pages for **FinRobot** and **R&D-Agent-Quant** as key open-source frameworks. Updated index and overview to reflect the convergence of these technologies into a three-layer architecture (Voice-Orchestration-Execution). Emphasized the cross-domain applicability of financial prediction methodologies to marketing analytics and the role of the Anti-Ranking Philosophy in evaluating these complex systems.

## [2026-06-15] ingest | Deep Research: Synthesizing multi-agent collaborative search and hybrid deep learning architectures for A-share market quantitative prediction

## [2026-06-15] ingest | Deep Research: Elucidating the Do Not Rank protocol as the critic
Added comprehensive analysis of the "Do Not Rank" protocol, shifting focus from static ranking to dynamic retrieval. Created new concept pages for [[不排名协议 (Do Not Rank Protocol)]], [[生成引擎优化 (GEO)]], [[代理搜索循环 (Agentic Search Loops)]], and [[Rank4AI]]. Added entity pages for [[火山引擎 (Volcengine)]], [[Funasr]], and [[Baidu DuerOS]]. Updated index and overview to reflect the integration of these search architecture concepts with existing financial and marketing workflows.

## [2026-06-15] ingest | 代理型工作流架构与编排生态深度研究

本次摄入深入探讨了**代理型工作流架构 (Agentic Workflow Architectures)** 作为现代 AI 系统核心编排层的演进。内容涵盖了从静态提示工程到动态多智能体协作的四个发展阶段，并详细记录了关键通信协议（**MCP**, **A2A**）的标准化进程。

新增条目包括：
- **概念层**：定义了 21 种**[[代理设计模式]]**（如反思、辩论、层级委托），引入了**[[意图工程]]**以对齐业务价值观，并阐述了**[[治理与安全]]**在生产环境中的关键作用。
- **框架层**：对比分析了主流编排工具（**[[LangChain]]/LangGraph**, **[[AutoGen]]**, **[[CrewAI]]**, **[[Dify]]**）及企业级解决方案（**Copilot Studio**），明确了它们在统一代理工作流中的定位。
- **实体层**：补充了上述框架的具体技术细节与应用场景。

此次更新将现有的 [[Unified Agentic Workflows]] 概念具体化，解释了语音接口如何触发后端复杂的智能体协作，并为 [[FinRobot]] 和 [[AAO]] 等金融应用提供了更宏大的架构背景。同时，通过引入**意图工程**，强化了与 [[Anti-Ranking Philosophy]] 的理论联系，构建了超越单纯性能指标的综合评估体系。

## [2026-06-15] ingest | Integrating Profitability Metrics into AI Agent Workflows

Added deep research synthesis on the convergence of quantitative finance and digital marketing analytics through AI agent-driven forecasting. This update introduces a paradigm shift from reactive accuracy metrics (e.g., ROAS, directional prediction) to proactive **Profitability Analysis** and **Adaptive Optimization**.

**New Concepts:**
- [[Predictive ROI]]: A proactive metric forecasting profitability before campaign launch, replacing reactive ROAS.
- [[Profitability Decomposition Frameworks]]: Nonlinear ML methods for isolating specific profit drivers in complex datasets.

**Updated Concepts:**
- [[Adaptive Asset Optimization]]: Expanded to include marketing budget allocation as an asset class.
- [[Anti-Ranking Philosophy]]: Strengthened with concrete examples of "Profitability over Accuracy" in finance and marketing.
- [[Unified Agentic Workflows]]: Now explicitly bridges FinRobot/[[QuantFlow]] (finance) with Chengdu Yingzhi strategies (marketing) under a shared economic objective.

**Key Insights:**
- Specialized agents (Market Forecasting, Document Analysis) utilize Chain of Thought reasoning to optimize for economic impact (Alpha) rather than statistical loss.
- Hybrid architectures ([[LSTM-TabNet-Transformer 架构|LSTM-TabNet-Transformer]], [[MMF-Trans]]) are critical for **Multi-Frequency Heterogeneous Data Fusion**, integrating high-frequency market data with low-frequency marketing attribution.
- **Explainable AI (XAI)** is essential for regulatory compliance and decomposing profitability drivers in black-box models.
- Voice-first interfaces now enable natural language querying of complex profitability forecasts ("What is the projected ROI?").

**Source:** [[research-Integrating-profitability-metrics-into-AI-agent-dr-20260615-195842]]