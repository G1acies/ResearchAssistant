from pathlib import Path

import pymupdf


class PdfInfoError(ValueError):
    pass


def inspect_pdf(path: Path, *, max_pages: int) -> int:
    """Validate a staged PDF and return its page count."""
    try:
        with pymupdf.open(path) as document:
            if document.needs_pass:
                raise PdfInfoError("PDF 已加密，暂不支持")
            page_count = document.page_count
            if page_count == 0:
                raise PdfInfoError("PDF 没有页面")
            if page_count > max_pages:
                raise PdfInfoError(
                    f"PDF 超过 {max_pages} 页限制（当前 {page_count} 页）"
                )
            return page_count
    except PdfInfoError:
        raise
    except Exception as exc:
        raise PdfInfoError(f"无法读取 PDF：{exc}") from exc
