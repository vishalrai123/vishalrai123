#!/usr/bin/env python3
"""Generate theme-aware GitHub activity bento SVGs using only Python stdlib."""

from __future__ import annotations

import datetime as dt
import json
import os
import sys
import urllib.request
from xml.sax.saxutils import escape

USERNAME = os.environ.get("GH_USERNAME", "vishalrai123")
OUT_DIR = os.environ.get("OUT_DIR", "assets")

QUERY = """
query($login: String!) {
  user(login: $login) {
    repositories(first: 100, ownerAffiliations: OWNER, privacy: PUBLIC) {
      totalCount
      nodes {
        stargazerCount
        forkCount
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges {
            size
            node { name color }
          }
        }
      }
    }
    contributionsCollection {
      totalCommitContributions
      totalPullRequestContributions
      totalRepositoryContributions
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            date
            contributionCount
          }
        }
      }
    }
  }
}
"""

THEMES = {
    "light": {
        "card": "#FFFFFF",
        "card_sub": "#FAFAFB",
        "border": "#E4E6EB",
        "ink": "#14161A",
        "muted": "#5B616E",
        "subtle": "#8B929E",
        "accent": "#2348F5",
        "accent_text": "#1C3ED6",
        "verified": "#0A7B52",
        "heat": ["#F2F3F6", "#DBE4FF", "#9DB4FF", "#4769FF", "#2348F5"],
        "track": "#E4E6EB",
    },
    "dark": {
        "card": "#15171C",
        "card_sub": "#0E0F12",
        "border": "#262A33",
        "ink": "#F2F3F5",
        "muted": "#9BA2AE",
        "subtle": "#6D7482",
        "accent": "#4769FF",
        "accent_text": "#8CA4FF",
        "verified": "#34D399",
        "heat": ["#1D2027", "#1A2547", "#263E8A", "#4769FF", "#7C98FF"],
        "track": "#262A33",
    },
}


