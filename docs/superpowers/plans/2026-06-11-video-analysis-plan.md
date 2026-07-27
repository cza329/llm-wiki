# 视频解析并编译功能实现计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 新增视频解析能力，将视频内容转化为结构化 Markdown 文档，后续由 llm_wiki 标准流程处理。

**Architecture:** 纯 Python 后端实现，新增 `video_processor.py` 模块，扩展 `dispatcher.py` 静默支持视频格式，复用现有 `asr_transcribe.py` 和智谱 API 调用模式。

**Tech Stack:** Python, FunASR, ffmpeg, 智谱 GLM-4.7/glm-5v-turbo (通过 OpenAI SDK 调用)

---

## 文件结构

| 文件 | 责责 | 操作 |
|------|------|------|
| `wiki_preprocessor/video_processor.py` | 视频处理核心逻辑 | 新增 |
| `wiki_preprocessor/dispatcher.py` | 文件路由，新增视频处理分支 | 扩展 |
| `wiki_preprocessor/config.py` | 配置，新增视频相关配置项 | 扩展 |
| `wiki_preprocessor/asr_transcribe.py` | ASR转录，新增带时间戳的转录方法 | 扩展 |
| `tests/test_video_processor.py` | 单元测试 | 新增 |

---

### Task 1: 扩展 config.py 添加视频配置

**Files:**
- Modify: `wiki_preprocessor/config.py`

- [ ] **Step 1: 添加视频配置项到 DEFAULTS**

在 `DEFAULTS` 字典中添加 `video` 配置节：

```python
DEFAULTS = {
    # ... existing config ...
    "video": {
        "exts": [".mp4", ".mov", ".avi", ".mkv", ".webm", ".m4v", ".flv", ".wmv"],
        "analysis_model": "glm-4.7",  # GLM-4.7 用于片段分析
        "analysis_max_tokens": 4096,
        "frame_delay": 0.2,  # 截图延时（秒）
        "max_segments": 10,  # 最大片段数
        "fallback_interval": 300,  # 分析失败时的固定截图间隔（秒）
        "video_cache": ".wiki-cache/video-cache.json",
    },
    # ... rest of config ...
}
```

- [ ] **Step 2: 验证配置加载**

运行：
```bash
cd "E:\Applications\pycharm\Python Projects\InterShip\XiaoLv\企业知识库"
python -c "from wiki_preprocessor.config import load_config; c = load_config(); print('video config:', c.get('video'))"
```
Expected: 输出包含 `video` 配置节

- [ ] **Step 3: Commit**

```bash
git add wiki_preprocessor/config.py
git commit -m "feat: 添加视频处理配置项
Co-Authored-By: Claude Opus 4.7 <noreply@anthropic.com>"
```

---

### Task 2: 实现带时间戳的 ASR 转录方法

**Files:**
- Modify: `wiki_preprocessor/asr_transcribe.py`
- Test: `tests/test_asr_transcribe.py`

- [ ] **Step 1: 添加带时间戳的转录方法**

在 `asr_transcribe.py` 中添加新方法：

