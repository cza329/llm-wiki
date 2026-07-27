# Wiki Preprocessor MVP Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a ~300-line Python package that preprocesses images (VLM caption) and audio (FunASR transcript) into Markdown, copies docs into llm_wiki's source folder, and triggers compilation via API — one command end-to-end.

**Architecture:** Dispatcher routes files by extension. Images go through MarkItDown's VLM caption (via OpenAI-compatible API to glm-5v-turbo). Audio goes through FunASR Paraformer (already installed). Documents (PDF/PPTX/DOCX) copy directly. All outputs land in llm_wiki's `raw/sources/` directory, then API rescan triggers compilation.

**Tech Stack:** Python 3.12, markitdown, funasr, openai, pyyaml, pathlib, hashlib

---

## File Structure

```
企业知识库/
├── wiki_preprocessor/
│   ├── __init__.py              # Package marker, version
│   ├── __main__.py              # CLI entry point (~60 lines)
│   ├── config.py                # YAML config loader (~40 lines)
│   ├── dispatcher.py            # File type routing + batch processing (~80 lines)
│   ├── image_handler.py         # MarkItDown VLM caption wrapper + cache (~60 lines)
│   ├── asr_transcribe.py        # FunASR adapter, simplified from autoVideo (~70 lines)
│   └── cache.py                 # SHA-256 dedup cache (~35 lines)
├── tests/
│   ├── __init__.py
│   ├── test_cache.py            # Cache unit tests
│   ├── test_config.py           # Config loading tests
│   ├── test_dispatcher.py       # Dispatcher routing tests (mocked)
│   ├── test_image_handler.py    # Image handler tests (mocked VLM)
│   └── test_asr_transcribe.py   # ASR transcription tests (mocked FunASR)
├── config.yaml                  # Default config file
├── requirements.txt             # Dependencies
└── docs/superpowers/plans/      # This plan
```

---

### Task 1: Project Skeleton + Config Module

**Files:**
- Create: `wiki_preprocessor/__init__.py`
- Create: `wiki_preprocessor/config.py`
- Create: `config.yaml`
- Create: `requirements.txt`
- Create: `tests/__init__.py`
- Create: `tests/test_config.py`

- [ ] **Step 1: Write failing test for config loading**

```python
# tests/test_config.py
import pytest
from pathlib import Path
import yaml
from wiki_preprocessor.config import load_config


def test_load_config_from_file(tmp_path):
    """Config loads from YAML file with all sections."""
    config_file = tmp_path / "config.yaml"
    config_file.write_text(yaml.dump({
        "vlm": {
            "model": "glm-5v-turbo",
            "api_base": "https://open.bigmodel.cn/api/paas/v4",
            "api_key": "test-key",
            "prompt": "Describe this image.",
        },
        "asr": {
            "use_gpu": True,
        },
        "preprocessing": {
            "output_dir": "./preprocessed",
        },
    }))
    config = load_config(config_file)
    assert config["vlm"]["model"] == "glm-5v-turbo"
    assert config["asr"]["use_gpu"] is True


def test_load_config_defaults(tmp_path):
    """Config fills defaults for missing sections."""
    config_file = tmp_path / "config.yaml"
    config_file.write_text("vlm:\n  api_key: test-key\n")
    config = load_config(config_file)
    assert config["vlm"]["model"] == "glm-5v-turbo"
    assert config["vlm"]["api_base"] == "https://open.bigmodel.cn/api/paas/v4"
    assert config["asr"]["use_gpu"] is True


def test_load_config_missing_file():
    """Raises FileNotFoundError for missing config file."""
    with pytest.raises(FileNotFoundError):
        load_config(Path("/nonexistent/config.yaml"))
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd "E:/Applications/pycharm/Python Projects/InterShip/XiaoLv/企业知识库" && python -m pytest tests/test_config.py -v`
Expected: FAIL — `wiki_preprocessor` module not found

- [ ] **Step 3: Write implementation**

```python
# wiki_preprocessor/__init__.py
__version__ = "0.1.0"
```

