import re
from dataclasses import dataclass, field
from typing import Any

CJK_PATTERN = re.compile(r"[一-鿿]")
SENTENCE_SPLIT = re.compile(r"(?<=[。！？.!?])\s+")
REFERENCE_SECTION = re.compile(
    r"^(references?|bibliography|reference list|参考文献)\b", re.IGNORECASE
)
BODY_BLOCK_TYPES = {"heading", "paragraph", "list", "table", "caption"}


@dataclass(slots=True)
class ChunkDraft:
    kind: str
    text: str
    token_count: int
    page_start: int
    page_end: int
    section_path: list[str]
    block_ids: list[str]
    ord: int
    parent_index: int | None = None


@dataclass(slots=True)
class TextUnit:
    text: str
    token_count: int
    page_start: int
    page_end: int
    section_path: list[str]
    block_ids: list[str] = field(default_factory=list)


def estimate_tokens(text: str) -> int:
    if not text.strip():
        return 0
    cjk = len(CJK_PATTERN.findall(text))
    non_cjk = len(text) - cjk
    return max(1, cjk + non_cjk // 4)


def build_chunks(
    document: dict[str, Any],
    *,
    child_tokens: int = 400,
    parent_tokens: int = 1200,
    overlap_tokens: int = 60,
) -> list[ChunkDraft]:
    blocks = document.get("blocks") or []
    units: list[TextUnit] = []

    for block in blocks:
        if not isinstance(block, dict) or block.get("type") not in BODY_BLOCK_TYPES:
            continue
        text = str(block.get("text") or "").strip()
        if not text:
            continue
        page_start = _int(block.get("page_start"), 1)
        page_end = max(page_start, _int(block.get("page_end"), page_start))
        section_path = [
            _clean_section_title(str(item))
            for item in (block.get("section_path") or [])
            if str(item).strip()
        ]
        if _is_reference_section(section_path):
            continue
        block_id = str(block.get("id") or "")
        pieces = _split_text(text, child_tokens)
        for piece in pieces:
            unit = TextUnit(
                text=piece,
                token_count=estimate_tokens(piece),
                page_start=page_start,
                page_end=page_end,
                section_path=section_path,
                block_ids=[block_id] if block_id else [],
            )
            units.append(unit)

    if not units:
        raise ValueError("没有可索引的正文内容")

    drafts: list[ChunkDraft] = []
    ord_value = 0
    for group in _group_by_section(units):
        for parent_units in _pack_units(group, parent_tokens):
            parent_prefix = _section_prefix(parent_units[0].section_path)
            parent_body = "\n\n".join(unit.text for unit in parent_units)
            parent_text = _join_prefix(parent_prefix, parent_body)
            parent = ChunkDraft(
                kind="parent",
                text=parent_text,
                token_count=estimate_tokens(parent_text),
                page_start=min(unit.page_start for unit in parent_units),
                page_end=max(unit.page_end for unit in parent_units),
                section_path=list(parent_units[0].section_path),
                block_ids=_merge_ids(parent_units),
                ord=ord_value,
            )
            ord_value += 1
            parent_index = len(drafts)
            drafts.append(parent)

            for child_units in _pack_children(parent_units, child_tokens, overlap_tokens):
                child_body = "\n\n".join(unit.text for unit in child_units)
                child_text = _join_prefix(parent_prefix, child_body)
                drafts.append(
                    ChunkDraft(
                        kind="child",
                        text=child_text,
                        token_count=estimate_tokens(child_text),
                        page_start=min(unit.page_start for unit in child_units),
                        page_end=max(unit.page_end for unit in child_units),
                        section_path=list(child_units[0].section_path),
                        block_ids=_merge_ids(child_units),
                        ord=ord_value,
                        parent_index=parent_index,
                    )
                )
                ord_value += 1

    return drafts


def _group_by_section(units: list[TextUnit]) -> list[list[TextUnit]]:
    groups: list[list[TextUnit]] = []
    current: list[TextUnit] = []
    current_key: tuple[str, ...] | None = None
    for unit in units:
        key = tuple(unit.section_path)
        if current and key != current_key:
            groups.append(current)
            current = []
        current.append(unit)
        current_key = key
    if current:
        groups.append(current)
    return groups


def _pack_units(units: list[TextUnit], max_tokens: int) -> list[list[TextUnit]]:
    parents: list[list[TextUnit]] = []
    current: list[TextUnit] = []
    current_tokens = 0
    for unit in units:
        if current and current_tokens + unit.token_count > max_tokens:
            parents.append(current)
            current = []
            current_tokens = 0
        current.append(unit)
        current_tokens += unit.token_count
    if current:
        parents.append(current)
    return parents


def _pack_children(
    units: list[TextUnit], max_tokens: int, overlap_tokens: int
) -> list[list[TextUnit]]:
    children: list[list[TextUnit]] = []
    current: list[TextUnit] = []
    current_tokens = 0

    for unit in units:
        if current and current_tokens + unit.token_count > max_tokens:
            children.append(current)
            carry = _overlap_unit(current[-1], overlap_tokens)
            current = [carry] if carry is not None else []
            current_tokens = carry.token_count if carry is not None else 0
        current.append(unit)
        current_tokens += unit.token_count

    if current:
        children.append(current)
    return children


def _overlap_unit(unit: TextUnit, overlap_tokens: int) -> TextUnit | None:
    if overlap_tokens <= 0:
        return None
    if unit.token_count <= overlap_tokens * 2:
        text = unit.text
    else:
        text = unit.text[-max(overlap_tokens * 2, 80) :].lstrip()
    if not text:
        return None
    return TextUnit(
        text=text,
        token_count=estimate_tokens(text),
        page_start=unit.page_start,
        page_end=unit.page_end,
        section_path=unit.section_path,
        block_ids=list(unit.block_ids),
    )


def _split_text(text: str, max_tokens: int) -> list[str]:
    if estimate_tokens(text) <= max_tokens:
        return [text]

    pieces: list[str] = []
    current: list[str] = []
    current_tokens = 0

    for paragraph in re.split(r"\n\s*\n", text):
        paragraph = paragraph.strip()
        if not paragraph:
            continue
        for sentence in _split_sentences(paragraph):
            tokens = estimate_tokens(sentence)
            if tokens > max_tokens:
                if current:
                    pieces.append("\n\n".join(current))
                    current = []
                    current_tokens = 0
                pieces.extend(_hard_split(sentence, max_tokens))
                continue
            if current and current_tokens + tokens > max_tokens:
                pieces.append("\n\n".join(current))
                current = []
                current_tokens = 0
            current.append(sentence)
            current_tokens += tokens

    if current:
        pieces.append("\n\n".join(current))
    return pieces


def _split_sentences(text: str) -> list[str]:
    sentences = [item.strip() for item in SENTENCE_SPLIT.split(text) if item.strip()]
    return sentences or [text]


def _hard_split(text: str, max_tokens: int) -> list[str]:
    tokens = estimate_tokens(text)
    if tokens <= max_tokens or not text:
        return [text]
    chars_per_token = max(1.0, len(text) / tokens)
    size = max(1, int(max_tokens * chars_per_token))
    return [text[index : index + size] for index in range(0, len(text), size)]


def _section_prefix(section_path: list[str]) -> str:
    return " > ".join(section_path)


def _join_prefix(prefix: str, body: str) -> str:
    return f"{prefix}\n\n{body}" if prefix else body


def _merge_ids(units: list[TextUnit]) -> list[str]:
    seen: set[str] = set()
    values: list[str] = []
    for unit in units:
        for block_id in unit.block_ids:
            if block_id and block_id not in seen:
                seen.add(block_id)
                values.append(block_id)
    return values


def _clean_section_title(value: str) -> str:
    return re.sub(r"[*_`]+", "", value).strip()


def _is_reference_section(section_path: list[str]) -> bool:
    for title in section_path:
        normalized = re.sub(r"^[\d.\s]+", "", title.lower()).strip()
        if REFERENCE_SECTION.match(normalized):
            return True
    return False


def _int(value: Any, default: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default
