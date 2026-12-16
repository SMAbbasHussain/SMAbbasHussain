#!/usr/bin/env python3
"""
Generate dark & light animated Open Source Showcase SVG cards and refresh the
OSS Quick Links block in README.md from live PUBLIC upstream pull requests.

Privacy guarantee:
  Queries strictly with `is:public -user:<username>`, so private repositories
  are never fetched, counted, logged, or rendered.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import urllib.request
from html import escape
from pathlib import Path

USERNAME = "SMAbbasHussain"

# Pretty capitalization for well-known OSS repos (falls back to repo name)
PRETTY_NAMES = {
    "unocss": "UnoCSS",
    "litestream": "Litestream",
    "shiki": "Shiki",
    "stylex": "StyleX",
    "opencli": "OpenCLI",
    "baileys": "Baileys",
    "babel": "Babel",
    "tsed": "Ts.ED",
    "pipenv": "Pipenv",
    "ironrdp": "IronRDP",
    "mermaid": "Mermaid",
    "prism": "Prism",
    "minijinja": "MiniJinja",
}

GRAPHQL_QUERY = """
query($q: String!, $cursor: String) {
  search(query: $q, type: ISSUE, first: 100, after: $cursor) {
    pageInfo {
      hasNextPage
      endCursor
    }
    nodes {
      ... on PullRequest {
        state
        url
        title
        mergedAt
        updatedAt
        repository {
          name
          nameWithOwner
          stargazerCount
          isPrivate
        }
      }
    }
  }
}
"""


def get_token() -> str:
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("METRICS_TOKEN")
    if token:
        return token.strip()
    out = subprocess.check_output(["gh", "auth", "token"], text=True).strip()
    if not out:
        raise RuntimeError("No GitHub token found via env or gh CLI")
    return out


def pretty_repo_name(name: str) -> str:
    return PRETTY_NAMES.get(name.lower(), name)


def fetch_public_oss_prs(token: str) -> tuple[list[dict], list[dict]]:
    merged: list[dict] = []
    opened: list[dict] = []
    cursor = None
    search_q = f"type:pr author:{USERNAME} -user:{USERNAME} is:public"

    while True:
        payload = json.dumps(
            {"query": GRAPHQL_QUERY, "variables": {"q": search_q, "cursor": cursor}}
        ).encode("utf-8")
        req = urllib.request.Request(
            "https://api.github.com/graphql",
            data=payload,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
                "User-Agent": "profile-oss-card-generator",
            },
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))

        if "errors" in data:
            raise RuntimeError(f"GitHub GraphQL error: {data['errors']}")

        conn = data["data"]["search"]
        for node in conn["nodes"]:
            if not node or "repository" not in node:
                continue
            repo = node["repository"]
            if repo.get("isPrivate"):
                continue
            if repo["nameWithOwner"].lower().startswith(f"{USERNAME.lower()}/"):
                continue
            item = {
                "repo": repo["name"],
                "display": pretty_repo_name(repo["name"]),
                "full": repo["nameWithOwner"],
                "stars": int(repo.get("stargazerCount") or 0),
                "url": node["url"],
                "state": node["state"],
                "updatedAt": node.get("updatedAt") or "",
            }
            if node["state"] == "MERGED":
                merged.append(item)
            elif node["state"] == "OPEN":
                opened.append(item)

        if not conn["pageInfo"]["hasNextPage"]:
            break
        cursor = conn["pageInfo"]["endCursor"]

    merged.sort(key=lambda x: (-x["stars"], x["url"]))
    opened.sort(key=lambda x: (-x["stars"], x["url"]))
    return merged, opened


def unique_repos(items: list[dict], exclude: set[str] | None = None) -> list[dict]:
    seen: set[str] = set(exclude or ())
    out: list[dict] = []
    for item in items:
        key = item["full"].lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(item)
    return out


def wrap_three_lines(text: str, max_len: int = 56) -> list[str]:
    words = text.split()
    lines: list[str] = []
    cur = ""
    for w in words:
        cand = f"{cur} {w}".strip()
        if len(cand) <= max_len:
            cur = cand
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)

    if len(lines) <= 3:
        while len(lines) < 3:
            lines.append("")
        return lines

    # Truncate cleanly to 3 lines without dangling "&" or duplicate "& more."
    third = lines[2]
    while len(third) > max_len - 8:
        parts = third.rsplit(" ", 1)
        if len(parts) < 2:
            break
        third = parts[0]
    third = re.sub(r"(\s*&\s*more\.?|\s*&\s*|\s+and\s*|[,;.\s]+)+$", "", third).strip()
    lines = lines[:2] + [f"{third} & more."]
    return lines


def build_description_lines(merged: list[dict], opened: list[dict]) -> list[str]:
    merged_repos = unique_repos(merged)
    merged_keys = {r["full"].lower() for r in merged_repos}
    open_repos = unique_repos(opened, exclude=merged_keys)

    def join_names(names: list[str], limit: int) -> str:
        shown = names[:limit]
        extra = len(names) - len(shown)
        if not shown:
            return ""
        if len(shown) == 1:
            return shown[0]
        if extra > 0:
            return ", ".join(shown) + " & more"
        return ", ".join(shown[:-1]) + f", and {shown[-1]}"

    parts: list[str] = []
    if merged_repos:
        m_names = [r["display"] for r in merged_repos]
        parts.append(f"Merged upstream PRs in {join_names(m_names, 5)}.")
    if open_repos:
        o_names = [r["display"] for r in open_repos]
        parts.append(f"Active PRs across {join_names(o_names, 7)}.")

    full_text = " ".join(parts) if parts else "Contributing bug fixes & features to open-source tools."
    return wrap_three_lines(full_text, max_len=56)


def render_oss_svg(merged: list[dict], opened: list[dict], mode: str) -> str:
    dark = mode == "dark"
    accent = "#9bc5aa" if dark else "#2e6f4c"
    gold = "#edc98f" if dark else "#b56e22"
    bg1 = "#0d1117" if dark else "#fdfbf7"
    bg2 = "#131924" if dark else "#f5efe4"
    border = "#262c36" if dark else "#dfd7ca"
    title_col = "#f0f6fc" if dark else "#17191f"
    body_col = "#9ea7b3" if dark else "#525a65"
    pill_bg = "#161b22" if dark else "#ffffff"
    pill_border = "#2b323e" if dark else "#e2d9cb"
    chip_bg = "#161c26" if dark else "#f4ede2"
    chip_border = "#2a313d" if dark else "#e0d6c6"
    chip_text = "#c9d1d9" if dark else "#3a3f47"
    art_bg = "#0a0e14" if dark else "#f4efe6"
    art_stroke = "#242b36" if dark else "#dfd6c7"
    muted = "#8b949e" if dark else "#57606a"

    m_cnt = len(merged)
    o_cnt = len(opened)
    if m_cnt and o_cnt:
        kicker = f"{m_cnt} MERGED · {o_cnt} OPEN PRs"
    elif m_cnt:
        kicker = f"{m_cnt} MERGED UPSTREAM PRs"
    else:
        kicker = f"{o_cnt} ACTIVE UPSTREAM PRs"

    kicker_w = int(len(kicker) * 5.9 + 28)
    lines = build_description_lines(merged, opened)
    tags = ["Rust", "Go", "TypeScript", "Python", "CLI"]

    desc_svg = [
        f'    <text x="20" y="{95 + i * 17}" class="sans" font-size="11.6" fill="{body_col}">{escape(line)}</text>'
        for i, line in enumerate(lines)
        if line
    ]

    chips_svg = []
    cx = 20
    for tag in tags:
        w = int(len(tag) * 6.3 + 16)
        chips_svg.append(
            f'    <rect x="{cx}" y="148" width="{w}" height="21" rx="6" fill="{chip_bg}" stroke="{chip_border}" stroke-width="1"/>'
            f'<text x="{cx + w / 2:.1f}" y="162" text-anchor="middle" class="mono" font-size="9.6" font-weight="500" fill="{chip_text}">{escape(tag)}</text>'
        )
        cx += w + 6

    uid = f"oss_{mode}"

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="412" height="184" viewBox="0 0 412 184" fill="none" role="img" aria-label="Open Source — {escape(kicker)}">
  <defs>
    <linearGradient id="bg_{uid}" x1="0" y1="0" x2="412" y2="184" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="{bg1}"/>
      <stop offset="100%" stop-color="{bg2}"/>
    </linearGradient>
    <radialGradient id="glow_{uid}" cx="84%" cy="22%" r="48%">
      <stop offset="0%" stop-color="{accent}" stop-opacity="0.16"/>
      <stop offset="100%" stop-color="{bg1}" stop-opacity="0"/>
    </radialGradient>
    <linearGradient id="top_{uid}" x1="20" y1="0" x2="210" y2="0" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="{accent}" stop-opacity="0.95"/>
      <stop offset="100%" stop-color="{accent}" stop-opacity="0"/>
    </linearGradient>
    <clipPath id="clip_{uid}">
      <rect x="0.5" y="0.5" width="411" height="183" rx="13"/>
    </clipPath>
    <style>
      .sans {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif; }}
      .mono {{ font-family: "JetBrains Mono", ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; }}
      .live-dot {{ animation: blink 2.2s ease-in-out infinite; }}
      @keyframes blink {{
        0%, 100% {{ opacity: 1; }}
        50% {{ opacity: 0.35; }}
      }}
      .pr-branch {{ stroke-dasharray: 90; animation: mergeAnim 3.8s ease-in-out infinite; }}
      .merge-ring {{ transform-origin: 374px 36px; animation: mergePulse 2.6s ease-in-out infinite; }}
      @keyframes mergeAnim {{
        0%, 10% {{ stroke-dashoffset: 90; }}
        55%, 88% {{ stroke-dashoffset: 0; }}
        100% {{ stroke-dashoffset: 0; }}
      }}
      @keyframes mergePulse {{
        0%, 100% {{ transform: scale(1); opacity: 0.7; }}
        50% {{ transform: scale(1.55); opacity: 0.1; }}
      }}
      @media (prefers-reduced-motion: reduce) {{
        * {{ animation: none !important; }}
      }}
    </style>
  </defs>

  <g clip-path="url(#clip_{uid})">
    <rect x="0.5" y="0.5" width="411" height="183" rx="13" fill="url(#bg_{uid})"/>
    <rect x="0" y="0" width="412" height="184" fill="url(#glow_{uid})"/>
    <rect x="20" y="1" width="170" height="2" rx="1" fill="url(#top_{uid})"/>

    <!-- Top-left Kicker Pill -->
    <rect x="20" y="18" width="{kicker_w}" height="21" rx="10.5" fill="{pill_bg}" stroke="{pill_border}" stroke-width="1"/>
    <circle class="live-dot" cx="31" cy="28.5" r="3" fill="{accent}"/>
    <text x="40" y="31.5" class="mono" font-size="8.6" font-weight="600" letter-spacing="0.55" fill="{accent}">{escape(kicker)}</text>

    <!-- Title -->
    <text x="20" y="66" class="sans" font-size="22" font-weight="700" letter-spacing="-0.4" fill="{title_col}">Open Source</text>

    <!-- Right-side Animated Git Merge Visual -->
    <rect x="276" y="16" width="120" height="58" rx="9" fill="{art_bg}" stroke="{art_stroke}" stroke-width="1"/>
    <line x1="292" y1="36" x2="380" y2="36" stroke="{muted}" stroke-opacity="0.45" stroke-width="1.8" stroke-linecap="round"/>
    <path d="M 304 36 C 314 36, 314 56, 328 56 L 350 56 C 364 56, 364 36, 374 36" stroke="{accent}" stroke-opacity="0.22" stroke-width="1.8" fill="none"/>
    <path class="pr-branch" d="M 304 36 C 314 36, 314 56, 328 56 L 350 56 C 364 56, 364 36, 374 36" stroke="{accent}" stroke-width="2" fill="none" stroke-linecap="round"/>
    <circle cx="298" cy="36" r="3.5" fill="{art_bg}" stroke="{gold}" stroke-width="1.6"/>
    <circle cx="339" cy="56" r="3.5" fill="{art_bg}" stroke="{accent}" stroke-width="1.6"/>
    <circle class="merge-ring" cx="374" cy="36" r="8" fill="none" stroke="{accent}" stroke-width="1.2"/>
    <circle cx="374" cy="36" r="4.5" fill="{accent}"/>
    <text x="336" y="26" text-anchor="middle" class="mono" font-size="7.2" letter-spacing="0.6" fill="{muted}">UPSTREAM PRs</text>
    <text x="336" y="68" text-anchor="middle" class="mono" font-size="6.8" fill="{gold}">MERGED · ACTIVE</text>

    <!-- Description -->
{chr(10).join(desc_svg)}

    <!-- Bottom Tech Pills -->
{chr(10).join(chips_svg)}

    <!-- Corner Link Arrow -->
    <text x="392" y="163" text-anchor="end" class="sans" font-size="14" font-weight="600" fill="{accent}" fill-opacity="0.85">&#8599;</text>
  </g>

  <rect x="0.5" y="0.5" width="411" height="183" rx="13" stroke="{border}" stroke-width="1"/>
</svg>
"""