```python
# wiki_preprocessor/config.py
import os
from pathlib import Path
import yaml

DEFAULTS = {
    "vlm": {
        "model": "glm-5v-turbo",
        "api_base": "https://open.bigmodel.cn/api/paas/v4",
        "api_key": "",
        "prompt": "请客观描述这张图片的内容，用于知识库索引。要求：1.包含图中所有可见文字（原文引用）2.如有图表，描述坐标轴、数值、趋势 3.如有流程图/架构图，描述节点和箭头关系 4.不要推测或主观评论 5.2-4句话，纯文本输出",
        "max_image_size": 2048,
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
        "output_dir": "./preprocessed",
        "image_exts": [".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".tiff"],
        "audio_exts": [".mp3", ".wav", ".flac", ".m4a", ".ogg", ".aac"],
    },
    "llm_wiki": {
        "api_base": "http://localhost:19828",
        "project_id": "",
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
```

- [ ] **Step 4: Create config.yaml and requirements.txt**

```yaml
# config.yaml
vlm:
  api_key: "${ZHIPU_API_KEY}"

asr:
  use_gpu: true

preprocessing:
  output_dir: "./preprocessed"

llm_wiki:
  api_base: "http://localhost:19828"
  project_id: ""
```

```
# requirements.txt
markitdown>=0.1.0
funasr>=1.0.0
openai>=1.0.0
Pillow>=10.0.0
pyyaml>=6.0
pytest>=7.0.0
```

- [ ] **Step 5: Create tests/__init__.py (empty)**

```python
# tests/__init__.py
```

- [ ] **Step 6: Run tests to verify they pass**

Run: `cd "E:/Applications/pycharm/Python Projects/InterShip/XiaoLv/企业知识库" && python -m pytest tests/test_config.py -v`
Expected: All 3 tests PASS

- [ ] **Step 7: Commit**

```bash
git add wiki_preprocessor/__init__.py wiki_preprocessor/config.py config.yaml requirements.txt tests/__init__.py tests/test_config.py
git commit -m "feat: project skeleton with config module and tests"
```

---

### Task 2: SHA-256 Cache Module

**Files:**
- Create: `wiki_preprocessor/cache.py`
- Create: `tests/test_cache.py`

- [ ] **Step 1: Write failing tests for cache**

```python
# tests/test_cache.py
import json
import pytest
from pathlib import Path
from wiki_preprocessor.cache import CaptionCache


def test_cache_miss(tmp_path):
    """Returns None for unseen file hash."""
    cache = CaptionCache(tmp_path / "cache.json")
    assert cache.get("abc123") is None


def test_cache_put_and_get(tmp_path):
    """Stores and retrieves caption by file hash."""
    cache = CaptionCache(tmp_path / "cache.json")
    cache.put("abc123", "A description of the image.")
    assert cache.get("abc123") == "A description of the image."


def test_cache_persists_to_disk(tmp_path):
    """Cache writes to JSON file and survives reload."""
    cache_file = tmp_path / "cache.json"
    cache = CaptionCache(cache_file)
    cache.put("hash1", "caption1")
    cache.put("hash2", "caption2")

    cache2 = CaptionCache(cache_file)
    assert cache2.get("hash1") == "caption1"
    assert cache2.get("hash2") == "caption2"


def test_cache_overwrite(tmp_path):
    """Putting same hash overwrites previous value."""
    cache = CaptionCache(tmp_path / "cache.json")
    cache.put("abc", "old caption")
    cache.put("abc", "new caption")
    assert cache.get("abc") == "new caption"


def test_compute_file_hash(tmp_path):
    """compute_hash returns consistent SHA-256 for file content."""
    from wiki_preprocessor.cache import compute_hash
    f = tmp_path / "test.bin"
    f.write_bytes(b"hello world")
    h1 = compute_hash(f)
    h2 = compute_hash(f)
    assert h1 == h2
    assert len(h1) == 64  # SHA-256 hex digest
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd "E:/Applications/pycharm/Python Projects/InterShip/XiaoLv/企业知识库" && python -m pytest tests/test_cache.py -v`
Expected: FAIL — module not found

- [ ] **Step 3: Write implementation**

```python
# wiki_preprocessor/cache.py
import hashlib
import json
from pathlib import Path


def compute_hash(file_path: Path) -> str:
    h = hashlib.sha256()
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


class CaptionCache:
    def __init__(self, cache_path: Path):
        self._path = Path(cache_path)
        self._data: dict[str, str] = {}
        if self._path.exists():
            with open(self._path, "r", encoding="utf-8") as f:
                self._data = json.load(f)

    def get(self, file_hash: str) -> str | None:
        return self._data.get(file_hash)

    def put(self, file_hash: str, caption: str) -> None:
        self._data[file_hash] = caption
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with open(self._path, "w", encoding="utf-8") as f:
            json.dump(self._data, f, ensure_ascii=False, indent=2)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd "E:/Applications/pycharm/Python Projects/InterShip/XiaoLv/企业知识库" && python -m pytest tests/test_cache.py -v`
