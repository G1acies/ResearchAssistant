import hashlib
import html
import math
import re
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

import pymupdf
import pymupdf4llm

from ra_api.parsers.schema import (
    Block,
    BlockType,
    PageInfo,
    ParseDocument,
    ParserInfo,
    Section,
    SourceInfo,
)

IMAGE_MARKDOWN = re.compile(r"!\[[^\]]*\]\([^)]*\)")
PICTURE_TEXT_BLOCK = re.compile(
    r"<!--\s*Start of picture text\s*-->.*?<!--\s*End of picture text\s*-->",
    re.IGNORECASE | re.DOTALL,
)
PICTURE_TEXT_MARKER = re.compile(
    r"<!--\s*(?:Start|End) of picture text\s*-->", re.IGNORECASE
)
HEADING_MARKDOWN = re.compile(r"^(#{1,6})\s+")
HTML_BREAK = re.compile(r"<br\s*/?>", re.IGNORECASE)
HTML_TAG = re.compile(
    r"</?(?:sup|sub|span|strong|em|i|b|p|div)\b[^>]*>", re.IGNORECASE
)
REFERENCE_HEADING = re.compile(
    r"^(references?|bibliography|reference list|参考文献)\b", re.IGNORECASE
)
AFFILIATION_WORDS = re.compile(
    r"universit|institut|department|laborator|\blab\b|academy|school|college|"
    r"faculty|research center|corresponding author|@|affiliation|"
    r"大学|学院|研究所|实验室|中国科学院",
    re.IGNORECASE,
)
SENTENCE_PUNCTUATION = re.compile(r"[。！？]")
NAME_PATTERN = re.compile(r"[A-Z][A-Za-z.'-]+(?:\s+[A-Z][A-Za-z.'-]+){1,3}")
CJK_NAME_PATTERN = re.compile(r"[一-鿿]{2,4}")
MATH_SYMBOLS = set("=∑∫√±×÷≈≠≤≥∈∉⊂⊃∪∩→←↔∞∂∇αβγδθλμρστφχψωΔΩ")
SKIP_BODY_TYPES = {"header", "footer", "author", "affiliation", "formula"}
DOI_PATTERN = re.compile(r"\b10\.\d{4,9}/[-._;()/:A-Z0-9]+\b", re.IGNORECASE)
ARXIV_PATTERN = re.compile(r"arXiv:\s*(\d{4}\.\d{4,5})(?:v\d+)?", re.IGNORECASE)
YEAR_PATTERN = re.compile(r"^D:(\d{4})")
PAGE_NUMBER_PATTERN = re.compile(r"^(\d{1,4}|[ivxlcdm]{1,8})$", re.IGNORECASE)


class ParseError(RuntimeError):
    pass


