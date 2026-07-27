"""Document processing module for converting office documents to Markdown."""

import hashlib
import io
import logging
import re
import zipfile
from pathlib import Path
from typing import Optional

logger = logging.getLogger("wiki_preprocessor.document")

# Image extension whitelist (equivalent to Rust guess_mime_from_name)
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp"}
# OOXML ZIP image path prefixes (equivalent to Rust is_media_path)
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


def _extract_doc_via_antiword(file_path: str) -> Optional[str]:
    """Extract .doc text using the antiword command-line tool.

    antiword is a lightweight, fast reader for Word binary files that correctly
    parses the FIB, piece table, and character encoding.
    """
    import subprocess
    try:
        result = subprocess.run(
            ["antiword", "-m", "UTF-8", file_path],
            capture_output=True,
            timeout=30,
        )
        if result.returncode == 0 and result.stdout:
            text = result.stdout.decode("utf-8", errors="replace").strip()
            if text:
                return text
    except FileNotFoundError:
        logger.debug("antiword not found on PATH")
    except Exception as e:
        logger.debug(f"antiword extraction failed: {e}")
    return None


def _extract_doc_via_win32com(file_path: str) -> Optional[str]:
    """Extract .doc text using Word COM automation (Windows only).

    Requires Microsoft Word to be installed. Slow but produces the most
    faithful text output.
    """
    import os
    try:
        import win32com.client
    except ImportError:
        return None

    word = None
    doc = None
    try:
        word = win32com.client.Dispatch("Word.Application")
        word.Visible = False
        abs_path = os.path.abspath(file_path)
        doc = word.Documents.Open(abs_path)
        text = doc.Content.Text
        if text and text.strip():
            return text.strip()
    except Exception as e:
        logger.debug(f"win32com extraction failed: {e}")
    finally:
        try:
            if doc:
                doc.Close(False)
        except Exception:
            pass
        try:
            if word:
                word.Quit()
        except Exception:
            pass
    return None


def _extract_doc_via_olefile(file_path: str) -> Optional[str]:
    """Extract .doc text by scanning the WordDocument stream for readable content.

    This is a fallback that works when neither antiword nor win32com is available.
    It locates the text region within the WordDocument binary stream by scanning
    for runs of valid Unicode characters after the FIB header.
    """
    try:
        import olefile
    except ImportError:
        return None

    try:
        ole = olefile.OleFileIO(file_path)
        if not ole.exists("WordDocument"):
            ole.close()
            return None

        word_doc = ole.openstream("WordDocument").read()
        ole.close()

        import struct

        # Verify this is a valid .doc (magic 0xA5EC)
        magic = struct.unpack_from("<H", word_doc, 0)[0]
        if magic != 0xA5EC:
            return None

        # The WordDocument stream stores text as UTF-16LE in the "complex" format.
        # The text body starts after the FIB header. A reliable heuristic is to
        # decode the entire stream as UTF-16LE and extract the longest contiguous
        # run of printable characters (Chinese, ASCII, punctuation).
        raw = word_doc.decode("utf-16-le", errors="replace")

        # Split on the Unicode replacement character and non-printable runs to
        # find the main text block (the document body is usually the largest
        # contiguous printable segment).
        segments: list[tuple[str, int]] = []
        current: list[str] = []
        current_start = 0
        for i, ch in enumerate(raw):
            if ch == "\ufffd" or (ord(ch) < 0x20 and ch not in "\n\r\t"):
                if len(current) >= 20:
                    text = "".join(current)
                    printable_ratio = sum(
                        1 for c in text if c.isprintable() or c in "\n\r\t"
                    ) / len(text)
                    if printable_ratio > 0.7:
                        segments.append((text, current_start))
                current = []
                current_start = i + 1
            else:
                current.append(ch)

        # Don't forget the last segment
        if len(current) >= 20:
            text = "".join(current)
            printable_ratio = sum(
                1 for c in text if c.isprintable() or c in "\n\r\t"
            ) / len(text)
            if printable_ratio > 0.7:
                segments.append((text, current_start))

        if not segments:
            return None

        # Sort by length (longest first) and take the largest text block,
        # but prefer segments that appear later in the stream (past the FIB header)
        # by filtering to only segments starting after offset ~200 chars (FIB)
        late_segments = [s for s in segments if s[1] > 100]
        candidates = late_segments if late_segments else segments
        candidates.sort(key=lambda s: len(s[0]), reverse=True)
        best = candidates[0][0]

        # Clean up: remove excessive whitespace while preserving structure
        lines = best.split("\r")
        cleaned_lines = []
        for line in lines:
            cleaned = line.rstrip()
            if cleaned:
                cleaned_lines.append(cleaned)
        return "\n".join(cleaned_lines)

    except Exception as e:
        logger.debug(f"olefile fallback extraction failed: {e}")
        return None


def extract_text_from_doc(file_path: str) -> str:
    """Extract text from legacy .doc (Word Binary Format) files.

    Uses a fallback chain of extraction methods:
    1. antiword (fast, reliable, cross-platform CLI tool)
    2. win32com (Windows COM automation via MS Word)
    3. olefile heuristic (pure-Python fallback scanning the binary stream)

    Args:
        file_path: Path to .doc file

    Returns:
        Plain text content
    """
    # Strategy 1: antiword
    text = _extract_doc_via_antiword(file_path)
    if text:
        logger.info(f"Extracted .doc text via antiword ({len(text)} chars)")
        return text

    # Strategy 2: win32com
    text = _extract_doc_via_win32com(file_path)
    if text:
        logger.info(f"Extracted .doc text via win32com ({len(text)} chars)")
        return text

    # Strategy 3: olefile heuristic
    text = _extract_doc_via_olefile(file_path)
    if text:
        logger.info(f"Extracted .doc text via olefile heuristic ({len(text)} chars)")
        return text

    return "[Document: no extractable text found in .doc file]"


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
            img_section += f"![{img.stem}](media/{file_path.stem}/{img.name})\n\n"
        text += img_section

    # Step 4: Write MD file
    md_path = output_dir / f"{file_path.stem}.md"
    md_path.write_text(text, encoding="utf-8")
    logger.info(f"Document processed: {md_path.name}")

    # Save to cache
    doc_cache.save(file_path.name, file_hash, [str(md_path)])

    return md_path
