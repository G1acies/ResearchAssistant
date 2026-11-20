from pathlib import Path

import pymupdf
import pytest

from ra_api.parsers.pdf_info import PdfInfoError, inspect_pdf
from ra_api.parsers.pymupdf_engine import (
    ParseError,
    _append_block,
    _extract_author_names,
    _looks_like_formula,
    parse_pdf,
    render_markdown,
)


def make_pdf(path: Path, pages: int = 3) -> None:
    document = pymupdf.open()
    for index in range(pages):
        page = document.new_page()
        page.insert_text((72, 72), f"Test Paper {index + 1}", fontsize=18)
        page.insert_text((72, 100), f"{index + 1}. Section Heading", fontsize=14)
        page.insert_textbox(
            pymupdf.Rect(72, 120, 520, 500),
            f"This is the body text for page {index + 1}. " * 20,
            fontsize=11,
        )
    if pages >= 3:
        last = document[pages - 1]
        last.insert_text((72, 560), "References", fontsize=14)
        last.insert_textbox(
            pymupdf.Rect(72, 580, 520, 720),
            "[1] A. Author. A paper. 2020.",
            fontsize=11,
        )
    document.set_metadata(
        {"title": "A Test Paper", "author": "Alice; Bob", "creationDate": "D:20240101"}
    )
    document.save(path)
    document.close()


def test_parse_pdf_produces_blocks_and_sections(tmp_path: Path) -> None:
    pdf_path = tmp_path / "paper.pdf"
    make_pdf(pdf_path, pages=3)

    document = parse_pdf(pdf_path, max_pages=100, use_layout=False)

    assert document.source.title == "A Test Paper"
    assert document.source.authors == ["Alice", "Bob"]
    assert document.source.year == 2024
    assert len(document.pages) == 3
    assert all(block.page_start >= 1 for block in document.blocks)
    assert any(block.type == "heading" for block in document.blocks)
    assert any(block.type == "reference" for block in document.blocks)
    titles = [section.title for section in document.sections]
    assert "References" in titles
    assert any(section.kind == "references" for section in document.sections)
    assert all(block.section_path for block in document.blocks if block.type != "heading")

    markdown = render_markdown(document)
    assert "<!-- page: 1 -->" in markdown
    assert "Section Heading" in markdown


def test_parse_pdf_rejects_too_many_pages(tmp_path: Path) -> None:
    pdf_path = tmp_path / "long.pdf"
    make_pdf(pdf_path, pages=3)

    with pytest.raises(PdfInfoError):
        inspect_pdf(pdf_path, max_pages=2)
    with pytest.raises(ParseError):
        parse_pdf(pdf_path, max_pages=2, use_layout=False)


def test_figure_text_is_dropped_but_caption_is_kept(tmp_path: Path) -> None:
    pdf_path = tmp_path / "figure.pdf"
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((72, 72), "3 Method", fontsize=14)
    page.insert_textbox(
        pymupdf.Rect(72, 90, 520, 170),
        "This is the main body paragraph describing the method. " * 6,
        fontsize=11,
    )
    page.draw_rect(pymupdf.Rect(80, 210, 180, 260), color=(0, 0, 0), width=1)
    page.draw_rect(pymupdf.Rect(220, 210, 320, 260), color=(0, 0, 0), width=1)
    page.insert_text((95, 238), "Node1", fontsize=9)
    page.insert_text((235, 238), "Node2", fontsize=9)
    page.insert_text((190, 205), "alpha", fontsize=7)
    page.insert_text((110, 383), "Figure 1: Overview of the method.", fontsize=9)
    document.save(pdf_path)
    document.close()

    parsed = parse_pdf(pdf_path, max_pages=100, use_layout=False)
    text = " ".join(block.text for block in parsed.blocks)
    assert "Node1" not in text
    assert "Node2" not in text
    assert "alpha" not in text
    assert "Overview of the method" in text
    assert any(block.type == "caption" for block in parsed.blocks)


def test_formula_and_author_markup_are_filtered() -> None:
    authors = (
        "Ting Li<sup>1</sup> , Mao Ye<sup>1*</sup> , Tianwen Wu<sup>1</sup> , "
        "and Luping Ji<sup>1</sup>"
    )
    assert _extract_author_names(authors) == [
        "Ting Li",
        "Mao Ye",
        "Tianwen Wu",
        "Luping Ji",
    ]

    formula = (
        "Suppose the training dataset Ds = {X<sup>t</sup> , X<sup>v</sup> } , "
        "where X<sup>t</sup> = {x<sup>t</sup> si<sup>}</sup> i<sup>N</sup> =1"
        "<sup>st</sup> and N<sup>t</sup> represents the number of images."
    )
    assert _looks_like_formula(formula)
    assert not _looks_like_formula(
        "This paper studies infrared and visible image fusion using transformers."
    )

    blocks = []
    _append_block(
        blocks,
        "See prior work<sup>12</sup> and <i>methods</i>.",
        "text",
        [0, 0, 100, 20],
        1,
    )
    assert blocks[0].text == "See prior work12 and methods."


def test_front_matter_authors_are_extracted_and_removed(tmp_path: Path) -> None:
    pdf_path = tmp_path / "front_matter.pdf"
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((72, 72), "A Paper Title", fontsize=17)
    page.insert_text((72, 104), "Ting Li, Mao Ye, and Luping Ji", fontsize=10)
    page.insert_text(
        (72, 122),
        "University of Electronic Science and Technology of China, Chengdu",
        fontsize=9,
    )
    page.insert_textbox(
        pymupdf.Rect(72, 150, 520, 240),
        "Abstract. This paper studies image fusion and reports strong results "
        "on three datasets.",
        fontsize=10,
    )
    document.save(pdf_path)
    document.close()

    parsed = parse_pdf(pdf_path, max_pages=100, use_layout=False)
    assert parsed.source.authors == ["Ting Li", "Mao Ye", "Luping Ji"]
    markdown = render_markdown(parsed)
    assert "Ting Li" not in markdown
    assert "University" not in markdown
    assert "Abstract." in markdown


def test_parse_pdf_rejects_empty_pdf(tmp_path: Path) -> None:
    pdf_path = tmp_path / "empty.pdf"
    document = pymupdf.open()
    document.new_page()
    document.save(pdf_path)
    document.close()

    with pytest.raises(ParseError):
        parse_pdf(pdf_path, max_pages=100, use_layout=False)
