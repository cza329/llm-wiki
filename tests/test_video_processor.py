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