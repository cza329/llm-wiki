import os
from pathlib import Path
import yaml

DEFAULTS = {
    "llm": {
        "compile_model": "qwen3.5-plus",
        "api_base": "https://dashscope.aliyuncs.com/compatible-mode/v1",
    },
    "vlm": {
        "model": "qwen3.5-plus",
        "api_base": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "api_key": "",
        "prompt": "请客观描述这张图片的内容，用于知识库索引。要求：1.包含图中所有可见文字（原文引用）2.如有图表，描述坐标轴、数值、趋势 3.如有流程图/架构图，描述节点和箭头关系 4.不要推测或主观评论 5.2-4句话，纯文本输出",
        "caption_cache": ".wiki-cache/captions.json",
    },
    "asr": {
        "model": "iic/speech_paraformer-large-vad-punc_asr_nat-zh-cn-16k-common-vocab8404-pytorch",
        "vad_model": "fsmn-vad",
        "punc_model": "ct-punc",
        "use_gpu": True,
        "fallback_model": "iic/SenseVoiceSmall",
    },
    "preprocessing": {
        "image_exts": [".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".tiff"],
        "audio_exts": [".mp3", ".wav", ".flac", ".m4a", ".ogg", ".aac"],
    },
    "llm_wiki": {
        "api_base": "http://localhost:19828",
        "project_id": "",
    },
    "embedding": {
        "enabled": False,
        "endpoint": "",
        "api_key": "",
        "model": "",
        "max_chunk_chars": 1000,
        "overlap_chunk_chars": 200,
    },
    "search": {
        "provider": "none",
        "api_key": "",
        "serpapi_engine": "google",
        "searxng_url": "",
        "searxng_categories": ["general"],
        "searchcans_endpoint": "https://searchcans.youxikuang.cn/api/search",
        "searchcans_engine": "bing",
        "searchcans_timeout_ms": 10000,
    },
    "source_watch": {
        "enabled": True,
    },
    "compiler": {
        "generation_max_tokens": 8192,
        "analysis_max_tokens": 4096,
        "temperature": 0.1,
        "ingest_cache": ".wiki-cache/ingest-cache.json",
    },
    "video": {
        "exts": [".mp4", ".mov", ".avi", ".mkv", ".webm", ".m4v", ".flv", ".wmv"],
        "analysis_model": "qwen3.5-plus",
        "analysis_max_tokens": 4096,
        "frame_delay": 0.2,  # 截图延时（秒）
        "max_segments": 10,  # 最大片段数
        "fallback_interval": 300,  # 分析失败时的固定截图间隔（秒）
        "video_cache": ".wiki-cache/video-cache.json",
    },
    "document": {
        "exts": [".pdf", ".doc", ".docx", ".pptx", ".xlsx", ".xls", ".odt", ".odp", ".ods", ".csv", ".html", ".htm", ".xml", ".yaml", ".yml", ".json"],
        "min_image_width": 100,
        "min_image_height": 100,
        "max_images": 500,
        "document_cache": ".wiki-cache/document-cache.json",
    },
}


def _deep_merge(base: dict, override: dict) -> dict:
    result = base.copy()
    for k, v in override.items():
        if k in result and isinstance(result[k], dict) and isinstance(v, dict):
            result[k] = _deep_merge(result[k], v)
        else:
            result[k] = v
    return result


def _resolve_env_vars(config: dict) -> dict:
    resolved = {}
    for k, v in config.items():
        if isinstance(v, dict):
            resolved[k] = _resolve_env_vars(v)
        elif isinstance(v, str) and v.startswith("${") and v.endswith("}"):
            env_var = v[2:-1]
            resolved[k] = os.environ.get(env_var, "")
        else:
            resolved[k] = v
    return resolved


def load_config(config_path: Path | None = None) -> dict:
    defaults = DEFAULTS.copy()
    if config_path is None:
        return defaults

    if not config_path.exists():
        raise FileNotFoundError(f"Config file not found: {config_path}")

    with open(config_path, "r", encoding="utf-8") as f:
        user_config = yaml.safe_load(f) or {}

    merged = _deep_merge(defaults, user_config)
    return _resolve_env_vars(merged)