def build_readme_oss_links(merged: list[dict], opened: list[dict]) -> str:
    merged_repos = unique_repos(merged)
    merged_keys = {r["full"].lower() for r in merged_repos}
    open_repos = unique_repos(opened, exclude=merged_keys)

    segments: list[str] = []
    if merged_repos:
        m_links = ", ".join(
            f'<a href="{r["url"]}"><b>{escape(r["display"])}</b></a>'
            for r in merged_repos[:5]
        )
        if len(merged_repos) > 5:
            m_links += f', <a href="https://github.com/pulls?q=is%3Apr+is%3Amerged+author%3A{USERNAME}+-user%3A{USERNAME}">+{len(merged_repos) - 5} more</a>'
        segments.append(f"<b>Merged:</b> {m_links}")

    if open_repos:
        shown_open = open_repos[:5]
        o_links = ", ".join(
            f'<a href="{r["url"]}">{escape(r["display"])}</a>' for r in shown_open
        )
        remaining_prs = max(0, len(opened) - len(shown_open))
        if remaining_prs > 0:
            o_links += f' (<a href="https://github.com/pulls?q=is%3Apr+is%3Aopen+author%3A{USERNAME}+-user%3A{USERNAME}">+{remaining_prs} more</a>)'
        segments.append(f"<b>Active PRs:</b> {o_links}")

    return " · ".join(segments)


