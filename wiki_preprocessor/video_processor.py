"""Video processing module for extracting knowledge from video files."""

import base64
import json
import logging
import subprocess
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any

from openai import OpenAI

from wiki_preprocessor import asr_transcribe, cache
from wiki_preprocessor.llm_helpers import chat_collect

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
        model_name = video_config.get("analysis_model", "glm-4.7")
        content, _ = chat_collect(
            client,
            model_name,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=video_config.get("analysis_max_tokens", 4096),
            temperature=0.1,
        )

        # 解析 JSON
        # 寻找 JSON 部分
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
        with open(frame_path, "rb") as f:
            image_data = base64.b64encode(f.read()).decode("utf-8")

        model_name = vlm_config.get("model", "glm-5v-turbo")
        description, _ = chat_collect(
            client,
            model_name,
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
        logger.info(f"VLM described frame: {frame_path.name}")
        return description
    except Exception as e:
        logger.error(f"VLM description failed: {e}")
        return "（VLM分析失败）"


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
    safe_video_name = video_name.replace('"', "'")
    frontmatter = f"""---
title: "视频解析: {safe_video_name}"
source: "{video_name}"
type: video-analysis
description: "视频 {safe_video_name} 的解析结果与逐字稿摘要。"
generated_by: video-processor
timestamp: {created_str}
duration: "{duration_str}"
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