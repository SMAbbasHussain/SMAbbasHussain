#!/usr/bin/env python3
"""
Generate dark & light animated Top Languages SVG cards aggregated across
ALL original repositories (public + private, excluding forks).

Privacy guarantee:
  Only aggregate language percentages and total non-fork repository count
  are rendered. No private repository names, descriptions, or metadata are
  ever written to logs or SVG outputs.
"""

from __future__ import annotations

import json
import math
import os
import subprocess
import urllib.request
from collections import Counter
from pathlib import Path

EXCLUDE_LANGUAGES = {
    "CMake",
    "Objective-C",
    "Wolfram Language",
    "EJS",
    "HTML",
    "CSS",
}

EXCLUDE_REPOS = {"SMAbbasHussain"}

# Harmonized palette (dark / light) matching the Obsidian + Warm Gold profile theme
LANG_COLORS_DARK = {
    "Dart": "#40c4ff",
    "JavaScript": "#edc98f",
    "Kotlin": "#b388ff",
    "Go": "#56d3b3",
    "Python": "#5c9ce6",
    "TypeScript": "#d97757",
    "C++": "#f48fb1",
    "Rust": "#e69f66",
    "Swift": "#ff8a65",
    "Lua": "#82aaff",
    "Java": "#e5a05b",
    "C#": "#9bc5aa",
    "Other": "#8b949e",
}

LANG_COLORS_LIGHT = {
    "Dart": "#0284c7",
    "JavaScript": "#b56e22",
    "Kotlin": "#7c3aed",
    "Go": "#0d9488",
    "Python": "#2563eb",
    "TypeScript": "#c95b3c",
    "C++": "#db2777",
    "Rust": "#c2410c",
    "Swift": "#ea580c",
    "Lua": "#4338ca",
    "Java": "#b45309",
    "C#": "#2e6f4c",
    "Other": "#64748b",
}

GRAPHQL_QUERY = """
query($cursor: String) {
  viewer {
    repositories(
      first: 100
      after: $cursor
      ownerAffiliations: OWNER
      isFork: false
    ) {
      pageInfo {
        hasNextPage
        endCursor
      }
      nodes {
        name
        isPrivate
        languages(first: 20, orderBy: {field: SIZE, direction: DESC}) {
          edges {
            size
            node {
              name
            }
          }
        }
      }
    }
  }
}
"""


def get_token() -> str:
    token = os.environ.get("METRICS_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if token:
        return token.strip()
    out = subprocess.check_output(["gh", "auth", "token"], text=True).strip()
    if not out:
        raise RuntimeError("No GitHub token found via env or gh CLI")
    return out


def fetch_language_totals(token: str) -> tuple[list[tuple[str, float]], int]:
    totals: Counter[str] = Counter()
    repo_count = 0
    cursor = None

    while True:
        payload = json.dumps(
            {"query": GRAPHQL_QUERY, "variables": {"cursor": cursor}}
        ).encode("utf-8")
        req = urllib.request.Request(
            "https://api.github.com/graphql",
            data=payload,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
                "User-Agent": "profile-top-langs-generator",
            },
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))

        if "errors" in data:
            raise RuntimeError(f"GitHub GraphQL error: {data['errors']}")

        repo_conn = data["data"]["viewer"]["repositories"]
        for repo in repo_conn["nodes"]:
            if repo["name"] in EXCLUDE_REPOS:
                continue
            repo_count += 1
            for edge in repo["languages"]["edges"]:
                lang = edge["node"]["name"]
                if lang in EXCLUDE_LANGUAGES:
                    continue
                totals[lang] += edge["size"]

        if not repo_conn["pageInfo"]["hasNextPage"]:
            break
        cursor = repo_conn["pageInfo"]["endCursor"]

    grand_total = sum(totals.values())
    if grand_total == 0:
        raise RuntimeError("No language byte data found across repositories")

    top = totals.most_common(6)
    shares = [(lang, size / grand_total * 100.0) for lang, size in top]
    return shares, repo_count


