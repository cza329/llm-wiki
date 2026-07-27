# 文档处理功能实现计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 新增文档处理能力，支持 PDF/DOCX/DOC/PPTX/XLSX 等文档转为 Markdown 文本并提取嵌入图片。

**Architecture:** 以 markitdown 为主方案提取文本，辅以手写代码处理 DOC 格式和嵌入图片提取（等效 Rust `extract_images.rs`）。

**Tech Stack:** Python, markitdown, python-docx, python-pptx, openpyxl, PyMuPDF, olefile

---

## 文件结构

| 文件 | 责任 | 操作 |
|------|------|------|
| `wiki_preprocessor/document_processor.py` | 文档处理核心模块 | 新增 |
| `wiki_preprocessor/dispatcher.py` | 文件路由，修改文档处理分支 | 扩展 |
| `wiki_preprocessor/config.py` | 配置，新增文档处理配置项 | 扩展 |
| `tests/test_document_processor.py` | 单元测试 | 新增 |

---

### Task 1: 扩展 config.py 添加文档处理配置

**Files:**
- Modify: `wiki_preprocessor/config.py`

- [ ] **Step 1: 添加文档处理配置项**

在 `DEFAULTS` 字典中添加 `document` 配置节：

```python
"document": {
    "exts": [".pdf", ".doc", ".docx", ".pptx", ".xlsx", ".xls", ".odt", ".odp", ".ods", ".csv", ".html", ".htm", ".xml", ".yaml", ".yml", ".json"],
    "min_image_width": 100,
    "min_image_height": 100,
    "max_images": 500,
    "document_cache": ".wiki-cache/document-cache.json",
},
```

- [ ] **Step 2: 验证配置加载**

```bash
cd "E:\Applications\pycharm\Python Projects\InterShip\XiaoLv\企业知识库"
python -c "from wiki_preprocessor.config import load_config; c = load_config(); print('document config:', c.get('document'))"
```

- [ ] **Step 3: Commit**

```bash
git add wiki_preprocessor/config.py
git commit -m "feat: 添加文档处理配置项
Co-Authored-By: Claude Opus 4.7 <noreply@anthropic.com>"
```

---

### Task 2: 创建 document_processor.py 核心模块

**Files:**
- Create: `wiki_preprocessor/document_processor.py`

- [ ] **Step 1: 实现 markitdown 文本提取函数**

```python
"""Document processing module for converting office documents to Markdown."""

import hashlib
import io
import logging
import re
import zipfile
from pathlib import Path
from typing import Optional

logger = logging.getLogger("wiki_preprocessor.document")

# 图片格式白名单（等效 Rust guess_mime_from_name）
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp"}
# OOXML ZIP 中图片路径前缀（等效 Rust is_media_path）
MEDIA_PREFIXES = ("ppt/media/", "word/media/", "xl/media/")


def extract_text_with_markitdown(file_path: str) -> str:
    """Use markitdown to extract text from document.

    Args:
        file_path: Path to document file

    Returns:
        Markdown text content
    """
    from markitdown import MarkItDown
    md = MarkItDown()
    try:
        result = md.convert(file_path)
        return result.text_content or ""
    except Exception as e:
        logger.error(f"markitdown conversion failed for {file_path}: {e}")
        return ""
```

- [ ] **Step 2: 实现 DOC 格式降级提取**

```python
def extract_text_from_doc(file_path: str) -> str:
    """Extract text from legacy .doc files using olefile.

    Args:
        file_path: Path to .doc file

    Returns:
        Plain text content
    """
    try:
        import olefile
    except ImportError:
        logger.warning("olefile not installed, cannot extract .doc text")
        return "[Document: .doc format - install olefile for text extraction]"

    try:
        ole = olefile.OleFileIO(file_path)
        # Try WordDocument stream
        if ole.exists("WordDocument"):
            # Try to extract text from the main stream
            streams = ole.listdir()
            text_parts = []
            for stream in streams:
                stream_name = "/".join(stream)
                if "1Table" in stream_name or "0Table" in stream_name:
                    continue
                try:
                    data = ole.openstream(stream).read()
                    # Try UTF-16LE decode (common for .doc)
                    try:
                        text = data.decode("utf-16le", errors="ignore")
                        # Filter to printable chars
                        cleaned = "".join(c for c in text if c.isprintable() or c in "\n\r\t")
                        if cleaned.strip():
                            text_parts.append(cleaned)
                    except Exception:
                        pass
                except Exception:
                    continue
            ole.close()
            if text_parts:
                combined = "\n".join(text_parts)
                return combined.strip() if combined.strip() else "[Document: no extractable text found in .doc file]"
        ole.close()
        return "[Document: no extractable text found in .doc file]"
    except Exception as e:
        logger.error(f"DOC extraction failed for {file_path}: {e}")
        return f"[Document: failed to extract text from .doc - {e}]"
```

