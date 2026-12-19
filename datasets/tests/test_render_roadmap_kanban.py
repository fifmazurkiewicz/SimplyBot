"""Smoke tests for scripts/render_roadmap_kanban.py fold markup."""

from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_SPEC = importlib.util.spec_from_file_location(
    "render_roadmap_kanban", ROOT / "scripts" / "render_roadmap_kanban.py"
)
assert _SPEC and _SPEC.loader
board = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(board)


def test_decisions_html_wraps_collapsed_details_with_count() -> None:
    html = board.decisions_html(
        [
            dict(
                id="D-01",
                area="Repo",
                text="rebuild",
                status="Przyjęta",
                date="2026-01-01",
                why="owner",
            ),
            dict(
                id="D-02",
                area="UI",
                text="chat",
                status="Przyjęta",
                date="2026-01-02",
                why="mvp",
            ),
        ]
    )
    assert '<details class="fold" data-fold="decisions">' in html
    assert "open" not in html.split(">", 1)[0]
    assert "Kluczowe decyzje" in html
    assert '<span class="chip">2</span>' in html
    assert 'data-fold="dec-area-repo"' in html
    assert 'data-fold="dec-area-ui"' in html


def test_render_milestones_open_and_fold_controls() -> None:
    html = board.render(
        milestones=[dict(id="M1", title="Start", status="Done", deps="—")],
        tasks=[],
        comments={},
        decisions=[
            dict(
                id="D-01",
                area="Repo",
                text="rebuild",
                status="Przyjęta",
                date="2026-01-01",
                why="owner",
            )
        ],
        questions=[],
    )
    assert 'data-fold="milestones" open' in html
    assert 'id="fold-toggle"' in html
    assert "roadmap-fold" in html
    assert '<details class="fold" data-fold="decisions">' in html
    assert 'href="roadmap-phases.html"' in html