```python
def transcribe_with_timestamps(audio_path: str, use_gpu: bool = True) -> list[dict]:
    """Transcribe audio file with timestamps.

    Returns:
        List of segments with timestamp info:
        [{"start": 0.0, "end": 2.5, "text": "第一句"}, ...]
    """
    global _model
    if _model is None:
        from funasr import AutoModel

        device = "cuda" if use_gpu else "cpu"
        try:
            _model = AutoModel(
                model="iic/speech_paraformer-large-vad-punc_asr_nat-zh-cn-16k-common-vocab8404-pytorch",
                vad_model="fsmn-vad",
                punc_model="ct-punc",
                disable_update=True,
                device=device,
            )
            logger.info("ASR model (paraformer-large) loaded successfully")
        except Exception as e:
            logger.warning(f"Primary ASR model failed: {e}, falling back to SenseVoiceSmall")
            _model = AutoModel(
                model="iic/SenseVoiceSmall",
                disable_update=True,
                device=device,
            )
            logger.info("ASR model (SenseVoiceSmall fallback) loaded")

    result = _model.generate(input=str(Path(audio_path).resolve()))
    return _extract_timestamps(result)


def _extract_timestamps(result) -> list[dict]:
    """Extract segments with timestamps from FunASR result."""
    segments = []
    for item in result:
        if isinstance(item, dict):
            # FunASR paraformer-large 返回的格式
            if "sentences" in item:
                for sent in item["sentences"]:
                    segments.append({
                        "start": sent.get("start", 0),
                        "end": sent.get("end", 0),
                        "text": sent.get("text", ""),
                    })
            elif item.get("text") and item.get("timestamp"):
                # 备选格式
                timestamps = item.get("timestamp", [])
                text = item.get("text", "")
                if timestamps:
                    segments.append({
                        "start": timestamps[0] if timestamps else 0,
                        "end": timestamps[-1] if len(timestamps) > 1 else timestamps[0],
                        "text": text,
                    })
    return segments


def timestamps_to_plain_text(segments: list[dict]) -> str:
    """Convert timestamped segments to plain text."""
    return "\n".join(seg["text"] for seg in segments if seg["text"])
```

- [ ] **Step 2: 添加测试**

在 `tests/test_asr_transcribe.py` 添加：

```python
def test_timestamps_to_plain_text():
    segments = [
        {"start": 0.0, "end": 2.5, "text": "第一句"},
        {"start": 2.5, "end": 5.0, "text": "第二句"},
    ]
    result = asr_transcribe.timestamps_to_plain_text(segments)
    assert result == "第一句\n第二句"


def test_extract_timestamps_empty():
    result = []
    segments = asr_transcribe._extract_timestamps(result)
    assert segments == []
```

- [ ] **Step 3: Run tests**

```bash
cd "E:\Applications\pycharm\Python Projects\InterShip\XiaoLv\企业知识库"
python -m pytest tests/test_asr_transcribe.py -v
```
Expected: 新增测试 PASS

- [ ] **Step 4: Commit**

```bash
git add wiki_preprocessor/asr_transcribe.py tests/test_asr_transcribe.py
git commit -m "feat: 添加带时间戳的 ASR 转录方法
Co-Authored-By: Claude Opus 4.7 <noreply@anthropic.com>"
```

---

### Task 3: 创建 video_processor.py 核心模块

**Files:**
- Create: `wiki_preprocessor/video_processor.py`
- Test: `tests/test_video_processor.py`

- [ ] **Step 1: 实现音频提取函数**

创建 `wiki_preprocessor/video_processor.py`：

```python
"""Video processing module for extracting knowledge from video files."""

import json
import logging
import subprocess
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any

from openai import OpenAI

from wiki_preprocessor import asr_transcribe, cache

logger = logging.getLogger("wiki_preprocessor.video")


def extract_audio(video_path: str, output_wav: str) -> bool:
    """Extract audio from video using ffmpeg.

    Args:
        video_path: Path to input video file
        output_wav: Path to output WAV file

    Returns:
        True if successful, False otherwise
    """
    try:
        cmd = [
            "ffmpeg",
            "-i", video_path,
            "-vn",  # No video
            "-acodec", "pcm_s16le",  # 16-bit PCM
            "-ar", "16000",  # 16kHz (FunASR optimal)
            "-ac", "1",  # Mono
            "-y",  # Overwrite
            output_wav,
        ]
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=300,  # 5 minutes max
        )
        if result.returncode != 0:
            logger.error(f"ffmpeg audio extraction failed: {result.stderr}")
            return False
        logger.info(f"Audio extracted: {output_wav}")
        return True
    except subprocess.TimeoutExpired:
        logger.error("ffmpeg timeout during audio extraction")
        return False
    except FileNotFoundError:
        logger.error("ffmpeg not found")
        return False
    except Exception as e:
        logger.error(f"Audio extraction error: {e}")
        return False
```