Expected: All 5 tests PASS

- [ ] **Step 5: Commit**

```bash
git add wiki_preprocessor/cache.py tests/test_cache.py
git commit -m "feat: SHA-256 dedup cache for image captions"
```

---

### Task 3: Image Handler (MarkItDown VLM Caption)

**Files:**
- Create: `wiki_preprocessor/image_handler.py`
- Create: `tests/test_image_handler.py`

- [ ] **Step 1: Write failing tests for image handler**

```python
# tests/test_image_handler.py
import pytest
from unittest.mock import MagicMock, patch
from pathlib import Path
from wiki_preprocessor.image_handler import create_md_client, process_image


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
        with patch("wiki_preprocessor.image_handler.MarkItDown") as mock_md:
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd "E:/Applications/pycharm/Python Projects/InterShip/XiaoLv/企业知识库" && python -m pytest tests/test_image_handler.py -v`
Expected: FAIL — module not found

- [ ] **Step 3: Write implementation**

```python
# wiki_preprocessor/image_handler.py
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
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd "E:/Applications/pycharm/Python Projects/InterShip/XiaoLv/企业知识库" && python -m pytest tests/test_image_handler.py -v`
Expected: All 2 tests PASS

- [ ] **Step 5: Commit**

```bash
git add wiki_preprocessor/image_handler.py tests/test_image_handler.py
git commit -m "feat: image handler wrapping MarkItDown VLM caption"
```

---

### Task 4: ASR Transcribe Module (FunASR Adapter)

**Files:**
- Create: `wiki_preprocessor/asr_transcribe.py`
- Create: `tests/test_asr_transcribe.py`

- [ ] **Step 1: Write failing tests for ASR transcribe**

```python
# tests/test_asr_transcribe.py
import pytest
from unittest.mock import patch, MagicMock
from wiki_preprocessor.asr_transcribe import transcribe, _extract_text


def test_extract_text_single_segment():
    """Extracts text from a single result segment."""
    result = [{"text": "Hello world this is a test."}]
    assert _extract_text(result) == "Hello world this is a test."


def test_extract_text_multiple_segments():
    """Joins multiple segments with double newline."""
    result = [
        {"text": "First segment."},
        {"text": "Second segment."},
    ]
    assert _extract_text(result) == "First segment.\n\nSecond segment."


def test_extract_text_skips_empty():
    """Skips segments without text."""
    result = [
        {"text": "Good."},
        {"no_text": True},
        {"text": ""},
        {"text": "More."},
    ]
    assert _extract_text(result) == "Good.\n\nMore."


def test_extract_text_empty_result():
    """Returns empty string for empty result."""
    assert _extract_text([]) == ""
    assert _extract_text([{"no_text": True}]) == ""


def test_transcribe_calls_model(tmp_path):
    """transcribe loads model and calls generate."""
    from wiki_preprocessor import asr_transcribe
    asr_transcribe._model = None

    mock_model = MagicMock()
    mock_model.generate.return_value = [{"text": "Transcribed text."}]
    audio = tmp_path / "test.wav"
    audio.write_bytes(b"\x00" * 100)

    with patch("wiki_preprocessor.asr_transcribe._load_model", return_value=mock_model):
        result = transcribe(str(audio))

    assert result == "Transcribed text."
    mock_model.generate.assert_called_once()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd "E:/Applications/pycharm/Python Projects/InterShip/XiaoLv/企业知识库" && python -m pytest tests/test_asr_transcribe.py -v`
Expected: FAIL — module not found

- [ ] **Step 3: Write implementation**

