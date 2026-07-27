import pytest
from unittest.mock import patch, MagicMock
from pathlib import Path
from wiki_preprocessor.dispatcher import dispatch_file, batch_preprocess, DEFAULT_IMAGE_EXTS, DEFAULT_AUDIO_EXTS


def test_image_exts():
    assert ".png" in DEFAULT_IMAGE_EXTS
    assert ".jpg" in DEFAULT_IMAGE_EXTS
    assert ".jpeg" in DEFAULT_IMAGE_EXTS


def test_audio_exts():
    assert ".mp3" in DEFAULT_AUDIO_EXTS
    assert ".wav" in DEFAULT_AUDIO_EXTS


def test_dispatch_image(tmp_path):
    """Image file routes to image handler."""
    img = tmp_path / "photo.png"
    img.write_bytes(b"\x89PNG" + b"\x00" * 50)
    config = {"vlm": {"api_key": "k", "api_base": "http://x", "model": "m", "prompt": "p", "caption_cache": str(tmp_path / "cache.json")}}

    with patch("wiki_preprocessor.dispatcher.image_handler") as mock_ih:
        mock_ih.process_image.return_value = "A photo caption."
        with patch("wiki_preprocessor.dispatcher.cache") as mock_cache:
            mock_cache.compute_hash.return_value = "abc"
            mock_cache_instance = MagicMock()
            mock_cache_instance.get.return_value = None
            mock_cache.CaptionCache.return_value = mock_cache_instance
            result_path = dispatch_file(img, tmp_path / "out", config)
    assert result_path is not None
    assert result_path.name == "photo.caption.md"


def test_dispatch_audio(tmp_path):
    """Audio file routes to ASR handler."""
    audio = tmp_path / "meeting.mp3"
    audio.write_bytes(b"\x00" * 50)
    config = {"asr": {}}

    with patch("wiki_preprocessor.dispatcher.asr_transcribe") as mock_asr:
        mock_asr.transcribe.return_value = "Meeting transcript."
        result_path = dispatch_file(audio, tmp_path / "out", config)
    assert result_path is not None
    assert result_path.name == "meeting.transcript.md"
    assert "Meeting transcript." in result_path.read_text(encoding="utf-8")


def test_dispatch_document(tmp_path):
    """PDF file copies to output dir and returns the copied path."""
    pdf = tmp_path / "report.pdf"
    pdf.write_bytes(b"%PDF-1.4" + b"\x00" * 50)
    config = {}
    out_dir = tmp_path / "out"

    with patch("wiki_preprocessor.dispatcher.document_processor") as mock_dp:
        mock_dp.process_document.return_value = out_dir / "report.md"
        result_path = dispatch_file(pdf, out_dir, config)
    assert result_path is not None


def test_dispatch_unknown(tmp_path):
    """Unknown file type copies to output dir."""
    f = tmp_path / "data.xyz"
    f.write_bytes(b"\x00" * 10)
    config = {}
    out_dir = tmp_path / "out"

    with patch("wiki_preprocessor.dispatcher.document_processor") as mock_dp:
        mock_dp.process_document.return_value = out_dir / "data.xyz"
        result_path = dispatch_file(f, out_dir, config)
    assert result_path is not None


def test_batch_preprocess(tmp_path):
    """batch_preprocess processes all files in input dir."""
    (tmp_path / "a.png").write_bytes(b"\x89PNG" + b"\x00" * 10)
    (tmp_path / "b.mp3").write_bytes(b"\x00" * 10)
    (tmp_path / "c.pdf").write_bytes(b"%PDF" + b"\x00" * 10)

    config = {
        "vlm": {"api_key": "k", "api_base": "http://x", "model": "m", "prompt": "p", "caption_cache": str(tmp_path / "cache.json")},
        "asr": {},
    }
    out_dir = tmp_path / "out"

    with patch("wiki_preprocessor.dispatcher.dispatch_file") as mock_dispatch:
        mock_dispatch.side_effect = lambda f, o, c: o / f.name
        results = batch_preprocess(tmp_path, out_dir, config)

    assert len(results) == 3