- [ ] **Step 2: 实现截图提取函数**

继续在 `video_processor.py` 中添加：

```python
def extract_frames(
    video_path: str,
    timestamps: list[float],
    output_dir: Path,
    frame_delay: float = 0.2,
) -> list[Path]:
    """Extract frames at specified timestamps using ffmpeg.

    Args:
        video_path: Path to input video file
        timestamps: List of timestamps in seconds
        output_dir: Directory to save frames
        frame_delay: Delay added to each timestamp (default 0.2s)

    Returns:
        List of paths to extracted frame images
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    frames = []

    for i, ts in enumerate(timestamps):
        actual_ts = ts + frame_delay
        frame_path = output_dir / f"frame_{i+1:03d}.png"

        try:
            cmd = [
                "ffmpeg",
                "-i", video_path,
                "-ss", str(actual_ts),
                "-vframes", "1",
                "-y",
                str(frame_path),
            ]
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=30,
            )
            if result.returncode == 0 and frame_path.exists():
                frames.append(frame_path)
                logger.info(f"Frame extracted: {frame_path.name} at {actual_ts}s")
            else:
                logger.warning(f"Frame extraction failed at {actual_ts}s: {result.stderr}")
        except Exception as e:
            logger.warning(f"Frame extraction error at {actual_ts}s: {e}")

    return frames
```

- [ ] **Step 3: 实现 GLM-4.7 片段分析函数**

继续添加：

```python
def analyze_segments_with_glm(
    plain_text: str,
    config: dict,
) -> list[dict]:
    """Use GLM-4.7 to identify important segments from transcript.

    Args:
        plain_text: Transcript text without timestamps
        config: Configuration dict with API settings

    Returns:
        List of important segments: [{"start_time", "end_time", "reason", "snippet_text"}, ...]
    """
    llm_config = config.get("llm", {})
    video_config = config.get("video", {})
    api_key = config.get("vlm", {}).get("api_key", "")

    if not api_key:
        logger.error("No API key configured for GLM")
        return []

    client = OpenAI(
        api_key=api_key,
        base_url=llm_config.get("api_base", "https://open.bigmodel.cn/api/paas/v4"),
    )

    prompt = f"""请分析以下视频转录文本，识别其中的重要片段。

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
{{"segments": [{{"start_time": 45, "end_time": 80, "reason": "核心技术概念解释", "snippet_text": "..."}}]}}

转录文本：
{plain_text}"""

    try:
        response = client.chat.completions.create(
            model=video_config.get("analysis_model", "glm-4.7"),
            messages=[{"role": "user", "content": prompt}],
            max_tokens=video_config.get("analysis_max_tokens", 4096),
            temperature=0.1,
        )
        content = response.choices[0].message.content

        # 解析 JSON
        # 尨找 JSON 部分
        json_start = content.find("{")
        json_end = content.rfind("}") + 1
        if json_start >= 0 and json_end > json_start:
            json_str = content[json_start:json_end]
            data = json.loads(json_str)
            segments = data.get("segments", [])
            logger.info(f"GLM identified {len(segments)} important segments")
            return segments[:video_config.get("max_segments", 10)]
        else:
            logger.warning("No JSON found in GLM response")
            return []
    except json.JSONDecodeError as e:
        logger.error(f"Failed to parse GLM response: {e}")
        return []
    except Exception as e:
        logger.error(f"GLM API error: {e}")
        return []
```

- [ ] **Step 4: 实现 VLM 截图描述函数**

继续添加：

