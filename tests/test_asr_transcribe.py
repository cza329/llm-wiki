import pytest
from unittest.mock import patch, MagicMock
from wiki_preprocessor.asr_transcribe import (
    transcribe,
    _extract_text,
    timestamps_to_plain_text,
    _extract_timestamps,
)


def test_extract_text_single_segment():
    result = [{"text": "Hello world this is a test."}]
    assert _extract_text(result) == "Hello world this is a test."


def test_extract_text_multiple_segments():
    result = [
        {"text": "First segment."},
        {"text": "Second segment."},
    ]
    assert _extract_text(result) == "First segment.\n\nSecond segment."


def test_extract_text_skips_empty():
    result = [
        {"text": "Good."},
        {"no_text": True},
        {"text": ""},
        {"text": "More."},
    ]
    assert _extract_text(result) == "Good.\n\nMore."


def test_extract_text_empty_result():
    assert _extract_text([]) == ""
    assert _extract_text([{"no_text": True}]) == ""


def test_transcribe_calls_model(tmp_path):
    from wiki_preprocessor import asr_transcribe
    asr_transcribe._model = None

    mock_model = MagicMock()
    mock_model.generate.return_value = [{"text": "Transcribed text."}]
    audio = tmp_path / "test.wav"
    audio.write_bytes(b"\x00" * 100)

    # Patch funasr.AutoModel (imported inside the function)
    with patch("funasr.AutoModel", return_value=mock_model):
        result = transcribe(str(audio), use_gpu=False)

    assert result == "Transcribed text."
    mock_model.generate.assert_called_once()


def test_timestamps_to_plain_text():
    segments = [
        {"start": 0.0, "end": 2.5, "text": "第一句"},
        {"start": 2.5, "end": 5.0, "text": "第二句"},
    ]
    result = timestamps_to_plain_text(segments)
    assert result == "第一句\n第二句"


def test_extract_timestamps_empty():
    result = []
    segments = _extract_timestamps(result)
    assert segments == []
