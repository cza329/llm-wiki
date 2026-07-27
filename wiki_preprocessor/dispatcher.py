import logging
from pathlib import Path

from wiki_preprocessor import cache, image_handler, asr_transcribe, video_processor, document_processor

logger = logging.getLogger("wiki_preprocessor.dispatcher")

DEFAULT_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".tiff"}
DEFAULT_AUDIO_EXTS = {".mp3", ".wav", ".flac", ".m4a", ".ogg", ".aac"}
DEFAULT_VIDEO_EXTS = {".mp4", ".mov", ".avi", ".mkv", ".webm", ".m4v", ".flv", ".wmv"}
DEFAULT_DOCUMENT_EXTS = {
    ".pdf", ".doc", ".docx", ".pptx", ".xlsx", ".xls",
    ".odt", ".odp", ".ods", ".csv",
    ".html", ".htm", ".xml", ".yaml", ".yml", ".json",
    ".md", ".mdx", ".txt", ".rtf",
}


def _get_image_exts(config: dict) -> set:
    exts = config.get("preprocessing", {}).get("image_exts")
    if exts:
        return set(exts)
    return DEFAULT_IMAGE_EXTS


def _get_audio_exts(config: dict) -> set:
    exts = config.get("preprocessing", {}).get("audio_exts")
    if exts:
        return set(exts)
    return DEFAULT_AUDIO_EXTS


def _get_video_exts(config: dict) -> set:
    exts = config.get("video", {}).get("exts")
    if exts:
        return set(exts)
    return DEFAULT_VIDEO_EXTS


def _get_document_exts(config: dict) -> set:
    exts = config.get("document", {}).get("exts")
    if exts:
        return set(exts)
    return DEFAULT_DOCUMENT_EXTS


def dispatch_file(file_path: Path, output_dir: Path, config: dict) -> Path | None:
    """Route a file to the appropriate handler.

    Returns the path of the output file in output_dir.
    """
    ext = file_path.suffix.lower()
    output_dir.mkdir(parents=True, exist_ok=True)

    if ext in _get_image_exts(config):
        return _handle_image(file_path, output_dir, config)
    elif ext in _get_video_exts(config):
        return _handle_video(file_path, output_dir, config)
    elif ext in _get_audio_exts(config):
        return _handle_audio(file_path, output_dir, config)
    elif ext in _get_document_exts(config):
        return _handle_document(file_path, output_dir, config)
    else:
        # Unknown format: try document processor
        return _handle_document(file_path, output_dir, config)


def _handle_image(file_path: Path, output_dir: Path, config: dict) -> Path:
    """Image → VLM caption → .caption.md"""
    file_hash = cache.compute_hash(file_path)
    caption_cache = cache.CaptionCache(
        Path(config.get("vlm", {}).get("caption_cache", ".wiki-cache/captions.json"))
    )

    cached = caption_cache.get(file_hash)
    if cached:
        logger.info(f"Cache hit for {file_path.name}")
        caption = cached
    else:
        md_client = image_handler.create_md_client(config)
        caption = image_handler.process_image(str(file_path), md_client)
        caption_cache.put(file_hash, caption)
        logger.info(f"VLM caption generated for {file_path.name}")

    out_path = output_dir / f"{file_path.stem}.caption.md"
    out_path.write_text(caption, encoding="utf-8")
    return out_path


def _handle_audio(file_path: Path, output_dir: Path, config: dict) -> Path:
    """Audio → FunASR transcript → .transcript.md"""
    use_gpu = config.get("asr", {}).get("use_gpu", True)
    text = asr_transcribe.transcribe(str(file_path), use_gpu=use_gpu)
    if not text:
        logger.warning(f"ASR returned empty for {file_path.name}")
        text = "(转录结果为空)"

    from datetime import datetime
    safe_stem = file_path.stem.replace('"', "'")
    content = (
        f"---\n"
        f'title: "音频转录: {safe_stem}"\n'
        f"source: \"{file_path.name}\"\n"
        f"type: audio-transcript\n"
        f'description: "音频文件 {safe_stem} 的自动转录文本。"\n'
        f"generated_by: funasr-paraformer-large\n"
        f"timestamp: {datetime.now().strftime('%Y-%m-%d')}\n"
        f"---\n\n"
        f"## 音频转录\n\n{text}\n"
    )
    out_path = output_dir / f"{file_path.stem}.transcript.md"
    out_path.write_text(content, encoding="utf-8")
    logger.info(f"Audio transcript saved: {out_path.name}")
    return out_path


def _handle_video(file_path: Path, output_dir: Path, config: dict) -> Path | None:
    """Video → full processing pipeline → .md"""
    logger.info(f"Processing video: {file_path.name}")
    result = video_processor.process_video(str(file_path), output_dir, config)
    if result:
        logger.info(f"Video analysis completed: {result.name}")
    else:
        logger.error(f"Video processing failed: {file_path.name}")
    return result


def _handle_document(file_path: Path, output_dir: Path, config: dict) -> Path | None:
    """Document → markitdown + image extraction → .md"""
    logger.info(f"Processing document: {file_path.name}")
    result = document_processor.process_document(str(file_path), output_dir, config)
    if result:
        logger.info(f"Document processed: {result.name}")
    else:
        logger.error(f"Document processing failed: {file_path.name}")
    return result


def batch_preprocess(input_dir: Path, output_dir: Path, config: dict) -> list[Path]:
    """Process all files in input_dir, return list of output paths."""
    results = []
    for file_path in sorted(input_dir.iterdir()):
        if not file_path.is_file():
            continue
        if file_path.name.startswith("."):
            continue
        try:
            out = dispatch_file(file_path, output_dir, config)
            results.append(out)
        except Exception as e:
            logger.error(f"Failed to process {file_path.name}: {e}")
    return results