```python
def describe_frame_with_vlm(
    frame_path: Path,
    config: dict,
) -> str:
    """Use VLM to describe a frame image.

    Args:
        frame_path: Path to frame image
        config: Configuration dict with VLM settings

    Returns:
        Description text
    """
    vlm_config = config.get("vlm", {})
    api_key = vlm_config.get("api_key", "")

    if not api_key:
        return "（VLM API密钥未配置）"

    client = OpenAI(
        api_key=api_key,
        base_url=vlm_config.get("api_base", "https://open.bigmodel.cn/api/paas/v4"),
    )

    prompt = "请客观描述这张图片的内容，用于知识库索引。要求：1.包含图中所有可见文字（原文引用）2.如有图表，描述坐标轴、数值、趋势 3.如有流程图/架构图，描述节点和箭头关系 4.不要推测或主观评论 5.2-4句话，纯文本输出"

    try:
        # 读取图片并转为 base64
        import base64
        with open(frame_path, "rb") as f:
            image_data = base64.b64encode(f.read()).decode("utf-8")

        response = client.chat.completions.create(
            model=vlm_config.get("model", "glm-5v-turbo"),
            messages=[
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:image/png;base64,{image_data}"
                            }
                        }
                    ]
                }
            ],
            max_tokens=512,
            temperature=0.1,
        )
        description = response.choices[0].message.content
        logger.info(f"VLM described frame: {frame_path.name}")
        return description
    except Exception as e:
        logger.error(f"VLM description failed: {e}")
        return "（VLM分析失败）"
```

- [ ] **Step 5: 实现 MD 文档生成函数**

继续添加：

```python
def format_timestamp(seconds: float) -> str:
    """Format seconds to HH:MM:SS or MM:SS."""
    mins = int(seconds // 60)
    secs = int(seconds % 60)
    if mins >= 60:
        hours = mins // 60
        mins = mins % 60
        return f"{hours:02d}:{mins:02d}:{secs:02d}"
    return f"{mins:02d}:{secs:02d}"


def generate_video_markdown(
    video_name: str,
    plain_text: str,
    timestamped_segments: list[dict],
    important_segments: list[dict],
    frame_descriptions: dict[str, str],
    duration_seconds: float,
    output_dir: Path,
    media_dir: Path,
) -> Path:
    """Generate the final Markdown document.

    Args:
        video_name: Original video filename
        plain_text: Transcript without timestamps
        timestamped_segments: Full transcript with timestamps
        important_segments: GLM-selected important segments
        frame_descriptions: Dict mapping frame filename to VLM description
        duration_seconds: Video duration in seconds
        output_dir: Directory to save the MD file
        media_dir: Directory containing frame images

    Returns:
        Path to generated MD file
    """
    output_dir.mkdir(parents=True, exist_ok=True)

    duration_str = format_timestamp(duration_seconds)
    created_str = datetime.now().isoformat(timespec="seconds")

    # Build frontmatter
    frontmatter = f"""---
source: "{video_name}"
type: video-analysis
generated_by: video-processor
created: {created_str}
duration: {duration_str}
---"""

    # Build plain text section
    plain_section = f"\n\n# 视频解析结果\n\n## 视频纯文本\n\n{plain_text}"

    # Build timestamped transcript table
    transcript_rows = []
    for seg in timestamped_segments:
        start_str = format_timestamp(seg["start"])
        end_str = format_timestamp(seg["end"])
        text = seg["text"]
        transcript_rows.append(f"| {start_str}-{end_str} | {text} |")
    transcript_table = "\n\n## 逐字稿（含时间戳）\n\n| 时间 | 文本 |\n|------|------|\n" + "\n".join(transcript_rows)

    # Build important segments section
    important_section = "\n\n## 重要片段\n"
    for i, seg in enumerate(important_segments, 1):
        start_str = format_timestamp(seg["start_time"])
        end_str = format_timestamp(seg["end_time"])
        reason = seg.get("reason", "")
        snippet = seg.get("snippet_text", "")
        frame_name = f"frame_{i:03d}.png"
        description = frame_descriptions.get(frame_name, "（无截图）")

        important_section += f"""
### 片段 {i}（{start_str}-{end_str}）

**截图描述**：{description}

![截图](media/{frame_name})

**原文片段**：{snippet}

**选择理由**：{reason}
"""

    # Combine all sections
    content = frontmatter + plain_section + transcript_table + important_section

    # Write file
    md_path = output_dir / f"{Path(video_name).stem}.video-analysis.md"
    md_path.write_text(content, encoding="utf-8")
    logger.info(f"Video analysis MD generated: {md_path.name}")

    return md_path
```