def update_readme(readme_path: Path, oss_links_html: str) -> None:
    content = readme_path.read_text(encoding="utf-8")
    pattern = re.compile(
        r"(<!-- OSS_LINKS_START -->).*?(<!-- OSS_LINKS_END -->)",
        re.DOTALL,
    )
    if not pattern.search(content):
        raise RuntimeError("Missing OSS_LINKS_START / OSS_LINKS_END markers in README.md")
    updated = pattern.sub(rf"\1\n    {oss_links_html}\n    \2", content)
    readme_path.write_text(updated, encoding="utf-8")


def main() -> None:
    repo_root = Path(__file__).resolve().parent.parent
    cards_dir = repo_root / "assets" / "cards"
    cards_dir.mkdir(parents=True, exist_ok=True)

    token = get_token()
    merged, opened = fetch_public_oss_prs(token)

    (cards_dir / "oss-dark.svg").write_text(
        render_oss_svg(merged, opened, "dark"), encoding="utf-8"
    )
    (cards_dir / "oss-light.svg").write_text(
        render_oss_svg(merged, opened, "light"), encoding="utf-8"
    )

    oss_links_html = build_readme_oss_links(merged, opened)
    update_readme(repo_root / "README.md", oss_links_html)

    m_repos = ", ".join(r["display"] for r in unique_repos(merged))
    print(
        f"Updated OSS cards & README ({len(merged)} merged [{m_repos}], {len(opened)} open public PRs)"
    )


if __name__ == "__main__":
    main()
