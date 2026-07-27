# LLM Wiki 多模态个人知识库 MVP 设计文档

**版本：** v2.1
**日期：** 2026-06-08
**性质：** 最小可行产品设计文档
**变更：** v2.1 预处理+编译合并为一步自动化，利用llm_wiki的Source Folder Auto-Watch

---

## 1. 产品定位

一个面向个人的多模态知识库，核心验证两点：

1. **LLM Wiki知识编译范式** — 原始文档经LLM编译为结构化Wiki，验证"编译器模式"优于"解释器模式"
2. **多模态转文本** — 图片(VLM描述)和音频(FunASR转录)转为文本后进入编译流程

**不做的事：** 多用户、权限、GraphRAG、自检引擎、演进引擎 — 这些属于企业级知识中台范畴。

---

## 2. 技术选型依据

### 2.1 三个零件的选型过程

| 能力 | 候选方案 | 最终选择 | 选择理由 |
|------|---------|---------|---------|
| **知识编译** | nashsu/llm_wiki | nashsu/llm_wiki | 唯一成熟的LLM Wiki实现，10k+ stars |
| **图片→文本** | 自研 / Docling / MarkItDown | **MarkItDown** | 见下方详细对比 |
| **音频→文本** | Whisper / FunASR | **FunASR** | 已安装、中文效果好、团队已有代码 |

### 2.2 图片描述：为什么选 MarkItDown 而非 Docling

| 评判标准 | Docling (IBM) | MarkItDown (Microsoft) | 结论 |
|---------|--------------|----------------------|------|
| VLM图片描述 | 完善 | 完善（核心仅35行，简洁直接） | 平手 |
| OpenAI兼容端点 | `ApiVlmOptions` | `llm_client`参数 | 平手 |
| 安装体积 | 重（需下载ML模型） | 轻（纯Python，无ML依赖） | MarkItDown胜 |
| PDF解析质量 | ⭐⭐⭐⭐⭐ | ⭐⭐⭐ | Docling胜 |
| 与llm_wiki功能重叠 | 严重（PDF解析重复） | 轻微（只补图片+音频） | MarkItDown胜 |
| 音频转录 | Whisper（本地） | Google Speech API（云端） | 都不用→FunASR |

**核心判断：** PDF/PPTX/DOCX已由llm_wiki处理，Docling的PDF深度解析能力完全浪费。MarkItDown极轻量，图片描述能力相同，不与llm_wiki功能重叠。

### 2.3 音频转录：为什么选 FunASR 而非 Whisper/Google

- Docling用Whisper：本地运行，但中文效果不如Paraformer
- MarkItDown用Google Speech API：需联网，有调用频率限制，中文效果一般
- FunASR Paraformer：已安装、中文效果最佳、团队有成熟代码（autoVideo_trae）

---

## 3. 架构设计

### 3.1 整体架构

