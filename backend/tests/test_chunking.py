import pytest

from ra_api.services.chunking import build_chunks, estimate_tokens


def test_estimate_tokens_handles_cjk_and_latin() -> None:
    assert estimate_tokens("") == 0
    assert estimate_tokens("中文") >= 2
    assert estimate_tokens("hello world") >= 2


def test_build_chunks_parent_child_and_page_mapping() -> None:
    document = {
        "blocks": [
            {
                "id": "b1",
                "type": "heading",
                "text": "**1 Introduction**",
                "page_start": 1,
                "page_end": 1,
                "section_path": ["**1 Introduction**"],
            },
            {
                "id": "b2",
                "type": "paragraph",
                "text": "This is the introduction body. " * 80,
                "page_start": 1,
                "page_end": 2,
                "section_path": ["**1 Introduction**"],
            },
            {
                "id": "b3",
                "type": "reference",
                "text": "A reference that must not be indexed.",
                "page_start": 3,
                "page_end": 3,
                "section_path": ["References"],
            },
        ]
    }

    drafts = build_chunks(
        document,
        child_tokens=60,
        parent_tokens=120,
        overlap_tokens=10,
    )

    parents = [draft for draft in drafts if draft.kind == "parent"]
    children = [draft for draft in drafts if draft.kind == "child"]
    assert parents
    assert children
    assert all(child.parent_index is not None for child in children)
    assert all(
        draft.parent_index is not None
        and drafts[draft.parent_index].kind == "parent"
        for draft in children
    )
    assert all(draft.page_start >= 1 for draft in drafts)
    assert all("reference" not in draft.text.lower() for draft in drafts)
    assert all("*" not in title for draft in drafts for title in draft.section_path)
    assert any(draft.page_end == 2 for draft in children)


def test_reference_section_is_excluded_even_when_typed_as_list() -> None:
    document = {
        "blocks": [
            {
                "id": "b1",
                "type": "heading",
                "text": "References",
                "page_start": 1,
                "page_end": 1,
                "section_path": ["References"],
            },
            {
                "id": "b2",
                "type": "list",
                "text": "[1] A. Author. A cited paper. 2020.",
                "page_start": 1,
                "page_end": 1,
                "section_path": ["References"],
            },
            {
                "id": "b3",
                "type": "paragraph",
                "text": "This body paragraph should be indexed. " * 20,
                "page_start": 2,
                "page_end": 2,
                "section_path": ["1 Introduction"],
            },
        ]
    }
    drafts = build_chunks(document)
    assert drafts
    assert all("cited paper" not in draft.text for draft in drafts)


def test_build_chunks_rejects_non_body_document() -> None:
    with pytest.raises(ValueError):
        build_chunks(
            {
                "blocks": [
                    {
                        "id": "b1",
                        "type": "reference",
                        "text": "Only references.",
                        "page_start": 1,
                        "page_end": 1,
                        "section_path": ["References"],
                    }
                ]
            }
        )
