---
name: video-analysis-design
description: 视频解析并编译功能设计文档
created: 2026-06-11
status: approved
---

# 视频解析并编译功能设计

## 背景

原版 nashsu/LLM Wiki 不支持视频知识提取（仅有视频预览播放功能）。本设计新增视频解析能力，将视频内容转化为结构化 Markdown 文档，后续由 llm_wiki 标准流程处理。

## 架构

新增模块 `video_processor.py`，扩展 `dispatcher.py`：

```
wiki_preprocessor/
├── video_processor.py   ← 新增：视频处理核心逻辑
├── dispatcher.py        ← 扩展：添加视频路由（静默支持）
├── asr_transcribe.py    ← 现有：音频转录（已支持）
└── config.py            ← 扩展：智谱API配置
```

WebUI 不新增 Tab，在"文件预处理"Tab 静默支持视频格式。

## 处理流程（Pipeline）

```
输入视频 (.mp4/.mov/.avi/.mkv/.webm)
    │
    ├─→ [Step 1] ffmpeg 提取音频 → .wav
    │
    ├─→ [Step 2] FunASR 转录 → 逐字稿 JSON（含时间戳）
    │       └─→ 同时生成纯文本（不含时间戳）
    │
    ├─→ [Step 3] 智谱 GLM-4.7 分析纯文本 → 提取重要片段列表
    │       输入：纯文本 + 引导提示
    │       输出：[{start_time, end_time, reason, snippet_text}, ...]
    │
    ├─→ [Step 4] ffmpeg 截图 → 重要片段起始+0.2s 处截图
    │       输出：frame_001.png, frame_002.png, ...
    │
    ├─→ [Step 5] 智谱 VLM (glm-5v-turbo) → 图片描述
    │       输出：每张截图的视觉描述
    │
    └─→ [Step 6] 生成 MD 文档 → 保存到 raw/sources/
```

## GLM-4.7 分析提示词设计

LLM 自主判断为主，提供引导性提示但不强制：

```
请分析以下视频转录文本，识别其中的重要片段。

引导建议（仅供参考，您可根据内容自主判断）：
- 信息密集片段：包含关键数据、技术细节、核心概念
- 观点转折片段：立场转变、结论推导、逻辑转折点
- 视觉展示片段：提及图表、演示、实例展示的内容
- 关键结论片段：总结性陈述、核心观点、最终结论

请输出 JSON 格式的重要片段列表，每个片段包含：
- start_time: 起始时间（秒）
- end_time: 结束时间（秒）
- reason: 选择理由（简短说明）
- snippet_text: 该片段的原文（不超过200字）

输出格式：
{
  "segments": [
    {
      "start_time": 45,
      "end_time": 80,
      "reason": "核心技术概念解释",
      "snippet_text": "..."
    }
  ]
}
```

## 输出文档结构

生成的 `.md` 文档格式：

```markdown
---
source: "视频文件名.mp4"
type: video-analysis
generated_by: video-processor
created: 2026-06-11T15:30:00
duration: 12:35
---

# 视频解析结果

## 视频纯文本

[ASR转录的纯文本，不含时间戳]

## 逐字稿（含时间戳）

| 时间 | 文本 |
|------|------|
| 00:00-00:15 | 第一句... |
| 00:15-00:32 | 第二句... |

## 重要片段

### 片段 1：[标题]（00:45-01:20）

**截图描述**：[VLM对截图的描述]

![截图](media/frame_001.png)

**原文片段**：[片段文本]

**选择理由**：[GLM判断的理由]

### 片段 2：...

[后续片段]
```

## 错误处理

| 异常情况 | 处理策略 |
|---------|---------|
| 音频提取失败 | 跳过处理，记录错误日志 |
| ASR失败 | 生成空转录文本，继续后续流程 |
| GLM-4.7分析失败 | 降级为固定时间间隔截图（每5分钟一张） |
| 截图失败 | 跳过该片段截图，仅保留文本描述 |
| VLM描述失败 | 截图保留，描述标记为"（VLM分析失败）" |

## 触发方式

混合模式：
- **自动监控**：监控指定目录，新视频自动进入处理队列
- **手动触发**：在"文件预处理"Tab 选择视频文件，点击处理按钮

处理完成后，生成的 `.md` 文档保存到 `raw/sources/`，后续由 llm_wiki 标准 ingest 流程处理。

## 视频格式支持

扩展名白名单：
- `.mp4`, `.mov`, `.avi`, `.mkv`, `.webm`, `.m4v`, `.flv`, `.wmv`

## 模块接口

### video_processor.py

```python
def process_video(
    video_path: str,
    output_dir: Path,
    config: dict,
) -> Path:
    """处理视频，生成解析 MD 文档。

    Args:
        video_path: 视频文件路径
        output_dir: 输出目录（raw/sources/）
        config: 配置字典，包含智谱API密钥等

    Returns:
        生成的 MD 文档路径
    """

def extract_audio(video_path: str, output_wav: str) -> bool:
    """ffmpeg 提取音频"""

def extract_frames(video_path: str, timestamps: list[float], output_dir: Path) -> list[Path]:
    """ffmpeg 在指定时间点截图"""
```

### dispatcher.py 扩展

```python
DEFAULT_VIDEO_EXTS = {".mp4", ".mov", ".avi", ".mkv", ".webm", ".m4v", ".flv", ".wmv"}

def _handle_video(file_path: Path, output_dir: Path, config: dict) -> Path:
    """Video → 全流程处理 → .md"""
    return video_processor.process_video(str(file_path), output_dir, config)
```

## 缓存策略

使用现有的 `cache.py` 模块：
- 基于视频文件 SHA-256 哈希
- 缓存键：视频哈希 + 处理配置哈希
- 缓存内容：生成的 MD 文档路径
- 增量处理：已处理的视频跳过