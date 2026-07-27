---
name: document-processing-design
description: 文档处理功能设计 - PDF/DOCX/DOC/PPTX/XLSX 转 Markdown
created: 2026-06-11
status: approved
---

# 文档处理功能设计

## 背景

原版 llm_wiki 的 Rust `fs.rs` + `extract_images.rs` 负责将 PDF/DOCX/DOC/PPTX/XLSX 等文档转为 Markdown 文本并提取嵌入图片。当前系统的 Python dispatcher 仅复制文件，无文本提取和图片提取能力。

## 方案

以 markitdown（微软出品）为主方案处理文档文本提取，辅以手写代码处理 DOC 格式和嵌入图片提取。

## 架构

```
wiki_preprocessor/
├── document_processor.py   ← 新增：文档处理模块
├── dispatcher.py           ← 扩展：文档类型路由
└── config.py               ← 扩展：文档处理配置
```

## 处理流程

### 文本提取（markitdown）

```
输入文档 (.pdf/.docx/.pptx/.xlsx/.xls/.csv/.html/.htm/.xml/.yaml/.yml/.json)
    │
    ├─→ markitdown.convert() → Markdown 文本
    │
    └─→ 保存为 .md 文件到 raw/sources/
```

### DOC 特殊处理

markitdown 不支持 .doc 格式。使用 olefile 提取纯文本作为降级方案。

### 嵌入图片提取（等效 Rust extract_images.rs）

从 OOXML ZIP 文件中提取嵌入图片：

```
输入文档 (.pptx/.docx/.xlsx)
    │
    ├─→ ZIP 解压，扫描 ppt/media/*、word/media/*、xl/media/*
    │
    ├─→ 过滤：最小尺寸 100×100，最大数量 500
    │
    ├─→ 保存到 output_dir/media/<filename>/
    │
    └─→ 在 Markdown 中追加图片引用 ![img](media/<filename>/img-N.png)
```

PDF 图片提取使用 PyMuPDF：

```
PDF 文件
    │
    ├─→ PyMuPDF 遍历每页的嵌入图片对象
    │
    ├─→ 过滤：最小尺寸 100×100
    │
    ├─→ 保存为 PNG 到 output_dir/media/<filename>/
    │
    └─→ 在 Markdown 中追加图片引用
```

## 支持格式

| 格式 | 文本提取 | 图片提取 |
|------|---------|---------|
| .pdf | markitdown / PyMuPDF | PyMuPDF 提取嵌入图片 |
| .docx | markitdown | ZIP 提取 word/media/ |
| .doc | olefile 纯文本 | 不支持 |
| .pptx | markitdown | ZIP 提取 ppt/media/ |
| .xlsx | markitdown | 不适用 |
| .xls | markitdown | 不适用 |
| .csv | markitdown | 不适用 |
| .html/.htm | markitdown | 不适用 |
| .xml | markitdown | 不适用 |
| .yaml/.yml | markitdown | 不适用 |
| .json | markitdown | 不适用 |

## 模块接口

### document_processor.py

```python
def process_document(
    file_path: str,
    output_dir: Path,
    config: dict,
) -> Path:
    """处理文档，生成 Markdown 文件。"""

def extract_text_with_markitdown(file_path: str) -> str:
    """使用 markitdown 提取文档文本。"""

def extract_text_from_doc(file_path: str) -> str:
    """使用 olefile 提取 .doc 纯文本（降级方案）。"""

def extract_embedded_images(
    file_path: str,
    output_dir: Path,
    source_name: str,
) -> list[Path]:
    """从 OOXML ZIP 或 PDF 中提取嵌入图片。"""
```

### dispatcher.py 扩展

```python
DEFAULT_DOCUMENT_EXTS = {
    ".pdf", ".doc", ".docx", ".pptx", ".xlsx", ".xls",
    ".odt", ".odp", ".ods", ".csv",
    ".html", ".htm", ".xml", ".yaml", ".yml", ".json",
}

def _handle_document(file_path: Path, output_dir: Path, config: dict) -> Path:
    """Document → markitdown + image extraction → .md"""
```

## 图片过滤规则（等效 Rust ExtractOptions）

- 最小宽度：100px
- 最小高度：100px
- 最大图片数：500
- 支持格式：PNG、JPEG、GIF、WebP、BMP

## 缓存策略

复用现有 `cache.py` 的 `IngestCache`：
- 基于文件 SHA-256 哈希
- 增量处理：已处理文档跳过

## 错误处理

| 异常情况 | 处理策略 |
|---------|---------|
| markitdown 转换失败 | 降级为纯文本读取或标记失败 |
| .doc 提取失败 | 生成占位 Markdown |
| 图片提取失败 | 仅保留文本，跳过图片 |
| 图片解码失败 | 跳过该图片 |
