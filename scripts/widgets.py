"""Render weekly GitHub contributions for the Russian and English profile pages."""

import json
import os
import sys
from datetime import date
from pathlib import Path
from urllib.request import Request, urlopen


QUERY = """
query Profile($login: String!) {
  user(login: $login) {
    contributionsCollection {
      restrictedContributionsCount
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount } }
      }
    }
  }
}
"""

MONTHS = {
    "ru": "янв фев мар апр май июн июл авг сен окт ноя дек".split(),
    "en": "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(),
}


def fetch(login):
    body = json.dumps({"query": QUERY, "variables": {"login": login}}).encode()
    request = Request("https://api.github.com/graphql", data=body, headers={
        "Authorization": "Bearer " + os.environ["GH_TOKEN"],
        "Content-Type": "application/json",
        "User-Agent": "github-profile-widgets",
    })
    with urlopen(request, timeout=30) as response:
        data = json.load(response)
    if data.get("errors"):
        raise RuntimeError("GraphQL returned incomplete profile data")
    return data["data"]["user"]["contributionsCollection"]


def render(calendar, lang, mobile):
    weeks = [week["contributionDays"] for week in calendar["weeks"]]
    counts = [sum(day["contributionCount"] for day in week) for week in weeks]
    if not weeks or not all(weeks) or sum(counts) != calendar["totalContributions"]:
        raise ValueError("Incomplete contribution calendar")

    total = f"{sum(counts):,}"
    if lang == "ru":
        total = total.replace(",", "\u202f")
        caption = "Активность за год"
        title = f"Вклад за год по неделям, всего {total}"
    else:
        caption = "Yearly contributions"
        title = f"{total} contributions over the past year, grouped by week"

    if mobile:
        width, height = 352, 136
        left, baseline, chart_height = 0, 108, 60
        summary = f"""<text class="total" x="0" y="32" font-size="32">{total}</text>
<text x="{width}" y="28" text-anchor="end">{caption}</text>"""
    else:
        width, height = 848, 112
        left, baseline, chart_height = 192, 84, 72
        summary = f"""<text class="total" x="8" y="56" font-size="40">{total}</text>
<text x="8" y="84">{caption}</text>"""

    # Each column represents one calendar week. Empty weeks get a muted tick.
    pitch = (width - left) / len(counts)
    peak = max(counts) or 1
    bars = []
    for i, count in enumerate(counts):
        x = left + (i + 0.5) * pitch
        bar_height = max(2, round(count * chart_height / peak))
        style = "" if count else ' class="empty"'
        bars.append(f'<path{style} d="M{x:.2f} {baseline}v-{bar_height}"/>')

    labels = []
    divisions = 2 if mobile else 4
    for i in range(divisions + 1):
        fraction = i / divisions
        week = weeks[round(fraction * (len(weeks) - 1))]
        day = date.fromisoformat(week[-1 if i == divisions else 0]["date"])
        month = MONTHS[lang][day.month - 1]
        x = left + (width - left) * fraction
        anchor = "start" if i == 0 else "end" if i == divisions else "middle"
        label = f"{month} {day.year}" if i in (0, divisions) else month
        labels.append(f'<text x="{x:g}" y="{baseline+20}" text-anchor="{anchor}">{label}</text>')

    bars_svg = "\n".join(bars)
    labels_svg = "\n".join(labels)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}"
 font-family="Segoe UI, Arial, sans-serif" font-size="16" lang="{lang}">
<title>{title}</title>
<style>
  text {{ fill: #59636e }}
  .total {{ fill: #1f2328; font-family: Consolas, monospace; font-variant-numeric: tabular-nums }}
  path {{ stroke: #087f76 }}
  .empty {{ stroke: #d1d9e0 }}
  @media (prefers-color-scheme: dark) {{
    text {{ fill: #a6b0bb }}
    .total {{ fill: #e6edf3 }}
    path {{ stroke: #6eeee2 }}
    .empty {{ stroke: #3d4752 }}
  }}
</style>
{summary}
<g stroke-width="{pitch - 2:.2f}" stroke-dasharray="4 2" shape-rendering="crispEdges">
{bars_svg}
</g>
<g font-size="{16 if mobile else 15}">
{labels_svg}
</g>
</svg>
"""


def write_charts(calendar, destination):
    destination.mkdir(parents=True, exist_ok=True)
    for lang, stem in [("ru", "github"), ("en", "github-en")]:
        for mobile, suffix in [(False, ""), (True, "-mobile")]:
            svg = render(calendar, lang, mobile)
            (destination / f"{stem}{suffix}.svg").write_bytes(svg.encode("utf-8"))


if __name__ == "__main__":
    collection = fetch(os.environ["PROFILE_LOGIN"])
    # Avoid replacing a combined activity chart with a public-only subset.
    if os.getenv("GITHUB_ACTIONS") and not collection["restrictedContributionsCount"]:
        print("No anonymized private contributions visible. Keeping the last combined snapshot.")
        sys.exit(0)
    write_charts(collection["contributionCalendar"], Path(sys.argv[1]))
