#!/usr/bin/env python3
"""loc-card.py — render the languages panel from real lines of code, with no token.

WHY THIS EXISTS. `plugin_languages` in lowlighter/metrics reads the GitHub languages API,
which reports **bytes per language**. Two consequences the README already documents and this
script removes:

1. The panel needs a token that may read `stargazers`, so under the repository-scoped
   `GITHUB_TOKEN` it renders "0 Languages" and **the action still reports success**.
2. Even when it works, the bar lengths are bytes. A repo that is 90% JSON fixtures reads as a
   JSON project; 200 dense Rust lines beside 2 MB of docs reads as a docs project.

The dashboard's `tools/loc-metrics.py` already produces `loc.json` — files, lines, code,
comments and blanks per repo, from tokei, in its own weekly job. This turns that file into
the SVG the profile README embeds. No token, no third-party action, and the number on the
card is the number a reader assumes a language figure means.

    python tools/loc-card.py --loc loc.json --out assets/languages.svg
    python tools/loc-card.py --url https://drsamonline.github.io/dashboard/play/loc.json \
        --out assets/languages.svg --top 6 --theme dark

Deterministic: same input, byte-identical output, so a weekly commit only appears when the
numbers actually moved. Zero dependencies — an SVG is a text file, and this writes one.
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from datetime import datetime
from pathlib import Path
from xml.sax.saxutils import escape

THEMES = {
    "light": {"bg": "#ffffff", "fg": "#1f2328", "muted": "#656d76", "bar": "#2f6f8f", "track": "#eaeef2"},
    "dark": {"bg": "#0d1117", "fg": "#e6edf3", "muted": "#8b949e", "bar": "#58a6ff", "track": "#21262d"},
}


def load(loc_path: str, url: str) -> dict:
    if url:
        with urllib.request.urlopen(url, timeout=60) as r:  # noqa: S310 - an explicit https URL
            return json.loads(r.read().decode("utf-8"))
    return json.loads(Path(loc_path).read_text(encoding="utf-8"))


def aggregate(data: dict) -> list[tuple[str, int]]:
    """Sum code lines per language across every repo, largest first."""
    totals: dict[str, int] = {}
    for repo in data.get("repos", []):
        for lang, stats in (repo.get("languages") or {}).items():
            totals[lang] = totals.get(lang, 0) + int(stats.get("code") or 0)
    return sorted(((k, v) for k, v in totals.items() if v), key=lambda kv: -kv[1])


def fmt(n: int) -> str:
    """Indian grouping, because the reader is in India: 1,72,066 not 172,066."""
    s = str(n)
    if len(s) <= 3:
        return s
    head, tail = s[:-3], s[-3:]
    parts = []
    while len(head) > 2:
        parts.insert(0, head[-2:])
        head = head[:-2]
    if head:
        parts.insert(0, head)
    return ",".join(parts) + "," + tail


def svg(data: dict, langs: list[tuple[str, int]], top: int, theme: str, width: int) -> str:
    c = THEMES[theme]
    shown = langs[:top]
    rest = sum(v for _, v in langs[top:])
    if rest:
        shown.append(("Other", rest))
    # The estate total comes from totals.code, not from the sum of the bars: the bars are a
    # top-N view, and a percentage taken against their sum silently renormalises to 100%.
    total = int((data.get("totals") or {}).get("code") or 0) or (sum(v for _, v in shown) or 1)
    row_h, pad, label_w = 26, 22, 118
    height = pad * 2 + 46 + row_h * len(shown)
    bar_w = width - pad * 2 - label_w

    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-label="Lines of code by language">',
        f'<rect width="{width}" height="{height}" rx="8" fill="{c["bg"]}"/>',
        f'<text x="{pad}" y="{pad + 16}" font-family="ui-sans-serif,system-ui,sans-serif" '
        f'font-size="15" font-weight="600" fill="{c["fg"]}">Lines of code by language</text>',
        f'<text x="{pad}" y="{pad + 34}" font-family="ui-sans-serif,system-ui,sans-serif" '
        f'font-size="11" fill="{c["muted"]}">{len(data.get("repos", []))} repositories · '
        f'{escape(fmt(total))} lines counted by tokei · {escape(str(data.get("generated", "")))}</text>',
    ]
    y = pad + 52
    for lang, value in shown:
        frac = value / total
        w = max(2, round(bar_w * frac))
        pct = frac * 100
        out += [
            f'<text x="{pad}" y="{y + 15}" font-family="ui-sans-serif,system-ui,sans-serif" '
            f'font-size="12" fill="{c["fg"]}">{escape(lang)}</text>',
            f'<rect x="{pad + label_w}" y="{y + 4}" width="{bar_w}" height="14" rx="3" fill="{c["track"]}"/>',
            f'<rect x="{pad + label_w}" y="{y + 4}" width="{w}" height="14" rx="3" fill="{c["bar"]}"/>',
            f'<text x="{pad + label_w + bar_w}" y="{y + 15}" text-anchor="end" '
            f'font-family="ui-monospace,SFMono-Regular,monospace" font-size="11" fill="{c["muted"]}">'
            f'{pct:.1f}%</text>',
        ]
        y += row_h
    out.append("</svg>")
    return "\n".join(out) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Render a languages card from loc.json (real LOC).")
    ap.add_argument("--loc", default="loc.json")
    ap.add_argument("--url", default="")
    ap.add_argument("--out", default="assets/languages.svg")
    ap.add_argument("--top", type=int, default=6)
    ap.add_argument("--theme", default="light", choices=sorted(THEMES))
    ap.add_argument("--width", type=int, default=480)
    a = ap.parse_args(argv)

    try:
        data = load(a.loc, a.url)
    except Exception as exc:  # noqa: BLE001
        print(f"could not read loc.json: {exc}", file=sys.stderr)
        return 2
    langs = aggregate(data)
    if not langs:
        print("loc.json has no language counts — refusing to write a card that says nothing",
              file=sys.stderr)
        return 2

    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(svg(data, langs, a.top, a.theme, a.width), encoding="utf-8")
    print(f"wrote {out} — {len(langs)} languages, top: {langs[0][0]} "
          f"({fmt(langs[0][1])} lines), {len(data.get('repos', []))} repos")
    return 0


if __name__ == "__main__":
    sys.exit(main())