```python
# wiki_preprocessor/asr_transcribe.py
import logging
from pathlib import Path

logger = logging.getLogger("wiki_preprocessor.asr")

_model = None


def _load_model(config: dict):
    global _model
    if _model is not None:
        return _model

    from funasr import AutoModel

    asr = config.get("asr", {})
    use_gpu = asr.get("use_gpu", True)
    device = "cuda" if use_gpu else "cpu"

    model_name = asr.get("model", "iic/speech_paraformer-large-vad-punc_asr_nat-zh-cn-16k-common-vocab8404-pytorch")
    vad_model = asr.get("vad_model", "fsmn-vad")
    punc_model = asr.get("punc_model", "ct-punc")

    logger.info(f"Loading ASR model: {model_name}")
    try:
        _model = AutoModel(
            model=model_name,
            vad_model=vad_model,
            punc_model=punc_model,
            disable_update=True,
            device=device,
        )
    except Exception as e:
        logger.warning(f"Primary model failed: {e}, trying fallback")
        fallback = asr.get("fallback_model", "iic/SenseVoiceSmall")
        _model = AutoModel(
            model=fallback,
            vad_model="fsmn-vad",
            disable_update=True,
            device=device,
        )
    return _model


def transcribe(audio_path: str, config: dict | None = None) -> str:
    """Transcribe audio file, return plain text."""
    config = config or {}
    audio_path = str(Path(audio_path).resolve())
    model = _load_model(config)
    result = model.generate(input=audio_path)
    return _extract_text(result)


def _extract_text(result) -> str:
    """Extract plain text from FunASR result, joining segments."""
    texts = []
    for item in result:
        if isinstance(item, dict) and item.get("text"):
            texts.append(item["text"])
    return "\n\n".join(texts)


def unload_model():
    global _model
    if _model is not None:
        del _model
        _model = None
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd "E:/Applications/pycharm/Python Projects/InterShip/XiaoLv/企业知识库" && python -m pytest tests/test_asr_transcribe.py -v`
Expected: All 5 tests PASS

- [ ] **Step 5: Commit**

```bash
git add wiki_preprocessor/asr_transcribe.py tests/test_asr_transcribe.py
git commit -m "feat: FunASR audio transcription adapter"
```

---

### Task 5: Dispatcher (File Type Routing)

**Files:**
- Create: `wiki_preprocessor/dispatcher.py`
- Create: `tests/test_dispatcher.py`

- [ ] **Step 1: Write failing tests for dispatcher**

```python
# tests/test_dispatcher.py
import pytest
from unittest.mock import patch, MagicMock
from pathlib import Path
from wiki_preprocessor.dispatcher import dispatch_file, batch_preprocess, IMAGE_EXTS, AUDIO_EXTS


def test_image_exts():
    assert ".png" in IMAGE_EXTS
    assert ".jpg" in IMAGE_EXTS
    assert ".jpeg" in IMAGE_EXTS


def test_audio_exts():
    assert ".mp3" in AUDIO_EXTS
    assert ".wav" in AUDIO_EXTS


def test_dispatch_image(tmp_path):
    """Image file routes to image handler."""
    img = tmp_path / "photo.png"
    img.write_bytes(b"\x89PNG" + b"\x00" * 50)
    config = {"vlm": {"api_key": "k", "api_base": "http://x", "model": "m", "prompt": "p"}}

    with patch("wiki_preprocessor.dispatcher.image_handler") as mock_ih:
        mock_ih.process_image.return_value = "A photo caption."
        with patch("wiki_preprocessor.dispatcher.cache") as mock_cache:
            mock_cache.compute_hash.return_value = "abc"
            mock_cache.CaptionCache.return_value.get.return_value = None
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


def test_dispatch_document(tmp_path):
    """PDF file copies to output dir and returns the copied path."""
    pdf = tmp_path / "report.pdf"
    pdf.write_bytes(b"%PDF-1.4" + b"\x00" * 50)
    config = {}
    out_dir = tmp_path / "out"
    result_path = dispatch_file(pdf, out_dir, config)
    assert result_path is not None
    assert result_path.name == "report.pdf"
    assert result_path.exists()


def test_dispatch_unknown(tmp_path):
    """Unknown file type copies to output dir."""
    f = tmp_path / "data.xyz"
    f.write_bytes(b"\x00" * 10)
    config = {}
    out_dir = tmp_path / "out"
    result_path = dispatch_file(f, out_dir, config)
    assert result_path is not None
    assert result_path.name == "data.xyz"


def test_batch_preprocess(tmp_path):
    """batch_preprocess processes all files in input dir."""
    (tmp_path / "a.png").write_bytes(b"\x89PNG" + b"\x00" * 10)
    (tmp_path / "b.mp3").write_bytes(b"\x00" * 10)
    (tmp_path / "c.pdf").write_bytes(b"%PDF" + b"\x00" * 10)

    config = {
        "vlm": {"api_key": "k", "api_base": "http://x", "model": "m", "prompt": "p"},
        "asr": {},
    }
    out_dir = tmp_path / "out"

    with patch("wiki_preprocessor.dispatcher.dispatch_file") as mock_dispatch:
        mock_dispatch.side_effect = lambda f, o, c: o / f.name
        results = batch_preprocess(tmp_path, out_dir, config)

    assert len(results) == 3
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd "E:/Applications/pycharm/Python Projects/InterShip/XiaoLv/企业知识库" && python -m pytest tests/test_dispatcher.py -v`
Expected: FAIL — module not found