```
┌─────────────────────────────────────────────────────────┐
│                     用户界面层                           │
│  nashsu/llm_wiki 桌面应用 (Tauri+React)  —  现成，零改动 │
│  Obsidian 本地打开 Wiki 目录            —  现成，零改动  │
└───────────────────────────┬─────────────────────────────┘
                            │ 用户拖入文件
                            ▼
┌─────────────────────────────────────────────────────────┐
│              多模态预处理层（最小自研）                    │
│                                                          │
│  ┌─────────────┐ ┌──────────────┐ ┌──────────────────┐  │
│  │ 文档预处理器 │ │ 图片预处理器  │ │ 音频预处理器      │  │
│  │ PDF/PPTX/   │ │ .png/.jpg →  │ │ .mp3/.wav →     │  │
│  │ DOCX        │ │ VLM caption  │ │ FunASR transcript │  │
│  │             │ │              │ │                  │  │
│  │ 来源:       │ │ 来源:        │ │ 来源:            │  │
│  │ llm_wiki    │ │ MarkItDown   │ │ autoVideo_trae   │  │
│  │ 内置提取    │ │ (pip install)│ │ 复用+精简        │  │
│  └──────┬──────┘ └──────┬───────┘ └───────┬──────────┘  │
│         │               │                 │              │
│         └───────────────┴─────────────────┘              │
│                         │ 纯文本 / Markdown              │
│              调度胶水：~130行自研Python                    │
└─────────────────────────┼───────────────────────────────┘
                          ▼
┌─────────────────────────────────────────────────────────┐
│              知识编译引擎（llm_wiki 内置）                 │
│                                                          │
│  Step 1: LLM理解文档核心内容          (glm-4.7)         │
│  Step 2: LLM决策分类/链接/组织策略     (glm-4.7)         │
│                                                          │
│  输出: 结构化Markdown Wiki + 双向链接 + 元数据           │
└───────────────────────────┬─────────────────────────────┘
                            │ 编译后的Wiki文件
                            ▼
┌─────────────────────────────────────────────────────────┐
│                  存储与消费层                             │
│                                                          │
│  本地文件系统  ──→  Obsidian打开/编辑/图谱视图           │
│  llm_wiki内置搜索 ──→  关键词/概念/链接检索              │
│  llm_wiki内置AI聊天 ──→  基于编译后知识回答问题          │
└─────────────────────────────────────────────────────────┘
```

### 3.2 数据流

```
输入文件（放入 raw_sources/ 目录）
  │
  ├── .pdf / .pptx / .docx / .xlsx / .md / .txt
  │     → 直接复制到项目 raw/sources/ 目录
  │     → llm_wiki Source Folder Auto-Watch 自动检测并编译
  │
  ├── .png / .jpg / .jpeg / .gif / .bmp
  │     → MarkItDown ImageConverter (llm_client=OpenAI, llm_model=glm-5v-turbo)
  │     → 生成 .caption.md → 输出到项目 raw/sources/ 目录
  │     → llm_wiki 自动编译
  │
  ├── .mp3 / .wav / .flac / .m4a / .ogg / .aac
  │     → FunASR转录 (paraformer-large-vad-punc)
  │     → 生成 .transcript.md → 输出到项目 raw/sources/ 目录
  │     → llm_wiki 自动编译
  │
  └── 其他格式
        → MarkItDown兜底尝试 → 输出到项目 raw/sources/ 目录
        → 失败则跳过，记录警告日志

一条命令完成：预处理 → 输出到source目录 → API触发rescan → llm_wiki自动编译 → Obsidian查看
```

---

## 4. 模块详细设计

### 4.1 图片预处理器（复用 MarkItDown）

**来源：** `pip install markitdown`，直接使用其 `ImageConverter` + `_llm_caption.py`

**MarkItDown 图片描述核心机制（源码分析）：**

```python
# MarkItDown 内部实现（packages/markitdown/src/markitdown/converters/_llm_caption.py）
# 核心仅35行，直接调用OpenAI兼容API

def llm_caption(file_stream, stream_info, *, client, model, prompt=None):
    if prompt is None:
        prompt = "Write a detailed caption for this image."
    base64_image = base64.b64encode(file_stream.read()).decode("utf-8")
    data_uri = f"data:{content_type};base64,{base64_image}"
    messages = [{"role": "user", "content": [
        {"type": "text", "text": prompt},
        {"type": "image_url", "image_url": {"url": data_uri}},
    ]}]
    response = client.chat.completions.create(model=model, messages=messages)
    return response.choices[0].message.content
```

**我们的调用方式：**

```python
# wiki_preprocessor/image_handler.py

from markitdown import MarkItDown
from openai import OpenAI

def create_md_client(config: dict) -> MarkItDown:
    """创建配置好VLM的MarkItDown实例"""
    client = OpenAI(
        api_key=config["vlm"]["api_key"],
        base_url=config["vlm"]["api_base"],
    )
    return MarkItDown(
        llm_client=client,
        llm_model=config["vlm"]["model"],        # glm-5v-turbo
        llm_prompt=config["vlm"]["prompt"],        # 自定义知识库描述prompt
    )

def process_image(image_path: str, md: MarkItDown) -> str:
    """处理单张图片，返回Markdown内容"""
    result = md.convert(image_path)
    return result.text_content
```

