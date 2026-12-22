"""Draws assets/streak.svg from the GitHub contribution calendar.

Run: GITHUB_TOKEN=... python scripts/streak.py praroopx
Check: python scripts/streak.py --test
"""
import json, os, sys, urllib.request
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).parent.parent
GLYPHS = json.loads((ROOT / "scripts/glyphs.json").read_text())
W, H, PAD, GROUND = 840, 456, 36, 384
BLACK, WALL, UNLIT, LAVENDER, WHITE, GREY = "#121118", "#1f1d28", "#302d3d", "#b8abdc", "#ffffff", "#a5a1b3"


def fetch(login):
    query = """query($login:String!,$to:DateTime!){user(login:$login){contributionsCollection(to:$to){
      contributionCalendar{weeks{contributionDays{date contributionCount}}}}}}"""
    # "to" is today in $TZ: without it GitHub Actions stops at the UTC day and misses mornings in India.
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        json.dumps({"query": query, "variables": {"login": login, "to": f"{date.today()}T23:59:59Z"}}).encode(),
        {"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}"},
    )
    with urllib.request.urlopen(req, timeout=30) as res:
        body = json.load(res)
    if body.get("errors"):
        sys.exit(f"GitHub API error: {body['errors']}")
    weeks = body["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
    return from_sunday([(d["date"], d["contributionCount"]) for w in weeks for d in w["contributionDays"]])


def from_sunday(days):
    """Pad the front so every run of 7 days is one calendar week."""
    start = date.fromisoformat(days[0][0])
    lead = (start.weekday() + 1) % 7
    return [((start - timedelta(k)).isoformat(), 0) for k in range(lead, 0, -1)] + days


def streaks(counts):
    """Return (current, longest) as (start, end) index ranges, end exclusive."""
    # shortcut: sees the past year only, query year by year once a streak passes 365 days
    runs, start = [], None
    for i, n in enumerate([*counts, 0]):
        if n and start is None:
            start = i
        elif not n and start is not None:
            runs.append((start, i))
            start = None
    longest = max(runs, key=lambda r: r[1] - r[0], default=(0, 0))
    # Today with no contributions yet does not end the streak.
    current = runs[-1] if runs and runs[-1][1] >= len(counts) - 1 else (0, 0)
    return current, longest


def text(x, y, size, string, fill, weight="regular", right=False):
    # Drawn as outlines: GitHub shows this as an image, which cannot load web fonts.
    font, scale = GLYPHS[weight], size / 1000
    if right:
        x -= sum(font[c][0] for c in string) * scale
    out, at = [], 0
    for c in string:
        advance, path = font[c]
        if path:
            out.append(f'<path transform="translate({at})" d="{path}"/>')
        at += advance
    return f'<g fill="{fill}" transform="translate({x:.1f} {y}) scale({scale})">{"".join(out)}</g>'


def plural(n):
    return f"{n} day" if n == 1 else f"{n} days"


def window(x, y, w, h, fill):
    return f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h}" rx="2" fill="{fill}"/>'


def render(days):
    """A skyline: one building per month, one window per day, taller for busier months."""
    first = next((i for i, (_, n) in enumerate(days) if n), 0)
    days = days[first - first % 7:]
    counts = [n for _, n in days]
    now, best = streaks(counts)
    now_len, best_len = now[1] - now[0], best[1] - best[0]

    weeks = [range(i, i + 7) for i in range(0, len(days), 7)]
    months = {}
    for week in weeks:
        months.setdefault(days[week[0]][0][:7], []).append(week)
    totals = {m: sum(sum(counts[w[0]:w[-1] + 1]) for w in ws) for m, ws in months.items()}
    busiest = max(max(totals.values()), 1)
    wall, gap = 8, 8
    pitch = min((W - 2 * PAD + gap - len(months) * (2 * wall + gap)) / len(weeks), 40)

    parts, x = [], PAD
    for month, ws in months.items():
        width = len(ws) * pitch + 2 * wall
        height = 178 + 56 * totals[month] / busiest
        top = GROUND - height
        parts.append(f'<path d="M{x:.1f} {GROUND}v{-height:.1f}h{width:.1f}v{height:.1f}z" fill="{WALL}"/>')
        for col, week in enumerate(ws):
            for row, i in enumerate(week):
                lit = i < len(days) and counts[i]
                fill = WHITE if now[0] <= i < now[1] else LAVENDER if lit else UNLIT
                parts.append(window(x + wall + (col + .17) * pitch, top + 12 + row * 19, pitch * .66, 13, fill))
        if width > 40:
            label = date.fromisoformat(month + "-01").strftime("%b")
            parts.append(text(x + wall + pitch * .17, GROUND - 11, 17, label, GREY))
        x += width + gap

    headline = f"{plural(now_len)} in a row" if now_len else "Between streaks"
    detail = f"Longest {plural(best_len)}, {sum(counts):,} contributions this year"
    summary = f"Praroop Anand. {headline}. {detail}."
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img">'
        f'<title>{summary}</title><rect width="{W}" height="{H}" rx="16" fill="{BLACK}"/>'
        f'{text(PAD - 3, 82, 56, "Praroop Anand", WHITE, "bold")}'
        f'{text(PAD, 118, 23, "I build Python systems that run while nobody is watching.", GREY)}'
        f'{"".join(parts)}'
        f'{text(PAD, 425, 27, headline, WHITE, "bold")}{text(W - PAD, 424, 20, detail, GREY, right=True)}</svg>\n'
    )


def test():
    assert streaks([]) == ((0, 0), (0, 0))
    assert streaks([0, 0]) == ((0, 0), (0, 0))
    assert streaks([1, 1, 1, 0, 2, 2]) == ((4, 6), (0, 3))
    assert streaks([1, 1, 0]) == ((0, 2), (0, 2)), "today still empty keeps the streak"
    assert streaks([1, 1, 0, 0]) == ((0, 0), (0, 2)), "a full missed day ends it"
    for counts in ([0], [1], [0, 3, 0, 0]):
        render([(f"2026-01-0{i + 1}", n) for i, n in enumerate(counts)])
    assert from_sunday([("2026-01-04", 1)]) == [("2026-01-04", 1)]
    assert from_sunday([("2026-01-06", 1)])[0] == ("2026-01-04", 0)
    year = [(date.fromordinal(date(2026, 1, 4).toordinal() + i).isoformat(), 1) for i in range(371)]
    edges = [float(p.split('"')[0]) for p in render(year).split('<rect x="')[1:]]
    assert max(edges) < W - PAD, "a full year of windows fits the panel"
    print("ok")


if __name__ == "__main__":
    if sys.argv[1:] == ["--test"]:
        test()
    else:
        (ROOT / "assets/streak.svg").write_text(render(fetch(sys.argv[1])))
