import sys
import pytest
from unittest.mock import MagicMock, patch
from pathlib import Path
from wiki_preprocessor.image_handler import create_md_client, process_image

# Ensure a mock markitdown module exists so that patch("markitdown.MarkItDown")
# and the lazy import inside create_md_client both resolve to the same mock.
if "markitdown" not in sys.modules:
    sys.modules["markitdown"] = MagicMock()


def test_create_md_client():
    """Creates MarkItDown with OpenAI client and custom prompt."""
    config = {
        "vlm": {
            "api_key": "test-key",
            "api_base": "https://api.test.com/v1",
            "model": "test-vlm",
            "prompt": "Describe it.",
        },
    }
    with patch("wiki_preprocessor.image_handler.OpenAI") as mock_openai:
        with patch("markitdown.MarkItDown") as mock_md:
            create_md_client(config)
            mock_openai.assert_called_once_with(
                api_key="test-key",
                base_url="https://api.test.com/v1",
            )
            mock_md.assert_called_once()
            call_kwargs = mock_md.call_args[1]
            assert call_kwargs["llm_model"] == "test-vlm"
            assert call_kwargs["llm_prompt"] == "Describe it."


def test_process_image_returns_markdown(tmp_path):
    """process_image returns caption text from MarkItDown."""
    mock_md = MagicMock()
    mock_result = MagicMock()
    mock_result.text_content = "# Description\n\nA test caption."
    mock_md.convert.return_value = mock_result

    img = tmp_path / "test.png"
    img.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 100)

    result = process_image(str(img), mock_md)
    assert result == "# Description\n\nA test caption."
    mock_md.convert.assert_called_once_with(str(img))