def fetch_data(token: str) -> dict:
    payload = json.dumps({"query": QUERY, "variables": {"login": USERNAME}}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "User-Agent": "vishalrai123-profile-stats",
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        body = json.loads(resp.read().decode("utf-8"))
    if "errors" in body:
        raise RuntimeError(f"GraphQL errors: {body['errors']}")
    return body["data"]["user"]


def heat_level(count: int) -> int:
    if count <= 0:
        return 0
    if count <= 2:
        return 1
    if count <= 5:
        return 2
    if count <= 10:
        return 3
    return 4


def compute_stats(user: dict) -> dict:
    repos = user["repositories"]["nodes"]
    public_repos = user["repositories"]["totalCount"]
    stars = sum(r["stargazerCount"] for r in repos)
    cc = user["contributionsCollection"]
    cal = cc["contributionCalendar"]
    weeks = cal["weeks"][-52:]

    lang_sizes: dict[str, list] = {}
    for repo in repos:
        for edge in repo["languages"]["edges"]:
            name = edge["node"]["name"]
            color = edge["node"]["color"] or "#6D7482"
            if name not in lang_sizes:
                lang_sizes[name] = [0, color]
            lang_sizes[name][0] += edge["size"]

    total_bytes = sum(v[0] for v in lang_sizes.values()) or 1
    langs = sorted(
        [(name, val[0], val[1], val[0] * 100.0 / total_bytes) for name, val in lang_sizes.items()],
        key=lambda x: x[1],
        reverse=True,
    )
    if len(langs) > 5:
        top = langs[:4]
        rest_bytes = sum(x[1] for x in langs[4:])
        langs = top + [("Other", rest_bytes, "#8B929E", rest_bytes * 100.0 / total_bytes)]

    return {
        "public_repos": public_repos,
        "stars": stars,
        "total_contributions": cal["totalContributions"],
        "commits": cc["totalCommitContributions"],
        "prs": cc["totalPullRequestContributions"],
        "weeks": weeks,
        "langs": langs,
        "updated": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d UTC"),
    }


def render_svg(stats: dict, theme_name: str) -> str:
    t = THEMES[theme_name]
    w, h = 880, 234

    # Metric tiles across the top
    metrics = [
        ("PUBLIC REPOS", str(stats["public_repos"]), t["ink"]),
        ("PUBLIC STARS", str(stats["stars"]), t["verified"]),
        ("CONTRIBUTIONS (1Y)", str(stats["total_contributions"]), t["accent_text"]),
        ("COMMITS · PRS (1Y)", f'{stats["commits"]} · {stats["prs"]}', t["ink"]),
    ]

    metric_svg = []
    tile_w = 200
    gap = 13.33
    for i, (label, value, val_color) in enumerate(metrics):
        x = 20 + i * (tile_w + gap)
        metric_svg.append(
            f'<rect x="{x:.1f}" y="52" width="{tile_w}" height="52" rx="10" fill="{t["card_sub"]}" stroke="{t["border"]}" stroke-width="1"/>'
            f'<text x="{x + 14:.1f}" y="70" class="mono" font-size="9" font-weight="600" letter-spacing="0.6" fill="{t["muted"]}">{escape(label)}</text>'
            f'<text x="{x + 14:.1f}" y="94" class="sans" font-size="22" font-weight="700" letter-spacing="-0.6" fill="{val_color}">{escape(value)}</text>'
        )

    # Contribution heatmap (left ~62%)
    cell = 7.6
    cgap = 2.4
    hm_x0 = 20
    hm_y0 = 134
    heat_rects = []
    for wi, week in enumerate(stats["weeks"]):
        x = hm_x0 + wi * (cell + cgap)
        for di, day in enumerate(week["contributionDays"]):
            y = hm_y0 + di * (cell + cgap)
            lvl = heat_level(day["contributionCount"])
            tip = escape(f'{day["date"]}: {day["contributionCount"]} contribution(s)')
            heat_rects.append(
                f'<rect x="{x:.1f}" y="{y:.1f}" width="{cell}" height="{cell}" rx="2" fill="{t["heat"][lvl]}">'
                f"<title>{tip}</title></rect>"
            )

    # Legend for heatmap
    leg_y = 218
    leg_svg = [
        f'<text x="{hm_x0}" y="{leg_y}" class="mono" font-size="8.8" fill="{t["subtle"]}">Less</text>'
    ]
    for i, col in enumerate(t["heat"]):
        leg_svg.append(
            f'<rect x="{hm_x0 + 28 + i * 11}" y="{leg_y - 7.5}" width="8" height="8" rx="2" fill="{col}"/>'
        )
    leg_svg.append(
        f'<text x="{hm_x0 + 88}" y="{leg_y}" class="mono" font-size="8.8" fill="{t["subtle"]}">More</text>'
    )

    # Top languages (right side)
    lang_x = 568
    lang_w = 292
    bar_parts = []
    cx = float(lang_x)
    for name, _, color, pct in stats["langs"]:
        seg_w = max(2.0, lang_w * pct / 100.0)
        if cx + seg_w > lang_x + lang_w:
            seg_w = (lang_x + lang_w) - cx
        bar_parts.append(
            f'<rect x="{cx:.1f}" y="136" width="{seg_w:.1f}" height="10" fill="{color}"/>'
        )
        cx += seg_w

    legend_items = []
    for idx, (name, _, color, pct) in enumerate(stats["langs"]):
        col_i = idx % 2
        row_i = idx // 2
        lx = lang_x + col_i * 146
        ly = 164 + row_i * 19
        legend_items.append(
            f'<circle cx="{lx + 4}" cy="{ly - 3}" r="3.5" fill="{color}"/>'
            f'<text x="{lx + 13}" y="{ly}" class="mono" font-size="9.8" font-weight="500" fill="{t["ink"]}">{escape(name)}</text>'
            f'<text x="{lx + 134}" y="{ly}" text-anchor="end" class="mono" font-size="9.5" fill="{t["muted"]}">{pct:.1f}%</text>'
        )

    clip_id = f"lang-bar-{theme_name}"
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" fill="none" role="img" aria-label="GitHub Activity Summary for {escape(USERNAME)}">
  <title>GitHub Activity — {escape(USERNAME)}</title>
  <defs>
    <clipPath id="{clip_id}">
      <rect x="{lang_x}" y="136" width="{lang_w}" height="10" rx="5"/>
    </clipPath>
  </defs>
  <style>
    .sans {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; }}
    .mono {{ font-family: ui-monospace, SFMono-Regular, 'SF Mono', Menlo, Consolas, monospace; }}
  </style>

  <rect x="0.75" y="0.75" width="{w - 1.5}" height="{h - 1.5}" rx="14" fill="{t['card']}" stroke="{t['border']}" stroke-width="1.5"/>

  <!-- Header -->
  <text x="20" y="31" class="sans" font-size="14" font-weight="700" fill="{t['ink']}">Public GitHub Activity</text>
  <text x="174" y="31" class="mono" font-size="10" fill="{t['subtle']}">· enterprise work lives in org GitLab</text>
  <text x="860" y="31" text-anchor="end" class="mono" font-size="9.5" fill="{t['subtle']}">Updated {escape(stats['updated'])}</text>

  <!-- KPI strip -->
  {''.join(metric_svg)}

  <!-- Heatmap label & cells -->
  <text x="{hm_x0}" y="126" class="mono" font-size="9.2" font-weight="600" letter-spacing="0.6" fill="{t['muted']}">52-WEEK PUBLIC CONTRIBUTION HEATMAP</text>
  {''.join(heat_rects)}
  {''.join(leg_svg)}

  <!-- Divider -->
  <line x1="550" y1="118" x2="550" y2="218" stroke="{t['border']}" stroke-width="1"/>

  <!-- Languages -->
  <text x="{lang_x}" y="126" class="mono" font-size="9.2" font-weight="600" letter-spacing="0.6" fill="{t['muted']}">TOP PUBLIC LANGUAGES</text>
  <rect x="{lang_x}" y="136" width="{lang_w}" height="10" rx="5" fill="{t['track']}"/>
  <g clip-path="url(#{clip_id})">
    {''.join(bar_parts)}
  </g>
  {''.join(legend_items)}
</svg>
"""


def main() -> int:
    data_file = os.environ.get("INPUT_JSON")
    if data_file:
        with open(data_file, "r", encoding="utf-8-sig") as fh:
            user = json.load(fh)
    else:
        token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
        if not token:
            print("Missing GITHUB_TOKEN", file=sys.stderr)
            return 1
        user = fetch_data(token)

    stats = compute_stats(user)
    os.makedirs(OUT_DIR, exist_ok=True)
    for theme in ("light", "dark"):
        out_path = os.path.join(OUT_DIR, f"github-activity-{theme}.svg")
        with open(out_path, "w", encoding="utf-8") as fh:
            fh.write(render_svg(stats, theme))
        print(f"Wrote {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
