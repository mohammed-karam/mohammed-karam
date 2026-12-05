"""Build assets/github-stats.svg from the GitHub GraphQL API."""
import datetime as dt
import html
import json
import os
import urllib.request
from zoneinfo import ZoneInfo

USER = os.environ.get("GH_USER", "mohammed-karam")


def query(q, **variables):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": q, "variables": variables}).encode(),
        headers={"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}"},
    )
    with urllib.request.urlopen(req, timeout=30) as res:
        body = json.load(res)
    if body.get("errors"):
        raise SystemExit(body["errors"])
    return body["data"]["user"]


def streaks(days, today):
    """days: {date: count}. A day with nothing yet today does not break the streak."""
    longest = run = 0
    previous = None
    for day in sorted(d for d, n in days.items() if n and d <= today):
        run = run + 1 if previous and (day - previous).days == 1 else 1
        longest = max(longest, run)
        previous = day
    alive = previous is not None and (today - previous).days <= 1
    return (run if alive else 0), longest


def fetch():
    years = query(
        "query($u:String!){user(login:$u){contributionsCollection{contributionYears}}}",
        u=USER,
    )["contributionsCollection"]["contributionYears"]
    days = {}
    for year in years:
        cal = query(
            """query($u:String!,$f:DateTime!,$t:DateTime!){user(login:$u){
            contributionsCollection(from:$f,to:$t){contributionCalendar{
            weeks{contributionDays{date contributionCount}}}}}}""",
            u=USER, f=f"{year}-01-01T00:00:00Z", t=f"{year}-12-31T23:59:59Z",
        )["contributionsCollection"]["contributionCalendar"]
        for week in cal["weeks"]:
            for d in week["contributionDays"]:
                days[dt.date.fromisoformat(d["date"])] = d["contributionCount"]
    languages, cursor = {}, None
    while True:
        repos = query(
            """query($u:String!,$c:String){user(login:$u){repositories(
            first:100,after:$c,ownerAffiliations:OWNER,isFork:false,privacy:PUBLIC){
            pageInfo{hasNextPage endCursor}
            nodes{languages(first:20){edges{size node{name}}}}}}}""",
            u=USER, c=cursor,
        )["repositories"]
        for repo in repos["nodes"]:
            for e in repo["languages"]["edges"]:
                name = e["node"]["name"]
                languages[name] = languages.get(name, 0) + e["size"]
        if not repos["pageInfo"]["hasNextPage"]:
            return days, languages
        cursor = repos["pageInfo"]["endCursor"]


def render(days, languages, today):
    current, longest = streaks(days, today)
    total = sum(days.values())
    out = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="840" height="420" viewBox="0 0 840 420" '
        'font-family="Segoe UI, Ubuntu, sans-serif" text-anchor="middle">',
        '<rect width="840" height="420" rx="10" fill="#0D1117"/>',
    ]

    def text(x, y, value, size, color="#C9D1D9", anchor="middle"):
        out.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" '
                   f'text-anchor="{anchor}">{html.escape(str(value))}</text>')

    for x, value, label in ((140, total, "Total contributions"),
                            (420, current, "Current streak (days)"),
                            (700, longest, "Longest streak (days)")):
        text(x, 65, f"{value:,}", 38, "#2DD4BF")
        text(x, 95, label, 15)

    top = sorted(languages.items(), key=lambda kv: -kv[1])[:6]
    size = sum(languages.values()) or 1
    text(40, 142, "Top languages", 15, "#2DD4BF", "start")
    for i, (name, n) in enumerate(top):
        x, y = 40 + (i % 2) * 400, 170 + (i // 2) * 28
        text(x, y, name, 13, anchor="start")
        out.append(f'<rect x="{x + 125}" y="{y - 9}" width="180" height="8" rx="4" fill="#21262D"/>')
        out.append(f'<rect x="{x + 125}" y="{y - 9}" width="{180 * n / size:.1f}" height="8" rx="4" fill="#2DD4BF"/>')
        text(x + 360, y, f"{100 * n / size:.1f}%", 13, anchor="end")
    text(40, 270, "Contributions, last 30 days", 15, "#2DD4BF", "start")
    recent = [days.get(today - dt.timedelta(k), 0) for k in range(29, -1, -1)]
    peak = max(recent) or 1
    for i, n in enumerate(recent):
        height = max(90 * n / peak, 2)
        color = "#2DD4BF" if n else "#21262D"
        out.append(f'<rect x="{42 + i * 25.4:.1f}" y="{380 - height:.1f}" width="18" '
                   f'height="{height:.1f}" rx="2" fill="{color}"/>')
    text(40, 398, f"{today - dt.timedelta(29):%d %b}", 11, "#8B949E", "start")
    text(800, 398, f"{today:%d %b}", 11, "#8B949E", "end")
    text(800, 270, f"Best day: {max(recent)}", 11, "#8B949E", "end")
    text(420, 412, f"Updated {today:%d %b %Y}", 11, "#8B949E")
    return "\n".join(out + ["</svg>"])


if __name__ == "__main__":
    today = dt.datetime.now(ZoneInfo("Africa/Cairo")).date()
    svg = render(*fetch(), today)
    os.makedirs("assets", exist_ok=True)
    with open("assets/github-stats.svg", "w", encoding="utf-8") as f:
        f.write(svg)