def parse_pdf(
    pdf_path: Path,
    *,
    max_pages: int,
    use_layout: bool = True,
    engine_name: str = "pymupdf4llm",
) -> ParseDocument:
    started = time.perf_counter()

    with pymupdf.open(pdf_path) as document:
        if document.needs_pass:
            raise ParseError("PDF 已加密，暂不支持解析")
        if document.page_count == 0:
            raise ParseError("PDF 没有页面")
        if document.page_count > max_pages:
            raise ParseError(
                f"PDF 超过 {max_pages} 页限制（当前 {document.page_count} 页）"
            )

        pages: list[PageInfo] = []
        page_texts: list[str] = []
        for index in range(document.page_count):
            page = document[index]
            try:
                label = page.get_label() or str(index + 1)
            except Exception:
                label = str(index + 1)
            pages.append(
                PageInfo(
                    index=index + 1,
                    label=label,
                    width=float(page.rect.width),
                    height=float(page.rect.height),
                    text_length=0,
                )
            )
            page_texts.append("")

        try:
            chunks = pymupdf4llm.to_markdown(
                document,
                page_chunks=True,
                write_images=False,
                use_layout=use_layout,
            )
        except Exception as exc:  # pragma: no cover - engine-specific failures
            raise ParseError(f"PDF 解析失败：{exc}") from exc

        if isinstance(chunks, str):
            chunks = [
                {"text": chunks, "page_boxes": [], "metadata": {"page_number": 1}}
            ]

        chunks_by_page: dict[int, dict[str, Any]] = {}
        for position, chunk in enumerate(chunks, start=1):
            if not isinstance(chunk, dict):
                continue
            metadata = chunk.get("metadata") or {}
            page_number = metadata.get("page_number") or position
            try:
                page_number = int(page_number)
            except (TypeError, ValueError):
                page_number = position
            chunks_by_page[page_number] = chunk

        blocks: list[Block] = []
        for page in pages:
            chunk = chunks_by_page.get(page.index) or {}
            text = str(chunk.get("text") or "")
            boxes = chunk.get("page_boxes") or []
            page_texts[page.index - 1] = text
            page.text_length = len(text.strip())
            page_blocks = _blocks_from_page(text, boxes, page.index)
            if page.text_length < 50:
                page.warnings.append("文本很少，可能是扫描页（未启用 OCR）")
            blocks.extend(page_blocks)

        if not blocks or sum(page.text_length for page in pages) < 50:
            raise ParseError("未能提取到文本，可能是扫描件（当前未启用 OCR）")

        _mark_running_headers(blocks, pages)
        detected_authors = _mark_front_matter(blocks, pages)
        _assign_block_ids(blocks)
        sections = _build_sections(blocks, pages)

        body_blocks = [
            block for block in blocks if block.type not in SKIP_BODY_TYPES
        ]
        if not body_blocks:
            raise ParseError("未提取到正文文本（可能只有图形、公式或扫描页）")

        document_warnings = [
            f"第 {page.index} 页{page.warnings[0]}"
            for page in pages
            if page.warnings
        ]
        if all(page.text_length < 50 for page in pages):
            document_warnings.append("整篇文档可能是扫描件；当前未启用 OCR")
        formula_count = sum(1 for block in blocks if block.type == "formula")
        if formula_count:
            document_warnings.append(
                f"已过滤 {formula_count} 个公式或公式密集段落（当前版本不解析公式）"
            )

        metadata = document.metadata or {}
        first_page_text = page_texts[0] if page_texts else ""
        doi_match = DOI_PATTERN.search(first_page_text)
        arxiv_match = ARXIV_PATTERN.search(first_page_text)
        created = str(metadata.get("creationDate") or "")
        modified = str(metadata.get("modDate") or "")
        year_match = YEAR_PATTERN.match(created) or YEAR_PATTERN.match(modified)

        metadata_authors = _split_authors(metadata.get("author"))
        source = SourceInfo(
            pdf_sha256=_file_sha256(pdf_path),
            page_count=document.page_count,
            title=_clean_text(metadata.get("title")) or None,
            authors=metadata_authors or detected_authors,
            year=int(year_match.group(1)) if year_match else None,
            doi=doi_match.group(0).rstrip(".,;") if doi_match else None,
            arxiv_id=arxiv_match.group(1) if arxiv_match else None,
        )

    duration_ms = int((time.perf_counter() - started) * 1000)
    parsed = ParseDocument(
        parser=ParserInfo(
            name=engine_name,
            version=getattr(pymupdf4llm, "__version__", "unknown"),
            options={
                "use_layout": use_layout,
                "write_images": False,
                "filter_picture_text": True,
                "filter_front_matter": True,
                "filter_formula": True,
                "pymupdf_version": getattr(pymupdf, "__version__", "unknown"),
            },
            duration_ms=duration_ms,
        ),
        source=source,
        pages=pages,
        blocks=blocks,
        sections=sections,
        warnings=document_warnings,
    )
    return parsed


def render_markdown(document: ParseDocument) -> str:
    blocks_by_page: dict[int, list[Block]] = defaultdict(list)
    for block in document.blocks:
        if block.type in SKIP_BODY_TYPES:
            continue
        blocks_by_page[block.page_start].append(block)

    parts: list[str] = []
    for page in document.pages:
        parts.append(f"<!-- page: {page.index} -->")
        parts.extend(block.markdown for block in blocks_by_page.get(page.index, []))
    return "\n\n".join(parts).strip() + "\n"