def render_svg(shares: list[tuple[str, float]], repo_count: int, mode: str) -> str:
    dark = mode == "dark"
    bg = "#0d1117" if dark else "#fdfbf7"
    border = "#262c36" if dark else "#dfd7ca"
    title_col = "#edc98f" if dark else "#8c541a"
    text_col = "#c9d1d9" if dark else "#3a3f47"
    muted_col = "#8b949e" if dark else "#57606a"
    track_col = "#1c222b" if dark else "#ece5d8"
    pill_bg = "#161b22" if dark else "#f3ede2"
    pill_stroke = "#2c333f" if dark else "#dfd7ca"
    colors = LANG_COLORS_DARK if dark else LANG_COLORS_LIGHT

    # Normalize top 6 to full 100% ring while displaying true share percentages
    ring_sum = sum(p for _, p in shares)
    cx, cy, r = 264, 114, 46
    circ = 2.0 * math.pi * r
    gap = 2.6

    donut_segments = []
    cum_len = 0.0
    for idx, (lang, pct) in enumerate(shares):
        seg_len = max(3.0, (pct / ring_sum) * circ - gap)
        col = colors.get(lang, colors["Other"])
        offset = -(cum_len)
        delay = 0.12 + idx * 0.1
        donut_segments.append(
            f'  <circle class="seg seg-{idx}" cx="{cx}" cy="{cy}" r="{r}" '
            f'fill="none" stroke="{col}" stroke-width="13" stroke-linecap="butt" '
            f'stroke-dasharray="{seg_len:.2f} {circ:.2f}" '
            f'stroke-dashoffset="{offset:.2f}" '
            f'transform="rotate(-90 {cx} {cy})" '
            f'style="animation-delay:{delay:.2f}s"/>'
        )
        cum_len += (pct / ring_sum) * circ

    rows = []
    start_y = 66
    step_y = 22
    bar_max = 152.0
    for idx, (lang, pct) in enumerate(shares):
        y = start_y + idx * step_y
        col = colors.get(lang, colors["Other"])
        bar_w = max(4.0, (pct / shares[0][1]) * bar_max)
        delay = 0.08 + idx * 0.07
        rows.append(
            f'  <g class="row" style="animation-delay:{delay:.2f}s">'
            f'<circle cx="24" cy="{y - 3.5:.1f}" r="3.6" fill="{col}"/>'
            f'<text x="34" y="{y}" class="sans" font-size="11.5" font-weight="500" fill="{text_col}">{lang}</text>'
            f'<text x="184" y="{y}" text-anchor="end" class="mono" font-size="10.5" fill="{muted_col}">{pct:.1f}%</text>'
            f'<rect x="34" y="{y + 4.5:.1f}" width="{bar_max:.0f}" height="2.6" rx="1.3" fill="{track_col}"/>'
            f'<rect class="bar" x="34" y="{y + 4.5:.1f}" width="{bar_w:.1f}" height="2.6" rx="1.3" fill="{col}" style="animation-delay:{delay + 0.15:.2f}s"/>'
            f"</g>"
        )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="340" height="200" viewBox="0 0 340 200" fill="none" role="img" aria-label="Top Languages across all repositories">
  <defs>
    <style>
      .sans {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif; }}
      .mono {{ font-family: "JetBrains Mono", ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; }}
      .row {{ animation: fadeIn 0.45s ease-out both; }}
      .bar {{ transform-box: fill-box; transform-origin: left center; animation: growX 0.7s cubic-bezier(0.22, 1, 0.36, 1) both; }}
      .seg {{ animation: popIn 0.55s ease-out both; }}
      .center-stat {{ animation: fadeIn 0.65s ease-out 0.45s both; }}
      @keyframes fadeIn {{
        from {{ opacity: 0; transform: translateY(3px); }}
        to {{ opacity: 1; transform: translateY(0); }}
      }}
      @keyframes growX {{
        from {{ transform: scaleX(0); }}
        to {{ transform: scaleX(1); }}
      }}
      @keyframes popIn {{
        from {{ opacity: 0; }}
        to {{ opacity: 1; }}
      }}
      @media (prefers-reduced-motion: reduce) {{
        .row, .bar, .seg, .center-stat {{ animation: none; }}
      }}
    </style>
  </defs>

  <rect x="0.5" y="0.5" width="339" height="199" rx="10" fill="{bg}" stroke="{border}" stroke-width="1"/>

  <!-- Header -->
  <text x="20" y="31" class="sans" font-size="15.5" font-weight="600" fill="{title_col}">Top Languages</text>
  <rect x="242" y="16" width="78" height="20" rx="10" fill="{pill_bg}" stroke="{pill_stroke}" stroke-width="1"/>
  <text x="281" y="29.5" text-anchor="middle" class="mono" font-size="9" font-weight="600" letter-spacing="0.6" fill="{muted_col}">ALL REPOS</text>

  <!-- Language Rows -->
{chr(10).join(rows)}

  <!-- Donut Track & Segments -->
  <circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{track_col}" stroke-width="13"/>
{chr(10).join(donut_segments)}

  <!-- Center Readout -->
  <g class="center-stat">
    <text x="{cx}" y="{cy + 2}" text-anchor="middle" class="sans" font-size="20" font-weight="700" fill="{title_col}">{repo_count}</text>
    <text x="{cx}" y="{cy + 16}" text-anchor="middle" class="mono" font-size="8.5" font-weight="600" letter-spacing="0.9" fill="{muted_col}">REPOS</text>
  </g>
</svg>
"""


def main() -> None:
    repo_root = Path(__file__).resolve().parent.parent
    assets_dir = repo_root / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)

    token = get_token()
    shares, repo_count = fetch_language_totals(token)

    (assets_dir / "top-langs-dark.svg").write_text(
        render_svg(shares, repo_count, "dark"), encoding="utf-8"
    )
    (assets_dir / "top-langs-light.svg").write_text(
        render_svg(shares, repo_count, "light"), encoding="utf-8"
    )

    summary = ", ".join(f"{lang} {pct:.1f}%" for lang, pct in shares)
    print(f"Generated top-langs dark & light SVGs ({repo_count} repos): {summary}")


if __name__ == "__main__":
    main()