- [ ] **Step 6: 实现主处理函数**

继续添加：

```python
def process_video(
    video_path: str,
    output_dir: Path,
    config: dict,
) -> Path | None:
    """Process a video file and generate analysis Markdown.

    Args:
        video_path: Path to video file
        output_dir: Output directory (raw/sources/)
        config: Configuration dict

    Returns:
        Path to generated MD file, or None if failed
    """
    video_path = Path(video_path)
    video_hash = cache.compute_hash(video_path)

    # Check cache
    video_cache_path = Path(config.get("video", {}).get("video_cache", ".wiki-cache/video-cache.json"))
    video_cache = cache.IngestCache(video_cache_path)
    cached_result = video_cache.check(video_path.name, video_hash)
    if cached_result:
        logger.info(f"Cache hit for video: {video_path.name}")
        cached_md = Path(cached_result[0])
        if cached_md.exists():
            return cached_md

    # Get video duration using ffprobe
    duration_seconds = get_video_duration(str(video_path))
    if duration_seconds is None:
        logger.error("Failed to get video duration")
        return None

    # Create temp directory for intermediate files
    with tempfile.TemporaryDirectory() as temp_dir:
        temp_path = Path(temp_dir)

        # Step 1: Extract audio
        audio_wav = temp_path / "audio.wav"
        if not extract_audio(str(video_path), str(audio_wav)):
            logger.error("Audio extraction failed, aborting")
            return None

        # Step 2: Transcribe with timestamps
        timestamped_segments = asr_transcribe.transcribe_with_timestamps(str(audio_wav))
        plain_text = asr_transcribe.timestamps_to_plain_text(timestamped_segments)

        if not plain_text:
            logger.warning("ASR returned empty transcript")
            plain_text = "(转录结果为空)"

        # Step 3: Analyze with GLM-4.7
        important_segments = analyze_segments_with_glm(plain_text, config)

        # Fallback: if GLM failed, use fixed intervals
        video_config = config.get("video", {})
        if not important_segments:
            logger.warning("GLM analysis failed, using fallback intervals")
            fallback_interval = video_config.get("fallback_interval", 300)
            important_segments = []
            for ts in range(0, int(duration_seconds), fallback_interval):
                important_segments.append({
                    "start_time": ts,
                    "end_time": ts + 60,
                    "reason": "固定间隔截图",
                    "snippet_text": "",
                })

        # Step 4: Extract frames at important segment start times
        timestamps = [seg["start_time"] for seg in important_segments]
        media_dir = output_dir / "media" / video_path.stem
        frames = extract_frames(
            str(video_path),
            timestamps,
            media_dir,
            frame_delay=video_config.get("frame_delay", 0.2),
        )

        # Step 5: Describe frames with VLM
        frame_descriptions = {}
        for frame in frames:
            desc = describe_frame_with_vlm(frame, config)
            frame_descriptions[frame.name] = desc

        # Step 6: Generate MD
        md_path = generate_video_markdown(
            video_name=video_path.name,
            plain_text=plain_text,
            timestamped_segments=timestamped_segments,
            important_segments=important_segments,
            frame_descriptions=frame_descriptions,
            duration_seconds=duration_seconds,
            output_dir=output_dir,
            media_dir=media_dir,
        )

        # Save to cache
        video_cache.save(video_path.name, video_hash, [str(md_path)])

        return md_path


def get_video_duration(video_path: str) -> float | None:
    """Get video duration in seconds using ffprobe."""
    try:
        cmd = [
            "ffprobe",
            "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            video_path,
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        if result.returncode == 0:
            return float(result.stdout.strip())
        return None
    except Exception as e:
        logger.error(f"ffprobe error: {e}")
        return None
```

- [ ] **Step 7: Commit**