- [ ] **Step 3: 实现 OOXML 嵌入图片提取（等效 Rust extract_and_save_office_images）**

```python
def extract_office_images(
    file_path: str,
    output_dir: Path,
    source_name: str,
    config: dict,
) -> list[Path]:
    """Extract embedded images from OOXML files (PPTX/DOCX/XLSX).

    Equivalent to Rust extract_and_save_office_images.

    Args:
        file_path: Path to OOXML file
        output_dir: Base output directory
        source_name: Source filename for media subdir
        config: Configuration dict with min/max image settings

    Returns:
        List of paths to extracted image files
    """
    doc_config = config.get("document", {})
    min_w = doc_config.get("min_image_width", 100)
    min_h = doc_config.get("min_image_height", 100)
    max_images = doc_config.get("max_images", 500)

    media_dir = output_dir / "media" / Path(source_name).stem
    media_dir.mkdir(parents=True, exist_ok=True)
    saved = []

    try:
        with zipfile.ZipFile(file_path, "r") as archive:
            # Collect media entries
            media_entries = [
                name for name in archive.namelist()
                if any(name.lower().startswith(p) for p in MEDIA_PREFIXES)
            ]

            idx = 0
            for entry_name in media_entries:
                ext = Path(entry_name).suffix.lower()
                if ext not in IMAGE_EXTS:
                    continue

                data = archive.read(entry_name)
                if len(data) == 0:
                    continue

                # Check image dimensions
                try:
                    from PIL import Image
                    img = Image.open(io.BytesIO(data))
                    w, h = img.size
                    if w < min_w or h < min_h:
                        continue
                except Exception:
                    continue

                idx += 1
                file_ext = ext if ext != ".jpeg" else ".jpg"
                img_path = media_dir / f"img-{idx}{file_ext}"
                img_path.write_bytes(data)
                saved.append(img_path)
                logger.info(f"Extracted image: {img_path.name}")

                if len(saved) >= max_images:
                    break

    except zipfile.BadZipFile:
        logger.warning(f"Not a valid ZIP/OOXML file: {file_path}")
    except Exception as e:
        logger.error(f"Office image extraction failed: {e}")

    return saved
```

- [ ] **Step 4: 实现 PDF 嵌入图片提取（等效 Rust extract_and_save_pdf_images）**

```python
def extract_pdf_images(
    file_path: str,
    output_dir: Path,
    source_name: str,
    config: dict,
) -> list[Path]:
    """Extract embedded images from PDF using PyMuPDF.

    Equivalent to Rust extract_and_save_pdf_images.

    Args:
        file_path: Path to PDF file
        output_dir: Base output directory
        source_name: Source filename for media subdir
        config: Configuration dict with min/max image settings

    Returns:
        List of paths to extracted image files
    """
    try:
        import fitz  # PyMuPDF
    except ImportError:
        logger.warning("PyMuPDF not installed, cannot extract PDF images")
        return []

    doc_config = config.get("document", {})
    min_w = doc_config.get("min_image_width", 100)
    min_h = doc_config.get("min_image_height", 100)
    max_images = doc_config.get("max_images", 500)

    media_dir = output_dir / "media" / Path(source_name).stem
    media_dir.mkdir(parents=True, exist_ok=True)
    saved = []

    try:
        doc = fitz.open(file_path)
        idx = 0
        for page_num in range(len(doc)):
            page = doc[page_num]
            image_list = page.get_images(full=True)
            for img_info in image_list:
                xref = img_info[0]
                try:
                    base_image = doc.extract_image(xref)
                    if not base_image:
                        continue
                    data = base_image.get("image")
                    width = base_image.get("width", 0)
                    height = base_image.get("height", 0)
                    if not data or width < min_w or height < min_h:
                        continue

                    idx += 1
                    img_ext = base_image.get("ext", "png")
                    img_path = media_dir / f"img-{idx}.{img_ext}"
                    img_path.write_bytes(data)
                    saved.append(img_path)
                    logger.info(f"Extracted PDF image: {img_path.name}")

                    if len(saved) >= max_images:
                        break
                except Exception as e:
                    logger.warning(f"Failed to extract PDF image xref={xref}: {e}")
            if len(saved) >= max_images:
                break
        doc.close()
    except Exception as e:
        logger.error(f"PDF image extraction failed: {e}")

    return saved
```

