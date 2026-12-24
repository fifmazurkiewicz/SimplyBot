"""Ensure every static HTML page under docs/ links back to the MkDocs home page.

MkDocs copies docs/**/*.html verbatim, so those pages have no MkDocs navigation.
This script injects a sticky "← Dokumentacja" bar right after <body> (idempotent).
The href is relative and points at ``index.html`` explicitly, so it works under
``mkdocs serve``, in a built ``site/`` and when opened from disk.

    python scripts/docs_home_link.py          # inject the link where missing
    python scripts/docs_home_link.py --check  # CI: exit 1 if any page lacks it

Generators (e.g. render_roadmap_kanban.py) call ``inject()`` on their output.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

DOCS = Path(__file__).resolve().parent.parent / "docs"
MARKER = 'data-docs-home="1"'
BODY_RE = re.compile(r"<body\b[^>]*>", re.IGNORECASE)
STYLE = (
    "position:sticky;top:0;z-index:2147483647;margin:0;padding:8px 16px;"
    "background:#283593;color:#fff;font:600 14px/1.4 system-ui,sans-serif;"
    "box-shadow:0 1px 4px rgba(0,0,0,.35)"
)


def href_for(page: Path, docs: Path = DOCS) -> str:
    depth = len(page.resolve().relative_to(docs.resolve()).parts) - 1
    return "../" * depth + "index.html"


def bar(href: str) -> str:
    return (
        f'<nav {MARKER} style="{STYLE}" aria-label="Dokumentacja">'
        f'<a href="{href}" style="color:#fff;display:inline-block;min-height:44px;'
        f'line-height:44px;padding:0 4px;text-decoration:underline">← Dokumentacja</a></nav>'
    )


def inject(html: str, href: str) -> str:
    """Return html with the bar right after <body>; unchanged if already present."""
    if MARKER in html:
        return html
    m = BODY_RE.search(html)
    if not m:
        raise ValueError("no <body> tag")
    return html[: m.end()] + bar(href) + html[m.end() :]


def pages(docs: Path = DOCS) -> list[Path]:
    return sorted(docs.rglob("*.html"))


def main(argv: list[str]) -> int:
    check = "--check" in argv
    bad = 0
    for page in pages():
        text = page.read_text(encoding="utf-8")
        expected = f'href="{href_for(page)}"'
        if MARKER in text and expected in text:
            continue
        if check:
            print(f"missing/wrong docs home link: {page.relative_to(DOCS.parent)}")
            bad += 1
        else:
            text = re.sub(r"<nav " + re.escape(MARKER) + r".*?</nav>", "", text, flags=re.S)
            page.write_text(inject(text, href_for(page)), encoding="utf-8")
            print(f"injected: {page.relative_to(DOCS.parent)}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