**自定义VLM Prompt（覆盖MarkItDown默认的"Write a detailed caption"）：**

> 请客观描述这张图片的内容，用于知识库索引。要求：
> 1. 包含图中所有可见文字（原文引用）
> 2. 如有图表，描述坐标轴、数值、趋势
> 3. 如有流程图/架构图，描述节点和箭头关系
> 4. 不要推测或主观评论
> 5. 2-4句话，纯文本输出

**输出格式（MarkItDown自动生成）：**

```markdown
ImageSize: 1920x1080
DateTimeOriginal: 2026-06-08T10:30:00

# Description:

{VLM生成的caption文本}
```

**去重缓存：** 以图片文件SHA-256为key，缓存caption结果到 `.wiki-cache/captions.json`，避免重复调用API。这是MarkItDown没有的，需自研~30行。

### 4.2 音频预处理器（复用 FunASR）

**复用来源：** `autoVideo_trae/src/asr/paraformer.py`，精简后约80行。

**精简策略：**
- 保留：模型加载、`transcribe()`、纯文本输出
- 删除：字级别时间戳解析（`_parse_char_level`、`_split_to_single_chars`等）— 知识库不需要
- 删除：重试机制中的模型卸载重载逻辑 — 简化为直接raise
- 保留：fallback到SenseVoiceSmall的逻辑

**设计：**

```python
# wiki_preprocessor/asr_transcribe.py

_model = None

def transcribe(audio_path: str, use_gpu: bool = True) -> str:
    """转录音频，返回纯文本"""
    global _model
    if _model is None:
        from funasr import AutoModel
        _model = AutoModel(
            model="iic/speech_paraformer-large-vad-punc_asr_nat-zh-cn-16k-common-vocab8404-pytorch",
            vad_model="fsmn-vad",
            punc_model="ct-punc",
            disable_update=True,
            device="cuda" if use_gpu else "cpu",
        )
    result = _model.generate(input=str(Path(audio_path).resolve()))
    return _extract_text(result)

def _extract_text(result) -> str:
    """从FunASR结果中提取纯文本，拼接所有段"""
    texts = []
    for item in result:
        if isinstance(item, dict) and item.get("text"):
            texts.append(item["text"])
    return "\n\n".join(texts)
```

**输出格式：**

```markdown
---
source: "meeting_20260608.mp3"
type: audio-transcript
generated_by: funasr-paraformer-large
created: 2026-06-08T10:30:00
---

## 音频转录

{FunASR转录的文本，段落间空行分隔}
```

### 4.3 预处理调度器（自研胶水）

**职责：** 根据文件类型路由到对应的预处理器，生成中间Markdown文件供llm_wiki编译。

```python
# wiki_preprocessor/dispatcher.py

from pathlib import Path
from markitdown import MarkItDown

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".tiff"}
AUDIO_EXTS = {".mp3", ".wav", ".flac", ".m4a", ".ogg", ".aac"}
# PDF/PPTX/DOCX等由llm_wiki内置处理

def preprocess(file_path: str, md: MarkItDown, config: dict) -> str | None:
    """
    预处理文件，返回生成的中间Markdown文件路径。
    如果文件类型由llm_wiki内置处理，返回None。
    """
    ext = Path(file_path).suffix.lower()

    if ext in IMAGE_EXTS:
        return _preprocess_image(file_path, md, config)
    elif ext in AUDIO_EXTS:
        return _preprocess_audio(file_path, config)
    else:
        return None  # 交给llm_wiki内置处理

def _preprocess_image(file_path: str, md: MarkItDown, config: dict) -> str:
    """图片 → MarkItDown VLM描述 → 保存.md"""
    # 1. 检查SHA-256缓存
    # 2. 调用 md.convert(file_path)
    # 3. 保存为 {filename}.caption.md
    # 4. 更新缓存
    pass

def _preprocess_audio(file_path: str, config: dict) -> str:
    """音频 → FunASR转录 → 保存.md"""
    # 1. 调用 asr_transcribe.transcribe(file_path)
    # 2. 包装为Markdown格式
    # 3. 保存为 {filename}.transcript.md
    pass
```

