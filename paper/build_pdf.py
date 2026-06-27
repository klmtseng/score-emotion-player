#!/usr/bin/env python3
"""Build the arXiv-style PDF from report.md using python-markdown + WeasyPrint.

Headless, no LaTeX/pandoc required. The Markdown source (report.md) is split on a
``<!--BODY-->`` marker: everything before it is the full-width header (title, authors,
abstract); everything after flows in two columns. Styling lives in report.css.

Usage:
    python3 paper/build_pdf.py            # writes paper/report.pdf

A true arXiv (LaTeX) submission, on a machine that has LaTeX, would instead run:
    pandoc paper/report.md -o report.tex
This script is the no-LaTeX path used on the development machine.
"""
from pathlib import Path

import markdown
from weasyprint import HTML

HERE = Path(__file__).resolve().parent
SRC = HERE / "report.md"
CSS = HERE / "report.css"
OUT = HERE / "report.pdf"

MD_EXTENSIONS = ["tables", "fenced_code", "sane_lists", "attr_list"]


def render() -> None:
    raw = SRC.read_text(encoding="utf-8")
    if "<!--BODY-->" in raw:
        header_md, body_md = raw.split("<!--BODY-->", 1)
    else:  # fall back to single column
        header_md, body_md = "", raw

    md = markdown.Markdown(extensions=MD_EXTENSIONS)
    header_html = md.convert(header_md)
    md.reset()
    body_html = md.convert(body_md)

    html = (
        "<!DOCTYPE html><html><head><meta charset='utf-8'></head><body>"
        f"{header_html}"
        f"<div class='body'>{body_html}</div>"
        "</body></html>"
    )

    HTML(string=html, base_url=str(HERE)).write_pdf(
        str(OUT), stylesheets=[str(CSS)]
    )
    print(f"wrote {OUT} ({OUT.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    render()