- [ ] **Step 5: 实现主处理函数**

```python
def process_document(
    file_path: str,
    output_dir: Path,
    config: dict,
) -> Optional[Path]:
    """Process a document file and generate Markdown.

    Args:
        file_path: Path to document file
        output_dir: Output directory (raw/sources/)
        config: Configuration dict

    Returns:
        Path to generated MD file, or None if failed
    """
    file_path = Path(file_path)
    ext = file_path.suffix.lower()
    output_dir.mkdir(parents=True, exist_ok=True)

    # Check cache
    from wiki_preprocessor import cache
    file_hash = cache.compute_hash(file_path)
    doc_cache_path = Path(config.get("document", {}).get("document_cache", ".wiki-cache/document-cache.json"))
    doc_cache = cache.IngestCache(doc_cache_path)
    cached_result = doc_cache.check(file_path.name, file_hash)
    if cached_result:
        cached_md = Path(cached_result[0])
        if cached_md.exists():
            logger.info(f"Cache hit for document: {file_path.name}")
            return cached_md

    # Step 1: Extract text
    if ext == ".doc":
        text = extract_text_from_doc(str(file_path))
    else:
        text = extract_text_with_markitdown(str(file_path))

    if not text or not text.strip():
        text = f"[Document: {file_path.name} — no text could be extracted]"

    # Step 2: Extract embedded images
    images = []
    if ext == ".pdf":
        images = extract_pdf_images(str(file_path), output_dir, file_path.name, config)
    elif ext in (".pptx", ".docx", ".xlsx"):
        images = extract_office_images(str(file_path), output_dir, file_path.name, config)

    # Step 3: Append image references to markdown
    if images:
        img_section = "\n\n## Embedded Images\n\n"
        for img in images:
            rel_path = f"media/{file_path.stem}/{img.name}"
            img_section += f"![{img.stem}](media/{file_path.stem}/{img.name})\n\n"
        text += img_section

    # Step 4: Write MD file
    md_path = output_dir / f"{file_path.stem}.doc.md"
    md_path.write_text(text, encoding="utf-8")
    logger.info(f"Document processed: {md_path.name}")

    # Save to cache
    doc_cache.save(file_path.name, file_hash, [str(md_path)])

    return md_path
```

- [ ] **Step 6: Commit**

```bash
git add wiki_preprocessor/document_processor.py
git commit -m "feat: 创建 document_processor.py 核心模块
Co-Authored-By: Claude Opus 4.7 <noreply@anthropic.com>"
```

---

### Task 3: 修改 dispatcher.py 文档处理分支

**Files:**
- Modify: `wiki_preprocessor/dispatcher.py`

- [ ] **Step 1: 修改 _handle_document 使用 document_processor**

将 dispatcher.py 中的 `_handle_document` 从简单复制改为调用 document_processor：

```python
from wiki_preprocessor import cache, image_handler, asr_transcribe, video_processor, document_processor

DEFAULT_DOCUMENT_EXTS = {
    ".pdf", ".doc", ".docx", ".pptx", ".xlsx", ".xls",
    ".odt", ".odp", ".ods", ".csv",
    ".html", ".htm", ".xml", ".yaml", ".yml", ".json",
    ".md", ".mdx", ".txt", ".rtf",
}


def _get_document_exts(config: dict) -> set:
    exts = config.get("document", {}).get("exts")
    if exts:
        return set(exts)
    return DEFAULT_DOCUMENT_EXTS


def dispatch_file(file_path: Path, output_dir: Path, config: dict) -> Path | None:
    """Route a file to the appropriate handler."""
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


def _handle_document(file_path: Path, output_dir: Path, config: dict) -> Path | None:
    """Document → markitdown + image extraction → .md"""
    logger.info(f"Processing document: {file_path.name}")
    result = document_processor.process_document(str(file_path), output_dir, config)
    if result:
        logger.info(f"Document processed: {result.name}")
    else:
        logger.error(f"Document processing failed: {file_path.name}")
    return result
```