def _blocks_from_page(text: str, boxes: list[Any], page_index: int) -> list[Block]:
    if not boxes:
        return _blocks_from_markdown(text, page_index)

    ordered = [
        box
        for box in boxes
        if isinstance(box, dict)
        and isinstance(box.get("pos"), (list, tuple))
        and len(box.get("pos") or []) >= 2
    ]
    ordered.sort(key=lambda box: _safe_int((box.get("pos") or [0])[0]))

    picture_rects = [
        rect
        for box in ordered
        if (rect := _bbox_rect(box.get("bbox"))) is not None
        and _is_picture_class(str(box.get("class") or ""))
    ]

    blocks: list[Block] = []
    cursor = 0
    for box in ordered:
        position = box.get("pos") or [0, 0]
        start = max(0, min(_safe_int(position[0]), len(text)))
        end = max(start, min(_safe_int(position[1]), len(text)))
        if start > cursor:
            _append_block(blocks, text[cursor:start], "text", None, page_index)
        _append_block(
            blocks,
            text[start:end],
            str(box.get("class") or "text"),
            box.get("bbox"),
            page_index,
        )
        cursor = max(cursor, end)
    if cursor < len(text):
        _append_block(blocks, text[cursor:], "text", None, page_index)

    if not blocks:
        return _blocks_from_markdown(text, page_index)

    if picture_rects:
        # Drop stray labels that layout analysis left outside the picture block
        # but still inside the figure bounds. Captions are deliberately kept.
        blocks = [
            block
            for block in blocks
            if block.type == "caption" or not _inside_picture(block.bbox, picture_rects)
        ]
    return blocks


def _blocks_from_markdown(text: str, page_index: int) -> list[Block]:
    blocks: list[Block] = []
    for segment in re.split(r"\n\s*\n", text):
        _append_block(blocks, segment, "text", None, page_index)
    return blocks


def _append_block(
    blocks: list[Block],
    segment: str,
    css_class: str,
    bbox: Any,
    page_index: int,
) -> None:
    markdown = segment.strip()
    if not markdown:
        return

    normalized_class = css_class.lower()

    # Figure interiors are text objects too. The user has explicitly disabled
    # image/figure content, so keep captions and body text but drop figure labels.
    if _is_picture_class(normalized_class):
        return

    raw_markdown = PICTURE_TEXT_BLOCK.sub("", markdown)
    raw_markdown = PICTURE_TEXT_MARKER.sub("", raw_markdown)
    raw_markdown = IMAGE_MARKDOWN.sub("", raw_markdown).strip()
    if not raw_markdown:
        return

    markdown = _strip_html(raw_markdown)
    if not markdown:
        return

    heading_match = HEADING_MARKDOWN.match(markdown)
    block_type: BlockType = "paragraph"
    level: int | None = None

    if "formula" in normalized_class or "equation" in normalized_class:
        block_type = "formula"
    elif "section-header" in normalized_class or normalized_class in {"title", "heading"}:
        block_type = "heading"
        level = len(heading_match.group(1)) if heading_match else 2
        if normalized_class == "title":
            level = 1
    elif "list" in normalized_class:
        block_type = "list"
    elif "table" in normalized_class:
        block_type = "table"
    elif "caption" in normalized_class:
        block_type = "caption"
    elif heading_match:
        block_type = "heading"
        level = len(heading_match.group(1))

    if block_type in ("paragraph", "other") and _looks_like_formula(raw_markdown):
        block_type = "formula"

    text_value = markdown
    if block_type == "heading":
        text_value = HEADING_MARKDOWN.sub("", markdown).strip()

    block_bbox = None
    if isinstance(bbox, (list, tuple)) and len(bbox) == 4:
        try:
            block_bbox = [float(value) for value in bbox]
        except (TypeError, ValueError):
            block_bbox = None

    blocks.append(
        Block(
            id="",
            type=block_type,
            level=level,
            text=text_value,
            markdown=markdown,
            page_start=page_index,
            page_end=page_index,
            bbox=block_bbox,
            ord=0,
        )
    )