### 4.4 CLI入口

```bash
# 一键命令：预处理 + 自动触发llm_wiki编译
python -m wiki_preprocessor ./raw_sources/ --project ./my_wiki

# 内部流程：
# 1. 扫描 raw_sources/ 中的文件
# 2. 图片/音频 → 预处理 → 输出到项目 raw/sources/ 目录
# 3. 文档类文件 → 直接复制到项目 raw/sources/ 目录
# 4. 调用 llm_wiki API (POST /api/v1/projects/{id}/sources/rescan) 触发编译
# 5. llm_wiki 自动编译所有文件 → 生成 Wiki
#
# 前提：llm_wiki 桌面应用需在运行中（API Server :19828 和 Source Folder Auto-Watch 才生效）
```

---

## 5. 项目结构

```
企业知识库/
├── doc/                           # 已有文档（架构设计等）
├── wiki_preprocessor/             # 新增：MVP代码
│   ├── __init__.py
│   ├── __main__.py                # CLI入口（~50行）
│   ├── config.py                  # 配置管理（~30行）
│   ├── dispatcher.py              # 文件类型路由调度（~50行）
│   ├── image_handler.py           # MarkItDown封装+缓存（~50行）
│   ├── asr_transcribe.py          # FunASR音频转录（~80行，精简自autoVideo）
│   └── cache.py                   # SHA-256去重缓存（~30行）
├── tests/                         # 测试
│   ├── test_image_handler.py
│   ├── test_asr_transcribe.py
│   └── test_dispatcher.py
├── requirements.txt               # 依赖
└── README.md                      # 使用说明
```

---

## 6. 配置设计

```yaml
# config.yaml
llm:
  # 知识编译（llm_wiki内部配置，此处仅记录）
  compile_model: "glm-4.7"
  api_base: "https://open.bigmodel.cn/api/paas/v4"

vlm:
  # 图片描述（传给MarkItDown的llm_client/llm_model参数）
  model: "glm-5v-turbo"
  api_base: "https://open.bigmodel.cn/api/paas/v4"
  api_key: "${ZHIPU_API_KEY}"      # 从环境变量读取
  prompt: "请客观描述这张图片的内容，用于知识库索引。要求：1.包含图中所有可见文字（原文引用）2.如有图表，描述坐标轴、数值、趋势 3.如有流程图/架构图，描述节点和箭头关系 4.不要推测或主观评论 5.2-4句话，纯文本输出"
  max_image_size: 2048
  caption_cache: ".wiki-cache/captions.json"

asr:
  # 音频转录
  model: "iic/speech_paraformer-large-vad-punc_asr_nat-zh-cn-16k-common-vocab8404-pytorch"
  vad_model: "fsmn-vad"
  punc_model: "ct-punc"
  use_gpu: true
  fallback_model: "iic/SenseVoiceSmall"

preprocessing:
  output_dir: "./preprocessed"
  image_exts: [".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".tiff"]
  audio_exts: [".mp3", ".wav", ".flac", ".m4a", ".ogg", ".aac"]
```

---

## 7. 与 nashsu/llm_wiki 的集成方式

### 7.1 集成策略：一步自动化（利用 Source Folder Auto-Watch）

llm_wiki 内置 **Source Folder Auto-Watch** 机制：当文件放入项目的 `raw/sources/` 目录时，llm_wiki自动检测变更并触发编译（`autoIngest: true` 默认开启）。

**一键流程：**

