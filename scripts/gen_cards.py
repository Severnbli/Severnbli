"""Draw the profile stats and welcome cards into assets/<card>-<datetime>.svg.

Needs GITHUB_TOKEN in the environment (GraphQL API).
"""
import glob
import json
import os
import re
import urllib.request
from datetime import date, datetime, timedelta, timezone
from xml.sax.saxutils import escape

USER = "Severnbli"
PROMPT = "severnbli@github:~$ "
ROOT = os.path.join(os.path.dirname(__file__), "..")
README = os.path.join(ROOT, "README.md")

BG = "#0a0a0a"
# (accent, text) per weekday, Monday first; the card is redrawn every night
# Weekday colors and image names follow local time (UTC+3), not UTC
TZ = timezone(timedelta(hours=3))
THEMES = [
    ("#8b3dff", "#c8a8ff"),  # Monday: violet
    ("#3d8bff", "#a8c8ff"),  # Tuesday: blue
    ("#00c8a0", "#a0f0dc"),  # Wednesday: teal
    ("#3ddc4a", "#b0f5b5"),  # Thursday: green
    ("#ffb000", "#ffe0a0"),  # Friday: amber
    ("#ff5a3d", "#ffc0b0"),  # Saturday: red
    ("#ff3d9e", "#ffb0d8"),  # Sunday: pink
]
COLS = 60
FONT, CHAR_W, LINE_H = 15, 9, 22
PAD_X, TOP = 24, 70
MESSAGE = "you still here? congratulations! :]"
MESSAGE_DELAY_S = 30
WELCOME = "Welcome to severnbli.dev!"

QUERY = """
query($login: String!) {
  user(login: $login) {
    createdAt
    contributionsCollection {
      totalCommitContributions totalPullRequestContributions
      totalIssueContributions restrictedContributionsCount
    }
    repositories(first: 100, ownerAffiliations: OWNER, isFork: false) {
      totalCount
      nodes { stargazerCount }
    }
  }
}
"""

CALENDAR = """
query($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    contributionsCollection(from: $from, to: $to) {
      contributionCalendar { weeks { contributionDays { date contributionCount } } }
    }
  }
}
"""


def gql(query, **variables):
    body = json.dumps({"query": query, "variables": variables}).encode()
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=body,
        headers={"Authorization": f"bearer {os.environ['GITHUB_TOKEN']}"},
    )
    data = json.load(urllib.request.urlopen(req))
    if "errors" in data:
        raise SystemExit(data["errors"])
    return data["data"]["user"]


def contribution_days(created):
    # The calendar API spans at most one year per call
    days = {}
    start = created
    today = datetime.now(timezone.utc)
    while start < today:
        end = min(start + timedelta(days=365), today)
        cal = gql(CALENDAR, login=USER, **{"from": start.isoformat(), "to": end.isoformat()})
        for week in cal["contributionsCollection"]["contributionCalendar"]["weeks"]:
            for d in week["contributionDays"]:
                days[date.fromisoformat(d["date"])] = d["contributionCount"]
        start = end
    return days


def streaks(days):
    longest = run = 0
    for d in sorted(days):
        run = run + 1 if days[d] else 0
        longest = max(longest, run)
    # Today without contributions yet does not break the current streak
    d = max(days)
    if not days[d]:
        d -= timedelta(days=1)
    current = 0
    while days.get(d):
        current += 1
        d -= timedelta(days=1)
    return sum(days.values()), current, longest


def stats_lines(user, total, current, longest):
    c = user["contributionsCollection"]
    rows = [
        ("contributions", total),
        ("current streak", f"{current} days"),
        ("longest streak", f"{longest} days"),
        ("commits (1y)", c["totalCommitContributions"] + c["restrictedContributionsCount"]),
        ("pull requests", c["totalPullRequestContributions"]),
        ("issues", c["totalIssueContributions"]),
        ("stars", sum(r["stargazerCount"] for r in user["repositories"]["nodes"])),
        ("repositories", user["repositories"]["totalCount"]),
    ]
    return [f"{k} ".ljust(20, ".") + f" {v}" for k, v in rows]