def _strip_html(value: str) -> str:
    value = HTML_BREAK.sub(" ", value)
    value = HTML_TAG.sub("", value)
    value = html.unescape(value)
    value = re.sub(r"[ \t]+", " ", value)
    value = re.sub(r"\n{3,}", "\n\n", value)
    return value.strip()


def _looks_like_formula(value: str) -> bool:
    sup = len(re.findall(r"<sup\b", value, re.IGNORECASE))
    sub = len(re.findall(r"<sub\b", value, re.IGNORECASE))
    braces = value.count("{") + value.count("}")
    equals = value.count("=")
    symbols = sum(1 for character in value if character in MATH_SYMBOLS)
    score = 0
    if sup >= 2:
        score += 2
    if sup >= 5:
        score += 1
    if sub >= 1:
        score += 1
    if braces >= 2:
        score += 2
    if equals >= 2:
        score += 1
    if braces >= 2 and equals >= 2:
        score += 1
    if re.search(r"=\s*\{", value):
        score += 1
    if symbols >= 2:
        score += 1
    if re.search(r"\$[^$]+\$|\\\(|\\\[", value):
        score += 2

    if (
        len(value) < 250
        and len(re.findall(r"[A-Za-z]{3,}", value)) < 20
        and re.search(r"[=≈≤≥∈∑∫√^_]", value)
        and not re.search(r"[。！？]|\.\s", value)
    ):
        return True
    return score >= 4


def _mark_front_matter(blocks: list[Block], pages: list[PageInfo]) -> list[str]:
    if not pages:
        return []

    first_page = pages[0]
    detected: list[str] = []
    for block in blocks:
        if block.page_start != 1 or block.bbox is None:
            continue
        if block.type not in ("paragraph", "list", "other"):
            continue
        if block.bbox[1] > first_page.height * 0.55:
            continue
        text = block.text.strip()
        if len(text) < 3 or len(text) > 1200:
            continue

        names = _extract_author_names(text)
        if (
            len(names) >= 2
            and len(text) <= 600
            and not _has_sentence(text)
            and _is_name_only_line(text, names)
        ):
            block.type = "author"
            detected.extend(names)
            continue
        if _looks_like_affiliation(text):
            block.type = "affiliation"

    return _dedupe(detected)


def _extract_author_names(value: str) -> list[str]:
    text = _strip_html(value)
    text = re.sub(
        r"\b(?:corresponding author|equal contribution)\b.*",
        " ",
        text,
        flags=re.IGNORECASE,
    )
    text = re.sub(r"\S+@\S+", " ", text)
    text = re.sub(r"[\d\*†‡§¶]+", " ", text)
    parts = re.split(r",|;|\band\b", text, flags=re.IGNORECASE)

    names: list[str] = []
    for part in parts:
        candidate = AFFILIATION_WORDS.split(part, maxsplit=1)[0].strip(" .-")
        if not candidate:
            continue
        if NAME_PATTERN.fullmatch(candidate) or CJK_NAME_PATTERN.fullmatch(candidate):
            names.append(candidate)
    return _dedupe(names)[:30]


def _is_name_only_line(value: str, names: list[str]) -> bool:
    main_text = AFFILIATION_WORDS.split(value, maxsplit=1)[0]
    residual = main_text
    for name in names:
        residual = residual.replace(name, " ")
    residual = re.sub(r"[\d\s,;:*†‡§¶&.\-–—]+", "", residual)
    return len(residual) <= 3


def _looks_like_affiliation(value: str) -> bool:
    return bool(AFFILIATION_WORDS.search(value))


def _has_sentence(value: str) -> bool:
    if SENTENCE_PUNCTUATION.search(value):
        return True
    return len(value) > 150 and value.count(".") >= 2


