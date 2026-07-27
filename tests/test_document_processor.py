"""Tests for document_processor module."""

import tempfile
from pathlib import Path

from wiki_preprocessor import document_processor


def test_extract_text_from_nonexistent():
    """Test markitdown with non-existent file returns empty."""
    from unittest.mock import patch, MagicMock
    with patch("markitdown.MarkItDown") as MockMD:
        mock_result = MagicMock()
        mock_result.text_content = ""
        mock_instance = MagicMock()
        mock_instance.convert.return_value = mock_result
        MockMD.return_value = mock_instance
        result = document_processor.extract_text_with_markitdown("/nonexistent/file.pdf")
    assert result == ""


def test_image_ext_whitelist():
    """Test image extension whitelist."""
    assert ".png" in document_processor.IMAGE_EXTS
    assert ".jpg" in document_processor.IMAGE_EXTS
    assert ".jpeg" in document_processor.IMAGE_EXTS
    assert ".svg" not in document_processor.IMAGE_EXTS


def test_media_prefixes():
    """Test OOXML media path prefixes."""
    assert document_processor.MEDIA_PREFIXES == ("ppt/media/", "word/media/", "xl/media/")