```bash
git add wiki_preprocessor/video_processor.py
git commit -m "feat: 创建 video_processor.py 核心模块
Co-Authored-By: Claude Opus 4.7 <noreply@anthropic.com>"
```

---

### Task 4: 扩展 dispatcher.py 支持视频

**Files:**
- Modify: `wiki_preprocessor/dispatcher.py`

- [ ] **Step 1: 添加视频扩展名常量和路由**

修改 `dispatcher.py`：

```python
import logging
import shutil
from pathlib import Path

from wiki_preprocessor import cache, image_handler, asr_transcribe, video_processor

logger = logging.getLogger("wiki_preprocessor.dispatcher")

DEFAULT_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".tiff"}
DEFAULT_AUDIO_EXTS = {".mp3", ".wav", ".flac", ".m4a", ".ogg", ".aac"}
DEFAULT_VIDEO_EXTS = {".mp4", ".mov", ".avi", ".mkv", ".webm", ".m4v", ".flv", ".wmv"}


def _get_video_exts(config: dict) -> set:
    exts = config.get("video", {}).get("exts")
    if exts:
        return set(exts)
    return DEFAULT_VIDEO_EXTS


def dispatch_file(file_path: Path, output_dir: Path, config: dict) -> Path | None:
    """Route a file to the appropriate handler.

    Returns the path of the output file in output_dir, or None if failed.
    """
    ext = file_path.suffix.lower()
    output_dir.mkdir(parents=True, exist_ok=True)

    if ext in _get_image_exts(config):
        return _handle_image(file_path, output_dir, config)
    elif ext in _get_video_exts(config):
        return _handle_video(file_path, output_dir, config)
    elif ext in _get_audio_exts(config):
        return _handle_audio(file_path, output_dir, config)
    else:
        return _handle_document(file_path, output_dir)


def _handle_video(file_path: Path, output_dir: Path, config: dict) -> Path | None:
    """Video → full processing pipeline → .md"""
    logger.info(f"Processing video: {file_path.name}")
    result = video_processor.process_video(str(file_path), output_dir, config)
    if result:
        logger.info(f"Video analysis completed: {result.name}")
    else:
        logger.error(f"Video processing failed: {file_path.name}")
    return result
```

- [ ] **Step 2: Run tests**

```bash
cd "E:\Applications\pycharm\Python Projects\InterShip\XiaoLv\企业知识库"
python -c "from wiki_preprocessor.dispatcher import DEFAULT_VIDEO_EXTS; print('video exts:', DEFAULT_VIDEO_EXTS)"
```
Expected: 输出视频扩展名集合

- [ ] **Step 3: Commit**

```bash
git add wiki_preprocessor/dispatcher.py
git commit -m "feat: 扩展 dispatcher 支持视频处理
Co-Authored-By: Claude Opus 4.7 <noreply@anthropic.com>"
```

---

### Task 5: 添加单元测试

**Files:**
- Create: `tests/test_video_processor.py`

- [ ] **Step 1: 创建测试文件**

创建 `tests/test_video_processor.py`：

