import argparse
import json
import sys
from pathlib import Path

from ra_api.parsers.pymupdf_engine import parse_pdf, render_markdown


def main() -> int:
    parser = argparse.ArgumentParser(description="Parse a paper PDF into document.json")
    parser.add_argument("--pdf", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--max-pages", required=True, type=int)
    parser.add_argument("--no-layout", action="store_true")
    args = parser.parse_args()

    try:
        document = parse_pdf(
            args.pdf,
            max_pages=args.max_pages,
            use_layout=not args.no_layout,
        )
        markdown = render_markdown(document)
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / "document.json").write_text(
            document.model_dump_json(indent=2), encoding="utf-8"
        )
        (args.out / "parsed.md").write_text(markdown, encoding="utf-8")
    except Exception as exc:
        print(f"解析失败：{exc}", file=sys.stderr)
        return 1

    print(
        json.dumps(
            {
                "ok": True,
                "pages": len(document.pages),
                "blocks": len(document.blocks),
                "sections": len(document.sections),
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
