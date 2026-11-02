"""Shared layout and feedback components: app shell, page and section headers, workflow stepper,
status badge, callouts, empty/error states, metric grid and metadata lists.

All dynamic text is HTML-escaped here; callers pass plain strings.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from contextlib import contextmanager
from html import escape
from pathlib import Path

import streamlit as st

from trinetra.ui.present import STATUS_LABELS, STATUS_TONES, Metric

PAGES = {
    "workspace": ("src/trinetra/ui/pages/workspace.py", "Workspace"),
    "results": ("src/trinetra/ui/pages/results.py", "Results"),
    "reports": ("src/trinetra/ui/pages/reports.py", "Reports"),
}
STORY_URL = os.environ.get("TRINETRA_STORY_URL", "http://localhost:5173/story/")
ASSETS_DIR = Path(__file__).with_name("assets")
THEME_CSS = ASSETS_DIR / "theme.css"


def inject_theme() -> None:
    st.markdown(f"<style>{THEME_CSS.read_text(encoding='utf-8')}</style>", unsafe_allow_html=True)


def icon(name: str) -> str:
    """Decorative icon drawn by CSS (see .tn-icon-* in theme.css)."""
    return f'<span class="tn-icon tn-icon-{name}" aria-hidden="true"></span>'


# ------------------------------------------------------------------ shell

def _nav_links(current: str, prefix: str, results_query: dict | None, disabled: bool) -> None:
    for name, (path, label) in PAGES.items():
        key = f"{prefix}_current_{name}" if name == current else f"{prefix}_{name}"
        with st.container(key=key, width="content"):
            st.page_link(path, label=label, query_params=results_query if name == "results" else None,
                         disabled=disabled)
    with st.container(key=f"{prefix}_help", width="content"):
        st.page_link(STORY_URL, label="How it works", icon=":material/open_in_new:", icon_position="right",
                     help="Opens the illustrated walkthrough of the pipeline.")


def app_header(current: str, results_query: dict | None = None, busy: bool = False) -> None:
    """Brand, primary navigation (inline on wide screens, a menu on narrow ones).

    ``busy`` disables page links while an analysis runs: leaving the page would stop the pipeline.
    """
    with st.container(key="tn_header", horizontal=True, vertical_alignment="center", gap="small"):
        busy_note = '<span class="tn-busy tn-visually-hidden">Navigation is paused while an analysis runs.</span>'
        st.html('<div class="tn-brand"><span class="tn-brand-mark" aria-hidden="true"></span>Trinetra'
                f'<small>Research prototype</small>{busy_note if busy else ""}</div>', width="content")
        with st.container(key="tn_nav", horizontal=True, width="content", vertical_alignment="center", gap=None):
            _nav_links(current, "tn_nav", results_query, busy)
        with st.container(key="tn_menu", width="content"):
            with st.popover("Menu", icon=":material/menu:"):
                with st.container(key="tn_menu_links"):
                    _nav_links(current, "tn_mnav", results_query, busy)


def page_header(title: str, description: str, meta: list[str] | None = None, disclaimer: bool = True) -> None:
    """Compact page introduction. ``meta`` items are trusted HTML fragments built by callers with escape()."""
    parts = [f'<header class="tn-page-head"><h1>{escape(title)}</h1><p>{escape(description)}</p>']
    extra = [f"<span>{m}</span>" for m in meta or []]
    if disclaimer:
        extra.append(f'<span class="tn-disclaimer">{icon("info")}Research prototype, not clinically validated.</span>')
    if extra:
        parts.append(f'<div class="tn-page-meta">{"".join(extra)}</div>')
    st.html("".join(parts) + "</header>")


def section(title: str, description: str | None = None, step: int | None = None) -> None:
    no = f'<span class="tn-step-no">{step:02d}</span>' if step else ""
    desc = f"<p>{escape(description)}</p>" if description else ""
    st.html(f'<div class="tn-section-head"><h2>{no}{escape(title)}</h2>{desc}</div>')


@contextmanager
def panel(key: str, title: str, description: str | None = None, step: int | None = None,
          aside: str | None = None) -> Iterator[None]:
    """A bordered card with a header strip (optional step number, title, one-line description; ``aside`` is a
    trusted HTML fragment on the right, e.g. a badge). Everything a page shows sits in one of these."""
    no = f'<span class="tn-panel-no">{step:02d}</span>' if step else ""
    desc = f"<p>{escape(description)}</p>" if description else ""
    side = f'<div class="tn-panel-aside">{aside}</div>' if aside else ""
    with st.container(border=True, key=f"tn_panel_{key}"):
        st.html(f'<div class="tn-panel-head"><div><h3>{no}{escape(title)}</h3>{desc}</div>{side}</div>')
        yield


# ------------------------------------------------------------------ status and progress

def stepper(steps: list[tuple[str, str]], container=None) -> None:
    """Workflow indicator. Each step is (label, state) with state in done | current | upcoming."""
    words = {"done": "completed", "current": "current step", "upcoming": "not started"}
    items = []
    for i, (label, state) in enumerate(steps, 1):
        mark = "✓" if state == "done" else str(i)
        current = ' aria-current="step"' if state == "current" else ""
        items.append(f'<li class="is-{state}"{current}><span class="tn-dot" aria-hidden="true">{mark}</span>'
                     f'<span class="tn-step-label">{escape(label)}</span>'
                     f'<span class="tn-visually-hidden">, {words[state]}</span></li>')
    (container or st).html(f'<ol class="tn-stepper" aria-label="Analysis workflow">{"".join(items)}</ol>')


def badge(status: str, label: str | None = None) -> str:
    tone = STATUS_TONES.get(status, "neutral")
    return f'<span class="tn-badge {tone}">{escape(label or STATUS_LABELS.get(status, status))}</span>'


TONE_ICONS = {"success": "check", "warning": "warning", "error": "error", "info": "info", "neutral": "info"}


def callout(tone: str, title: str, body: str | None = None, items: list[str] | None = None, container=None) -> None:
    """Inline notice. Errors use role=alert so they are announced; everything else is a polite status."""
    role = "alert" if tone == "error" else "status"
    body_html = f"<p>{escape(body)}</p>" if body else ""
    list_html = "<ul>" + "".join(f"<li>{escape(i)}</li>" for i in items) + "</ul>" if items else ""
    (container or st).html(f'<div class="tn-callout {tone}" role="{role}">{icon(TONE_ICONS.get(tone, "info"))}'
                           f"<div><strong>{escape(title)}</strong>{body_html}{list_html}</div></div>")


def empty_state(title: str, body: str, tone: str = "neutral") -> None:
    """Centred empty or error state. The caller renders the recovery action right after it."""
    role = ' role="alert"' if tone == "error" else ""
    glyph = "error" if tone == "error" else "inbox"
    st.html(f'<section class="tn-empty {tone}"{role}><span class="tn-icon tn-icon-lg tn-icon-{glyph}" aria-hidden="true"></span>'
            f"<h2>{escape(title)}</h2><p>{escape(body)}</p></section>")


def page_action(path: str, label: str, key: str, primary: bool = True, query: dict | None = None,
                icon_name: str | None = None, icon_right: bool = True) -> None:
    """A page link styled as a button (primary = teal fill, otherwise outlined)."""
    with st.container(key=f"tn_{'cta' if primary else 'link'}_{key}", width="content"):
        st.page_link(path, label=label, query_params=query, icon=icon_name,
                     icon_position="right" if icon_right else "left")


# ------------------------------------------------------------------ data display

def metric_grid(metrics: list[Metric], columns: int = 4, name: str = "summary") -> None:
    with st.container(key=f"tn_metrics_{name}"):
        for start in range(0, len(metrics), columns):
            cols = st.columns(columns)
            for col, m in zip(cols, metrics[start:start + columns], strict=False):  # last row may be short
                col.metric(m.label, m.value, help=m.help, border=True)


def meta_list(items: list[tuple[str, str]], container=None) -> None:
    cells = "".join(f"<div><dt>{escape(k)}</dt><dd>{escape(v)}</dd></div>" for k, v in items)
    (container or st).html(f'<dl class="tn-meta-grid">{cells}</dl>')


def chips(items: list[tuple[str, str, bool]], label: str) -> None:
    """Compact read-only summary. Items are (name, value, changed_from_default)."""
    lis = "".join(f'<li class="{"is-changed" if changed else ""}">{escape(name)} <b>{escape(value)}</b>'
                  f'{"<span class=tn-visually-hidden> (changed)</span>" if changed else ""}</li>'
                  for name, value, changed in items)
    st.html(f'<ul class="tn-chips" aria-label="{escape(label)}">{lis}</ul>')
