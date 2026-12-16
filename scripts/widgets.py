"""Render two responsive profile cards from GitHub GraphQL. Python 3, no dependencies."""

import json
import os
import sys
from collections import Counter
from itertools import groupby
from pathlib import Path
from urllib.request import Request, urlopen
from xml.sax.saxutils import escape


QUERY = """
query Profile($login: String!, $cursor: String) {
  user(login: $login) {
    contributionsCollection {
      restrictedContributionsCount
      contributionCalendar {
        totalContributions
        weeks { contributionDays { contributionCount } }
      }
    }
    repositories(privacy: PUBLIC, ownerAffiliations: OWNER, isFork: false,
                 first: 100, after: $cursor) {
      nodes { name primaryLanguage { name } }
      pageInfo { endCursor hasNextPage }
    }
  }
}
"""

PALETTE = ["#80e5d7", "#a48dff", "#ffae85", "#80affd", "#f593c2", "#dbdff6"]


def fetch(login):
    variables = {"login": login, "cursor": None}
    languages = Counter()
    while True:
        body = json.dumps({"query": QUERY, "variables": variables}).encode()
        request = Request("https://api.github.com/graphql", data=body, headers={
            "Authorization": "Bearer " + os.environ["GH_TOKEN"],
            "Content-Type": "application/json",
            "User-Agent": "github-profile-widgets",
        })
        with urlopen(request, timeout=30) as response:
            data = json.load(response)
        if data.get("errors"):
            raise RuntimeError("GraphQL returned incomplete profile data")
        user = data["data"]["user"]
        repositories = user["repositories"]
        for repo in repositories["nodes"]:
            if repo["primaryLanguage"] and repo["name"].lower() != login.lower():
                languages[repo["primaryLanguage"]["name"]] += 1
        page = repositories["pageInfo"]
        if not page["hasNextPage"]:
            return user["contributionsCollection"], languages
        variables["cursor"] = page["endCursor"]


def label(x, y, value, size=15, color="#bdc4e1", weight=400, align="start"):
    return (f'<text x="{x}" y="{y}" text-anchor="{align}" fill="{color}" '
            f'font-size="{size}" font-weight="{weight}">{escape(str(value))}</text>')


def frame(x, y, title, caption, symbol, content):
    return f'''<g transform="translate({x} {y})">
<rect x=".5" y=".5" width="453" height="213" fill="url(#panel)" stroke="#333958" rx="14"/>
<path d="{symbol}" stroke="#83e7dc" stroke-width="2.1" stroke-linejoin="round" stroke-linecap="round" fill="none"/>
{label(53, 34, title, 19, "#f7f8ff", 650)}
{label(431, 33, caption, 14, "#b0b9dc", 400, "end")}
{content}
</g>'''


def activity(calendar):
    weeks = [[day["contributionCount"] for day in week["contributionDays"]]
             for week in calendar["weeks"]]
    days = [d for week in weeks for d in week]
    if not days or sum(days) != calendar["totalContributions"]:
        raise ValueError("Incomplete contribution calendar")
    longest = max((sum(1 for _ in group) for active, group
                   in groupby(days, key=bool) if active), default=0)
    stats = [(23, f"{sum(days):,}", "Contributions"),
             (181, sum(bool(d) for d in days), "Active days"),
             (318, f"{longest} days", "Longest streak")]
    elements = []
    for x, value, title in stats:
        elements.append(label(x, 83, value, 31, "#f6f7ff", 650))
        elements.append(label(x, 105, title, 14))
    totals = [sum(w) for w in weeks]
    maximum = max(totals) or 1
    for i, count in enumerate(totals):
        pitch = 411 / len(totals)
        bar = 3 + count * 62 / maximum
        x = 22 + i * pitch
        elements.append(f'<rect x="{x:.2f}" y="{182-bar:.2f}" width="{pitch-2:.2f}" '
                        f'height="{bar:.2f}" fill="url(#bars)" rx="1.5"/>')
    elements.extend([label(22, 201, "Weekly contributions", 12, "#abb7dc"),
                     label(431, 201, "Latest →", 12, "#abb7dc", align="end")])
    return frame(0, 0, "GitHub activity", "Last 12 months",
                 "M22 28h5l4-9 5 17 4-8h5", "".join(elements))


def distribution(languages, mobile):
    total = sum(languages.values())
    items = sorted(languages.items(), key=lambda item: (-item[1], item[0].lower()))
    if len(items) > 6:
        items = items[:5] + [("Other", sum(v for _, v in items[5:]))]
    elements = []
    offset = 0
    for i, (name, count) in enumerate(items):
        color = PALETTE[i]
        share = count / total * 100
        gap = min(0.85, share / 4) if len(items) > 1 else 0
        arc = share - gap
        elements.append(f'<circle cx="100" cy="127" r="63" stroke="{color}" stroke-width="15" '
                        f'fill="none" pathLength="100" stroke-dasharray="{arc:.4f} {100-arc:.4f}" '
                        f'stroke-dashoffset="{-offset:.4f}" transform="rotate(-90 100 127)"/>')
        offset += share
        y = 132 + (i - (len(items) - 1) / 2) * 24
        elements.append(f'<circle cx="208" cy="{y-5}" r="4.5" fill="{color}"/>')
        elements.append(label(223, y, name, 15, "#e1e5fb", 500))
        elements.append(label(428, y, count, 15, color, 650, "end"))
    elements += [label(100, 128, total, 32, "#fafaff", 650, "middle"),
                 label(100, 148, "repos", 15, align="middle")]
    x, y = (0, 226) if mobile else (466, 0)
    return frame(x, y, "Languages", "By public repo",
                 "M28 22l-6 6 6 6m11-12 6 6-6 6m-3-15-5 18", "".join(elements))


def render(calendar, languages, mobile):
    w, h = (454, 440) if mobile else (920, 214)
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}"
 font-family="Segoe UI, Arial, sans-serif">
<title>GitHub activity and primary languages of public non-fork repositories</title>
<defs>
<linearGradient id="panel" x1="0" x2="1" y1="0" y2="1">
<stop stop-color="#181c3b"/><stop offset="1" stop-color="#0d1226"/>
</linearGradient>
<linearGradient id="bars" x1="0" x2="0" y1="120" y2="182" gradientUnits="userSpaceOnUse">
<stop stop-color="#7af6db"/><stop offset=".64" stop-color="#7996fc"/><stop offset="1" stop-color="#a586fa"/>
</linearGradient>
</defs>
{activity(calendar)}
{distribution(languages, mobile)}
</svg>
'''


if __name__ == "__main__":
    destination = Path(sys.argv[1])
    collection, langs = fetch(os.environ["PROFILE_LOGIN"])
    # Avoid replacing a combined activity chart with a public-only subset.
    if os.getenv("GITHUB_ACTIONS") and not collection["restrictedContributionsCount"]:
        print("No anonymized private contributions visible. Keeping the last combined snapshot.")
        sys.exit(0)
    if not langs:
        raise ValueError("No language data")
    destination.mkdir(parents=True, exist_ok=True)
    for compact, filename in [(False, "github.svg"), (True, "github-mobile.svg")]:
        svg = render(collection["contributionCalendar"], langs, compact)
        (destination / filename).write_bytes(svg.encode("utf-8"))