```
1. 用户将任意文件放入 raw_sources/ 目录
2. 运行 python -m wiki_preprocessor ./raw_sources/ --project ./my_wiki
3. wiki_preprocessor 自动执行：
   a. 扫描 raw_sources/ 中的文件
   b. 图片 → MarkItDown VLM描述 → 输出到项目 raw/sources/ 目录
   c. 音频 → FunASR转录 → 输出到项目 raw/sources/ 目录
   d. 文档类文件（PDF/PPTX/DOCX等）→ 直接复制到项目 raw/sources/ 目录
   e. 通过 API 调用 POST /api/v1/projects/{id}/sources/rescan 触发编译
4. llm_wiki 自动编译所有文件 → 生成结构化 Wiki
5. 用 Obsidian 打开即可查看

用户只需执行一条命令，预处理和编译全自动完成。
```

**关键机制：**

- llm_wiki 的 Source Folder Auto-Watch 会监控 `raw/sources/` 目录
- 预处理后的文件直接放入该目录，llm_wiki 自动检测并编译
- 同时调用 rescan API 确保不遗漏
- 无需手动在llm_wiki中拖入文件

### 7.2 为什么不直接修改llm_wiki源码

| 方案 | 优点 | 缺点 |
|------|------|------|
| **A: Source Folder Auto-Watch（选）** | 一条命令全自动；零侵入llm_wiki；利用内置机制 | 需llm_wiki桌面应用运行中 |
| B: Fork llm_wiki改源码 | 一体化体验 | Rust+React技术栈门槛高；维护成本大；升级困难 |
| C: 等llm_wiki官方实现 | 官方支持 | 不可控时间线；官方方案未必用FunASR |

MVP阶段选A。前提是llm_wiki桌面应用在运行中（Source Folder Auto-Watch和API Server需要运行时）。

---

## 8. 依赖清单

```
# requirements.txt
markitdown[all]>=0.1.0   # 图片→Markdown（含VLM描述）
funasr>=1.0.0            # 音频转录
torch>=2.0.0             # FunASR依赖
torchaudio>=2.0.0        # FunASR依赖
openai>=1.0.0            # MarkItDown VLM调用所需
Pillow>=10.0.0           # 图片处理
pyyaml>=6.0              # 配置文件解析
```

**注意：** llm_wiki本身是Tauri桌面应用，不在这里的Python依赖中。用户需单独安装llm_wiki。

---

## 9. 验证计划

### 9.1 图片描述验证

| 输入 | 预期 |
|------|------|
| 包含文字的截图 | caption中包含图中文字 |
| 柱状图 | caption描述轴标签和数值趋势 |
| 架构图 | caption描述节点和连接关系 |
| 纯风景照 | caption客观描述场景 |

### 9.2 音频转录验证

| 输入 | 预期 |
|------|------|
| 中文会议录音 | 正确转录，带标点 |
| 中英混合录音 | 两种语言均识别 |
| 长音频(>30min) | 不崩溃，合理分段 |

### 9.3 端到端验证

1. 将一份PDF + 一张截图 + 一段录音放入 raw_sources/
2. 确保 llm_wiki 桌面应用正在运行
3. 运行 `python -m wiki_preprocessor ./raw_sources/ --project ./my_wiki`
4. 等待llm_wiki自动编译完成（可在llm_wiki界面中查看进度）
5. 用Obsidian打开，确认双向链接和图谱视图正常
6. 用llm_wiki内置搜索，确认图片内容和音频内容可被检索

---

## 10. 工作量估算

| 任务 | 预计时间 | 说明 |
|------|---------|------|
| 项目骨架搭建 | 1.5h | 目录结构、配置、CLI框架 |
| MarkItDown图片封装 | 2h | 集成调用、自定义prompt、缓存 |
| FunASR转录模块 | 2h | 复制精简paraformer.py、输出格式化 |
| 预处理调度器 | 1.5h | 文件类型路由、批量处理 |
| 端到端测试 | 2h | PDF+图片+音频全流程验证 |
| **合计** | **~9h (1.5天)** | 比v1.0减少5h，因图片描述不再自研 |

---

## 11. 风险与缓解