def _dedupe(values: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        key = value.casefold()
        if key in seen:
            continue
        seen.add(key)
        result.append(value)
    return result


def _mark_running_headers(blocks: list[Block], pages: list[PageInfo]) -> None:
    if len(pages) < 3:
        return

    heights = {page.index: max(page.height, 1.0) for page in pages}
    threshold = max(3, math.ceil(len(pages) * 0.5))
    candidates: dict[str, set[int]] = defaultdict(set)

    for block in blocks:
        if not block.bbox or len(block.text.strip()) > 120:
            continue
        height = heights.get(block.page_start, 1.0)
        top = block.bbox[1] / height < 0.12
        bottom = block.bbox[3] / height > 0.90
        if not (top or bottom):
            continue
        normalized = _normalize_header_text(block.text)
        if 3 <= len(normalized) <= 120:
            candidates[normalized].add(block.page_start)

    repeated = {text for text, page_set in candidates.items() if len(page_set) >= threshold}

    for block in blocks:
        if not block.bbox:
            continue
        height = heights.get(block.page_start, 1.0)
        top = block.bbox[1] / height < 0.12
        bottom = block.bbox[3] / height > 0.90
        if not (top or bottom):
            continue
        normalized = _normalize_header_text(block.text)
        if normalized in repeated:
            block.type = "header" if top else "footer"
        elif bottom and PAGE_NUMBER_PATTERN.match(normalized):
            block.type = "footer"


def _assign_block_ids(blocks: list[Block]) -> None:
    for index, block in enumerate(blocks):
        block.id = f"b{index + 1:05d}"
        block.ord = index


def _build_sections(blocks: list[Block], pages: list[PageInfo]) -> list[Section]:
    sections: list[Section] = []
    stack: list[Section] = []

    for block in blocks:
        if block.type in SKIP_BODY_TYPES:
            block.section_path = [section.title for section in stack]
            continue

        if block.type == "heading":
            level = block.level or 2
            while stack and stack[-1].level >= level:
                stack.pop()
            title = block.text.strip() or "未命名章节"
            normalized_title = re.sub(r"^[\d.\s*_`]+", "", title.lower()).strip()
            kind = (
                "references"
                if REFERENCE_HEADING.match(normalized_title)
                else "body"
            )
            section = Section(
                id=f"s{len(sections) + 1:04d}",
                title=title,
                level=level,
                page_start=block.page_start,
                page_end=block.page_end,
                kind=kind,
                block_ids=[block.id],
            )
            sections.append(section)
            stack.append(section)
            block.section_path = [item.title for item in stack]
            continue

        block.section_path = [item.title for item in stack]
        if stack and any(item.kind == "references" for item in stack):
            if block.type in ("paragraph", "list", "table", "caption", "other"):
                block.type = "reference"

        for section in stack:
            section.block_ids.append(block.id)
            section.page_end = max(section.page_end, block.page_end)

    return sections


def _split_authors(value: Any) -> list[str]:
    if not value:
        return []
    text = str(value).strip()
    if not text:
        return []
    parts = re.split(r"\s*(?:;|\||\band\b)\s*", text, flags=re.IGNORECASE)
    if len(parts) == 1:
        parts = [part.strip() for part in text.split(",")]
    return [part.strip() for part in parts if part.strip()][:100]


def _clean_text(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def _is_picture_class(value: str) -> bool:
    normalized = value.lower()
    return "caption" not in normalized and any(
        token in normalized for token in ("picture", "image", "figure")
    )


def _bbox_rect(value: Any) -> tuple[float, float, float, float] | None:
    if not isinstance(value, (list, tuple)) or len(value) != 4:
        return None
    try:
        return (float(value[0]), float(value[1]), float(value[2]), float(value[3]))
    except (TypeError, ValueError):
        return None


def _inside_picture(
    bbox: list[float] | None,
    picture_rects: list[tuple[float, float, float, float]],
) -> bool:
    if not bbox or len(bbox) != 4:
        return False
    center_x = (bbox[0] + bbox[2]) / 2
    center_y = (bbox[1] + bbox[3]) / 2
    return any(
        x0 <= center_x <= x1 and y0 <= center_y <= y1
        for x0, y0, x1, y1 in picture_rects
    )


def _normalize_header_text(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip().lower()


def _safe_int(value: Any) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()