def render_terminal(h, main, text, title, body, css):
    w = PAD_X * 2 + COLS * CHAR_W
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">
<style>
.t{{font-family:'Courier New',Courier,monospace;font-size:{FONT}px;fill:{text}}}
.m{{fill:{main};font-weight:700}}
@keyframes blink{{0%,49%{{opacity:1}}50%,100%{{opacity:0}}}}
.cur{{animation:blink 1.1s steps(1) infinite}}
{css}
</style>
<defs><pattern id="scan" width="4" height="4" patternUnits="userSpaceOnUse"><rect width="4" height="2" fill="#000" fill-opacity=".35"/></pattern></defs>
<rect x="1.5" y="1.5" width="{w - 3}" height="{h - 3}" fill="{BG}" stroke="{main}" stroke-width="3"/>
<rect x="7" y="7" width="{w - 14}" height="{h - 14}" fill="none" stroke="{main}" stroke-width="1"/>
<rect x="7" y="7" width="{w - 14}" height="28" fill="{main}"/>
<text x="{w / 2}" y="26" text-anchor="middle" class="t" style="fill:{BG};font-weight:700">{escape(title)}</text>
{body}
<rect x="1.5" y="1.5" width="{w - 3}" height="{h - 3}" fill="url(#scan)"/>
</svg>
"""


def render(lines, main, text):
    h = TOP + LINE_H * (len(lines) + 2) + 24
    rows = "\n".join(
        f'<text x="{PAD_X}" y="{TOP + LINE_H * i}" class="t" xml:space="preserve">{escape(line)}</text>'
        for i, line in enumerate(lines, start=1)
    )
    prompt_y = TOP + LINE_H * (len(lines) + 2)
    css = f"""@keyframes hide{{to{{opacity:0}}}}
@keyframes reveal{{to{{opacity:1}}}}
.idle{{animation:hide {MESSAGE_DELAY_S}s step-end forwards}}
.message{{opacity:0;animation:reveal {MESSAGE_DELAY_S}s step-end forwards}}"""
    body = f"""<text x="{PAD_X}" y="{TOP}" class="t" xml:space="preserve"><tspan class="m">{escape(PROMPT)}</tspan>cat stats.txt</text>
{rows}
<text x="{PAD_X}" y="{prompt_y}" class="t idle" xml:space="preserve"><tspan class="m">{escape(PROMPT)}</tspan><tspan class="m cur">&#9608;</tspan></text>
<text x="{PAD_X}" y="{prompt_y}" class="t message" xml:space="preserve"><tspan class="m">{escape(PROMPT)}</tspan>{escape(MESSAGE)}<tspan class="m cur">&#9608;</tspan></text>"""
    return render_terminal(h, main, text, "severnbli@github: ~", body, css)


def render_welcome(main, text):
    prompt_width = len(PROMPT) * CHAR_W
    message_x = PAD_X + prompt_width
    message_width = len(WELCOME) * CHAR_W
    timing = f"2s steps({len(WELCOME)},end) forwards"
    css = f"""@keyframes typing{{from{{width:0}}to{{width:{message_width}px}}}}
@keyframes moving{{from{{transform:translateX(0)}}to{{transform:translateX({message_width}px)}}}}
.typing{{animation:typing {timing}}}
.moving{{animation:moving {timing}}}"""
    body = f"""<defs><clipPath id="typed"><rect class="typing" x="{message_x}" y="{TOP - FONT}" width="{message_width}" height="{LINE_H}"/></clipPath></defs>
<text x="{PAD_X}" y="{TOP}" class="t m" xml:space="preserve" textLength="{prompt_width}" lengthAdjust="spacingAndGlyphs">{escape(PROMPT)}</text>
<text x="{message_x}" y="{TOP}" class="t" clip-path="url(#typed)" textLength="{message_width}" lengthAdjust="spacingAndGlyphs">{escape(WELCOME)}</text>
<g class="moving"><text x="{message_x}" y="{TOP}" class="t m cur">&#9608;</text></g>
<text x="{PAD_X}" y="{TOP + LINE_H}" class="t">Click to visit my website.</text>"""
    return render_terminal(TOP + LINE_H + 24, main, text, "severnbli.dev", body, css)


def main():
    user = gql(QUERY, login=USER)
    created = datetime.fromisoformat(user["createdAt"].replace("Z", "+00:00"))
    total, current, longest = streaks(contribution_days(created))
    lines = stats_lines(user, total, current, longest)
    now = datetime.now(TZ)
    main_color, text_color = THEMES[now.weekday()]
    cards = {
        "console": render(lines, main_color, text_color),
        "welcome": render_welcome(main_color, text_color),
    }
    with open(README) as f:
        readme = f.read()
    # GitHub caches images by URL, so the generation time in each name forces a fresh copy
    for card, svg in cards.items():
        name = f"{card}-{now:%Y%m%d-%H%M%S}.svg"
        for old in glob.glob(os.path.join(ROOT, "assets", f"{card}-*.svg")):
            os.remove(old)
        with open(os.path.join(ROOT, "assets", name), "w") as f:
            f.write(svg)
        readme = re.sub(rf'assets/{card}-[^"\n]*\.svg', f"assets/{name}", readme)
        print(f"wrote {name} at {now:%Y-%m-%d %H:%M} UTC+3")
    with open(README, "w") as f:
        f.write(readme)


if __name__ == "__main__":
    main()