| 风险 | 概率 | 影响 | 缓解 |
|------|------|------|------|
| glm-5v-turbo图片描述质量不够 | 中 | 图片内容不可搜索 | 换用更强大的VLM模型（如GPT-4o） |
| MarkItDown对非jpg/png格式支持有限 | 低 | webp/bmp等图片无法描述 | 预转换为png后再调MarkItDown |
| FunASR在短音频上效果差 | 低 | 短语音丢失 | 对<5s音频做特殊处理或跳过 |
| llm_wiki桌面应用未运行时CLI无法触发编译 | 中 | 命令执行但编译不触发 | CLI检测llm_wiki API是否可达，不可达时提示用户启动 |

---

## 12. MVP之后的演进方向

```
MVP（当前）                    Phase 2                       Phase 3
─────────────               ──────────────               ──────────────
个人知识库                   个人知识库+                    企业知识中台
图片+音频+文档               图片+音频+视频+文档            全模态+Agent服务
一键CLI自动编译              文件夹监控自动预处理+编译       实时编译+自检
Obsidian查看                Web界面                      API+Web+Agent
本地单用户                   本地单用户                    多用户+权限
```

**Phase 2 关键增量：**
- 视频支持（拆帧+音频提取）
- 文件夹监控自动预处理（raw_sources/目录变更时自动触发，无需手动CLI）
- 增量编译（只处理新增文件）

**Phase 3 关键增量：**
- Web化改造
- 知识自检引擎
- 知识演进引擎
- Agent API

---

## 附录A：开源项目调研总结

### 图片→文本方案对比

| 项目 | Stars | 协议 | VLM描述 | OpenAI兼容 | 安装体积 | 与llm_wiki重叠 | 适配成本 |
|------|-------|------|---------|-----------|---------|--------------|---------|
| **MarkItDown** | ~8k | MIT | ✅ | ✅ `llm_client` | 轻 | 低 | 极低（pip install） |
| Docling | ~12k | MIT | ✅ | ✅ `ApiVlmOptions` | 重 | 高 | 中 |
| vlm-caption | ~2k | - | ✅ | ✅ | 中 | 无 | 中 |
| 自研 | - | - | 需实现 | 需实现 | 无 | 无 | 高（~100行） |

### 音频→文本方案对比

| 项目 | 引擎 | 中文效果 | 本地/云端 | 适配成本 |
|------|------|---------|----------|---------|
| **FunASR** | Paraformer | ⭐⭐⭐⭐⭐ | 本地 | 低（已有代码） |
| Docling | Whisper | ⭐⭐⭐ | 本地 | 中（需替换） |
| MarkItDown | Google Speech | ⭐⭐ | 云端 | 不可用 |

## 附录B：关键源文件引用

| 资源 | 路径 | 用途 |
|------|------|------|
| MarkItDown VLM caption核心 | `microsoft/markitdown` `packages/markitdown/src/markitdown/converters/_llm_caption.py` | 图片描述实现，35行，直接调OpenAI兼容API |
| MarkItDown ImageConverter | `microsoft/markitdown` `packages/markitdown/src/markitdown/converters/_image_converter.py` | 图片→Markdown完整流程 |
| FunASR转录实现 | `autoVideo_trae/src/asr/paraformer.py` | 复用基础，精简时间戳逻辑 |
| FunASR配置 | `autoVideo_trae/config/asr_config.yaml` | 模型路径和参数参考 |
| llm_wiki图片提取 | nashsu/llm_wiki `src-tauri/src/commands/extract_images.rs` | 已实现的PDF/PPTX/DOCX图片提取 |
| llm_wiki多模态计划 | nashsu/llm_wiki `plans/multimodal-images.md` | 官方VLM caption设计，长期对齐参考 |
| 企业知识中台理想架构 | `doc/架构设计/` 全13章 | 长期目标参考 |

## 附录C：llm_wiki 配置参考

在llm_wiki桌面应用中需配置：

```
LLM Provider: Custom OpenAI Compatible
API Base URL: https://open.bigmodel.cn/api/paas/v4
API Key: {用户的智谱API Key}
Model: glm-4.7
```

这样llm_wiki的知识编译引擎就会使用glm-4.7进行两步编译。