- [ ] **Step 2: Verify import**

```bash
cd "E:\Applications\pycharm\Python Projects\InterShip\XiaoLv\企业知识库"
python -c "from wiki_preprocessor.dispatcher import DEFAULT_DOCUMENT_EXTS; print('document exts:', len(DEFAULT_DOCUMENT_EXTS), 'types')"
```

- [ ] **Step 3: Commit**

```bash
git add wiki_preprocessor/dispatcher.py
git commit -m "feat: 修改 dispatcher 文档处理使用 document_processor
Co-Authored-By: Claude Opus 4.7 <noreply@anthropic.com>"
```

---

### Task 4: 添加单元测试

**Files:**
- Create: `tests/test_document_processor.py`

- [ ] **Step 1: 创建测试文件**

```python
"""Tests for document_processor module."""

import tempfile
from pathlib import Path

from wiki_preprocessor import document_processor


def test_extract_text_from_nonexistent():
    """Test markitdown with non-existent file returns empty."""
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
```

- [ ] **Step 2: Run tests**

```bash
cd "E:\Applications\pycharm\Python Projects\InterShip\XiaoLv\企业知识库"
python -m pytest tests/test_document_processor.py -v
```

- [ ] **Step 3: Commit**

```bash
git add tests/test_document_processor.py
git commit -m "test: 添加 document_processor 单元测试
Co-Authored-By: Claude Opus 4.7 <noreply@anthropic.com>"
```

---

### Task 5: 集成测试 - 处理 tmp 目录中所有文档

**Files:** 无文件修改，仅运行验证

- [ ] **Step 1: 处理所有测试文档**

```bash
cd "E:\Applications\pycharm\Python Projects\InterShip\XiaoLv\企业知识库"
python -c "
from pathlib import Path
from wiki_preprocessor.config import load_config
from wiki_preprocessor.document_processor import process_document

config = load_config()

test_files = [
    'tmp/Ashy_LSTM-ATTENTION.pdf',
    'tmp/RAW_基于深度学习的股价预测.pptx',
    'tmp/任务分解表-2026-1-鹰至-清艺-55000.xlsx',
    'tmp/常子安毕业实习报告.doc',
]

output_dir = Path('raw/sources')
output_dir.mkdir(parents=True, exist_ok=True)

for f in test_files:
    p = Path(f)
    if not p.exists():
        print(f'SKIP: {f} not found')
        continue
    print(f'Processing: {p.name}...')
    result = process_document(str(p), output_dir, config)
    if result:
        print(f'  SUCCESS: {result} ({result.stat().st_size} bytes)')
    else:
        print(f'  FAILED')
"
```

Expected: 4 个文档生成对应的 `.doc.md` 文件

- [ ] **Step 2: 验证输出内容**

```bash
ls -la raw/sources/*.doc.md
head -20 raw/sources/Ashy_LSTM-ATTENTION.doc.md
head -20 raw/sources/RAW_基于深度学习的股价预测.doc.md
head -20 raw/sources/任务分解表-2026-1-鹰至-清艺-55000.doc.md
head -20 raw/sources/常子安毕业实习报告.doc.md
```

Expected: 每个文件包含有效的 Markdown 文本内容

- [ ] **Step 3: 验证图片提取**

```bash
ls -la raw/sources/media/
```

Expected: PDF 和 PPTX 文档的嵌入图片已提取

---

## Self-Review

**1. Spec coverage:**
- ✅ markitdown 文本提取 → Task 2, Step 1
- ✅ DOC 降级处理 → Task 2, Step 2
- ✅ OOXML 图片提取 → Task 2, Step 3
- ✅ PDF 图片提取 → Task 2, Step 4
- ✅ 主处理函数 → Task 2, Step 5
- ✅ dispatcher 集成 → Task 3
- ✅ 缓存策略 → Task 2, Step 5 (复用 cache.py)
- ✅ 错误处理 → 各函数均有 fallback

**2. Placeholder scan:**
- ✅ 无 TBD/TODO
- ✅ 所有代码完整

**3. Type consistency:**
- ✅ `process_document` 返回 `Optional[Path]`
- ✅ `extract_office_images` 返回 `list[Path]`
- ✅ `extract_pdf_images` 返回 `list[Path]`
- ✅ `extract_text_with_markitdown` 返回 `str`
