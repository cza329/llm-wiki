from pathlib import Path
from openai import OpenAI


def create_md_client(config: dict):
    """Create a MarkItDown instance configured with VLM client."""
    from markitdown import MarkItDown

    vlm = config["vlm"]
    client = OpenAI(
        api_key=vlm["api_key"],
        base_url=vlm["api_base"],
    )
    return MarkItDown(
        llm_client=client,
        llm_model=vlm["model"],
        llm_prompt=vlm["prompt"],
    )


def process_image(image_path: str, md_client) -> str:
    """Process a single image through MarkItDown VLM caption.

    Returns the caption Markdown text.
    """
    return md_client.convert(image_path).text_content