- [ ] **Step 3: Write implementation**

```python
# wiki_preprocessor/dispatcher.py
import logging
import shutil
from pathlib import Path

from wiki_preprocessor import cache, image_handler, asr_transcribe

logger = logging.getLogger("wiki_preprocessor.dispatcher")

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".tiff"}
AUDIO_EXTS = {".mp3", ".wav", ".flac", ".m4a", ".ogg", ".aac"}


def dispatch_file(file_path: Path, output_dir: Path, config: dict) -> Path:
    """Route a file to the appropriate handler.

    Returns the path of the output file in output_dir.
    """
    ext = file_path.suffix.lower()
    output_dir.mkdir(parents=True, exist_ok=True)

    if ext in IMAGE_EXTS:
        return _handle_image(file_path, output_dir, config)
    elif ext in AUDIO_EXTS:
        return _handle_audio(file_path, output_dir, config)
    else:
        return _handle_document(file_path, output_dir)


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
    text = asr_transcribe.transcribe(str(file_path), config)
    if not text:
        logger.warning(f"ASR returned empty for {file_path.name}")
        text = "(转录结果为空)"

    from datetime import datetime
    content = (
        f"---\n"
        f"source: \"{file_path.name}\"\n"
        f"type: audio-transcript\n"
        f"generated_by: funasr-paraformer-large\n"
        f"created: {datetime.now().isoformat(timespec='seconds')}\n"
        f"---\n\n"
        f"## 音频转录\n\n{text}\n"
    )
    out_path = output_dir / f"{file_path.stem}.transcript.md"
    out_path.write_text(content, encoding="utf-8")
    logger.info(f"Audio transcript saved: {out_path.name}")
    return out_path


def _handle_document(file_path: Path, output_dir: Path) -> Path:
    """Document → copy to output dir for llm_wiki to process."""
    out_path = output_dir / file_path.name
    shutil.copy2(file_path, out_path)
    logger.info(f"Document copied: {file_path.name}")
    return out_path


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
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd "E:/Applications/pycharm/Python Projects/InterShip/XiaoLv/企业知识库" && python -m pytest tests/test_dispatcher.py -v`
Expected: All 6 tests PASS

- [ ] **Step 5: Commit**

```bash
git add wiki_preprocessor/dispatcher.py tests/test_dispatcher.py
git commit -m "feat: file type dispatcher with batch preprocessing"
```

---

### Task 6: CLI Entry Point + API Rescan

**Files:**
- Create: `wiki_preprocessor/__main__.py`
- Test: manual (requires running llm_wiki or full integration)

- [ ] **Step 1: Write the CLI module**