```python
"""Tests for video_processor module."""

import tempfile
from pathlib import Path

from wiki_preprocessor import video_processor


def test_format_timestamp_short():
    """Test timestamp formatting for short durations."""
    assert video_processor.format_timestamp(45) == "00:45"
    assert video_processor.format_timestamp(125) == "02:05"


def test_format_timestamp_long():
    """Test timestamp formatting for long durations."""
    assert video_processor.format_timestamp(3661) == "01:01:01"
    assert video_processor.format_timestamp(7200) == "02:00:00"


def test_format_timestamp_zero():
    """Test timestamp formatting for zero."""
    assert video_processor.format_timestamp(0) == "00:00"


def test_generate_video_markdown():
    """Test MD generation."""
    with tempfile.TemporaryDirectory() as tmpdir:
        output_dir = Path(tmpdir) / "output"
        media_dir = Path(tmpdir) / "media"

        plain_text = "这是测试文本"
        timestamped_segments = [
            {"start": 0.0, "end": 2.0, "text": "这是"},
            {"start": 2.0, "end": 4.0, "text": "测试文本"},
        ]
        important_segments = [
            {"start_time": 0, "end_time": 4, "reason": "测试片段", "snippet_text": "这是测试文本"}
        ]
        frame_descriptions = {"frame_001.png": "测试图片描述"}

        md_path = video_processor.generate_video_markdown(
            video_name="test.mp4",
            plain_text=plain_text,
            timestamped_segments=timestamped_segments,
            important_segments=important_segments,
            frame_descriptions=frame_descriptions,
            duration_seconds=4.0,
            output_dir=output_dir,
            media_dir=media_dir,
        )

        assert md_path.exists()
        content = md_path.read_text(encoding="utf-8")
        assert "test.mp4" in content
        assert "这是测试文本" in content
        assert "测试图片描述" in content
        assert "00:00-00:02" in content
```

- [ ] **Step 2: Run tests**

```bash
cd "E:\Applications\pycharm\Python Projects\InterShip\XiaoLv\企业知识库"
python -m pytest tests/test_video_processor.py -v
```
Expected: 所有测试 PASS

- [ ] **Step 3: Commit**

```bash
git add tests/test_video_processor.py
git commit -m "test: 添加 video_processor 单元测试
Co-Authored-By: Claude Opus 4.7 <noreply@anthropic.com>"
```

---

### Task 6: 集成测试（手动验证）

**Files:** 无文件修改，仅运行验证

- [ ] **Step 1: 准备测试视频**

确保有一个测试视频文件（或创建一个短视频）：

```bash
# 如果没有测试视频，可以用 ffmpeg 创建一个5秒的空白视频
ffmpeg -f lavfi -i testsrc=duration=5:size=320x240:rate=30 -f lavfi -i sine=frequency=1000:duration=5 -c:v libx264 -c:a aac -y "E:\Applications\pycharm\Python Projects\InterShip\XiaoLv\企业知识库\test_video.mp4"
```

- [ ] **Step 2: 运行完整流程测试**

```bash
cd "E:\Applications\pycharm\Python Projects\InterShip\XiaoLv\企业知识库"
python -c "
from pathlib import Path
from wiki_preprocessor.config import load_config
from wiki_preprocessor.video_processor import process_video

config = load_config()
config['vlm']['api_key'] = 'YOUR_API_KEY'  # 替换为实际API密钥

output_dir = Path('raw/sources')
result = process_video('test_video.mp4', output_dir, config)
print('Result:', result)
"
```

Expected: 在 `raw/sources/` 生成 `.video-analysis.md` 文件

- [ ] **Step 3: 验证输出文档**

```bash
ls -la raw/sources/*.video-analysis.md
head -50 raw/sources/test_video.video-analysis.md
```

Expected: MD 文件包含 frontmatter、纯文本、逐字稿、重要片段等部分

---

## Self-Review

**1. Spec coverage:**
- ✅ 音频提取（ffmpeg）→ Task 3, Step 1
- ✅ ASR转录带时间戳 → Task 2
- ✅ GLM-4.7片段分析 → Task 3, Step 3
- ✅ ffmpeg截图 → Task 3, Step 2
- ✅ VLM截图描述 → Task 3, Step 4
- ✅ MD文档生成 → Task 3, Step 5
- ✅ dispatcher视频路由 → Task 4
- ✅ 缓存策略 → Task 3, Step 6 (复用 cache.py)
- ✅ 错误处理 → 各函数均有 fallback

**2. Placeholder scan:**
- ✅ 无 TBD/TODO
- ✅ 所有代码完整
- ✅ 无模糊描述

**3. Type consistency:**
- ✅ `process_video` 返回 `Path | None`
- ✅ `extract_frames` 返回 `list[Path]`
- ✅ `analyze_segments_with_glm` 返回 `list[dict]`
- ✅ 所有函数签名一致