```python
# wiki_preprocessor/__main__.py
"""CLI entry point: python -m wiki_preprocessor ./raw_sources/ --project ./my_wiki"""

import argparse
import logging
import sys
from pathlib import Path

from wiki_preprocessor.config import load_config
from wiki_preprocessor.dispatcher import batch_preprocess


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        prog="wiki_preprocessor",
        description="Multimodal preprocessor for LLM Wiki knowledge base",
    )
    parser.add_argument(
        "input_dir",
        type=Path,
        help="Directory containing files to preprocess",
    )
    parser.add_argument(
        "--project",
        type=Path,
        required=True,
        help="Path to llm_wiki project directory (contains raw/sources/)",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=None,
        help="Path to config.yaml (default: ./config.yaml)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show what would be processed without actually processing",
    )
    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="Enable debug logging",
    )
    return parser.parse_args(argv)


def trigger_rescan(api_base: str, project_id: str) -> bool:
    """Trigger llm_wiki source rescan via API."""
    if not project_id:
        logging.warning("No llm_wiki project_id configured, skipping rescan")
        return False

    import urllib.request
    import urllib.error

    url = f"{api_base}/api/v1/projects/{project_id}/sources/rescan"
    try:
        req = urllib.request.Request(url, method="POST", data=b"")
        with urllib.request.urlopen(req, timeout=10) as resp:
            if resp.status == 200:
                logging.info("llm_wiki rescan triggered successfully")
                return True
            else:
                logging.warning(f"Rescan returned status {resp.status}")
                return False
    except urllib.error.URLError as e:
        logging.warning(f"Could not reach llm_wiki API at {api_base}: {e}")
        logging.warning("Make sure llm_wiki desktop app is running")
        return False


def main(argv=None):
    args = parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    logger = logging.getLogger("wiki_preprocessor")

    if not args.input_dir.exists():
        logger.error(f"Input directory not found: {args.input_dir}")
        sys.exit(1)

    config_path = args.config or Path("config.yaml")
    config = load_config(config_path if config_path.exists() else None)

    sources_dir = args.project / "raw" / "sources"
    sources_dir.mkdir(parents=True, exist_ok=True)

    logger.info(f"Scanning {args.input_dir} ...")

    if args.dry_run:
        from wiki_preprocessor.dispatcher import IMAGE_EXTS, AUDIO_EXTS
        for f in sorted(args.input_dir.iterdir()):
            if not f.is_file() or f.name.startswith("."):
                continue
            ext = f.suffix.lower()
            if ext in IMAGE_EXTS:
                print(f"  [IMAGE]    {f.name} → {f.stem}.caption.md")
            elif ext in AUDIO_EXTS:
                print(f"  [AUDIO]    {f.name} → {f.stem}.transcript.md")
            else:
                print(f"  [DOCUMENT] {f.name} → copy as-is")
        return

    results = batch_preprocess(args.input_dir, sources_dir, config)
    logger.info(f"Processed {len(results)} files → {sources_dir}")

    llm_wiki_cfg = config.get("llm_wiki", {})
    trigger_rescan(
        api_base=llm_wiki_cfg.get("api_base", "http://localhost:19828"),
        project_id=llm_wiki_cfg.get("project_id", ""),
    )

    logger.info("Done. Open the project in llm_wiki or Obsidian to view.")


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: Test CLI help output**

Run: `cd "E:/Applications/pycharm/Python Projects/InterShip/XiaoLv/企业知识库" && python -m wiki_preprocessor --help`
Expected: Help message showing input_dir, --project, --config, --dry-run, --verbose

- [ ] **Step 3: Test dry-run mode**

Run: `cd "E:/Applications/pycharm/Python Projects/InterShip/XiaoLv/企业知识库" && python -m wiki_preprocessor ./doc --project ./my_wiki --dry-run`
Expected: Lists files with their routing type

- [ ] **Step 4: Commit**

```bash
git add wiki_preprocessor/__main__.py
git commit -m "feat: CLI entry point with dry-run and llm_wiki rescan"
```

---

### Task 7: Run Full Test Suite + Install markitdown

**Files:** No new files

- [ ] **Step 1: Install markitdown**

Run: `pip install "markitdown>=0.1.0"`
Expected: Successfully installed

- [ ] **Step 2: Run full test suite**

Run: `cd "E:/Applications/pycharm/Python Projects/InterShip/XiaoLv/企业知识库" && python -m pytest tests/ -v`
Expected: All tests PASS

- [ ] **Step 3: Fix any failures**

If any tests fail, read the error output, fix the code, re-run.

- [ ] **Step 4: Final commit (if any fixes needed)**

```bash
git add -u
git commit -m "fix: test fixes from full suite run"
```

---

## Self-Review Checklist

**1. Spec coverage:**
- Config loading (YAML + defaults + env vars) → Task 1 ✓
- SHA-256 cache for image dedup → Task 2 ✓
- MarkItDown VLM caption → Task 3 ✓
- FunASR audio transcription → Task 4 ✓
- File type dispatcher (image/audio/document) → Task 5 ✓
- CLI entry point with --project, --dry-run, --verbose → Task 6 ✓
- llm_wiki API rescan trigger → Task 6 ✓
- One-command automation → Task 6 ✓
- All file extensions from design doc → Task 5 ✓

**2. Placeholder scan:** No TBD/TODO/placeholders found. All code blocks contain complete implementation.

**3. Type consistency:** All functions use consistent signatures:
- `dispatch_file(file_path: Path, output_dir: Path, config: dict) -> Path`
- `batch_preprocess(input_dir: Path, output_dir: Path, config: dict) -> list[Path]`
- `transcribe(audio_path: str, config: dict | None = None) -> str`
- `process_image(image_path: str, md_client) -> str`
- `load_config(config_path: Path | None = None) -> dict`
- `compute_hash(file_path: Path) -> str`
- `CaptionCache(path: Path)` with `.get(hash) -> str | None` and `.put(hash, caption)`
