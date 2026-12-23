"""Collect public Codeforces statistics and render the cached profile card."""
import argparse
import datetime as dt
import json
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from scripts.activity import ROOT, write_atomic
from scripts.dashboard import day, fields, number
from scripts.design import COLUMNS, LABEL, PAD, THEMES, WIDTH, card, filename, label, stat, text

HANDLE = "aMartian"
DATA = ROOT / "data/codeforces.json"
ASSETS = ROOT / "assets"
PAGE_SIZE = 500


def api(method, **params):
    url = f"https://codeforces.com/api/{method}?{urlencode(params)}"
    request = Request(url, headers={"User-Agent": "ekMartian-profile/1.0", "Accept": "application/json"})
    for attempt in range(3):
        time.sleep(2.1 if attempt == 0 else 5 * attempt)
        try:
            with urlopen(request, timeout=20) as response:
                payload = json.load(response)
            if payload.get("status") == "OK" and isinstance(payload.get("result"), list):
                return payload["result"]
            if "limit" not in payload.get("comment", "").lower():
                break
        except HTTPError as exc:
            if exc.code not in (429, 500, 502, 503, 504):
                raise
            retry_after = exc.headers.get("Retry-After", "")
            if retry_after.isdecimal():
                if int(retry_after) > 30:
                    raise
                time.sleep(int(retry_after))
        except URLError:
            if attempt == 2:
                raise
    raise ValueError("Codeforces API response unavailable")


def solved_problems():
    solved = set()
    previous_id = None
    for offset in range(1, 50_001, PAGE_SIZE):
        page = api("user.status", handle=HANDLE, **{"from": offset, "count": PAGE_SIZE})
        for submission in page:
            submission_id = number(submission["id"])
            if previous_id is not None and submission_id >= previous_id:
                raise ValueError("Submission pagination changed during collection")
            previous_id = submission_id
            if submission.get("verdict") == "OK":
                problem = submission["problem"]
                contest = problem.get("contestId") or submission.get("contestId")
                if contest is None:
                    raise ValueError("Accepted submission has no stable contest identifier")
                solved.add((contest, problem["index"]))
        if len(page) < PAGE_SIZE:
            return len(solved)
    raise ValueError("Submission pagination incomplete")


def validate(snapshot):
    fields(snapshot, "schema_version handle observed_on rating max_rating problems_solved history")
    if number(snapshot["schema_version"]) != 1 or snapshot["handle"] != HANDLE:
        raise ValueError("Unexpected Codeforces snapshot")
    observed = day(snapshot["observed_on"])
    current = number(snapshot["rating"], 10_000)
    maximum = number(snapshot["max_rating"], 10_000)
    number(snapshot["problems_solved"], 100_000)
    previous = 0
    history = snapshot["history"]
    if type(history) is not list or not history or len(history) > 5000:
        raise ValueError("Unexpected rating history")
    for point in history:
        fields(point, "timestamp rating")
        timestamp = number(point["timestamp"], 4_102_444_800)
        if timestamp <= previous or dt.datetime.fromtimestamp(timestamp, dt.timezone.utc).date() > observed:
            raise ValueError("Invalid rating timestamp")
        if number(point["rating"], 10_000) > maximum:
            raise ValueError("Rating exceeds recorded maximum")
        previous = timestamp
    if history[-1]["rating"] != current:
        raise ValueError("Rating history differs from current rating")


def collect():
    user, = api("user.info", handles=HANDLE)
    if user["handle"].casefold() != HANDLE.casefold():
        raise ValueError("Unexpected Codeforces account")
    history = api("user.rating", handle=HANDLE)
    result = {
        "schema_version": 1,
        "handle": HANDLE,
        "observed_on": dt.datetime.now(dt.timezone.utc).date().isoformat(),
        "rating": user["rating"],
        "max_rating": user["maxRating"],
        "problems_solved": solved_problems(),
        "history": sorted(
            ({"timestamp": row["ratingUpdateTimeSeconds"], "rating": row["newRating"]} for row in history),
            key=lambda point: point["timestamp"],
        ),
    }
    validate(result)
    return result


def nice_ticks(low, high):
    """Round gridlines with at least 100 points of room above and below the data."""
    low, high = (low - 100) // 100 * 100, -(-(high + 100) // 100) * 100
    step = next(s for s in (100, 200, 250, 500, 1000) if -(-(high - low) // s) <= 5)
    count = -(-(high - low) // step)
    return [low + step * i for i in range(count + 1)]


def month(timestamp):
    return dt.datetime.fromtimestamp(timestamp, dt.timezone.utc).strftime("%b %Y")


def render(data, t):
    left_col, middle_col, right_col = COLUMNS
    body = [
        stat(left_col, 96, f"{data['rating']}", "current rating", t, accent=True),
        stat(middle_col, 96, f"{data['max_rating']}", "peak rating", t),
        stat(right_col, 96, f"{data['problems_solved']:,}", "problems solved", t),
        label(PAD, 156, "Rating history", t),
    ]
    history = data["history"]
    ticks = nice_ticks(min(row["rating"] for row in history), max(row["rating"] for row in history))
    low, high = ticks[0], ticks[-1]
    left, right, top, bottom = PAD + 44, WIDTH - PAD, 180, 300
    start, end = history[0]["timestamp"], history[-1]["timestamp"]

    def y_of(rating):
        return round(bottom - (bottom - top) * (rating - low) / max(1, high - low), 1)

    for tick in ticks:
        y = y_of(tick)
        body.append(f'<path d="M{left} {y}H{right}" stroke="{t["rule"] if tick != low else t["border"]}"/>')
        body.append(text(left - 10, y + 4.5, tick, LABEL, t["faint"], mono=True, anchor="end"))
    # Contests are evenly spaced: several can fall in one week, and the order is what matters.
    span = max(1, len(history) - 1)
    inset = 12
    points = [(round(left + inset + (right - left - 2 * inset) * i / span, 1), y_of(row["rating"]))
              for i, row in enumerate(history)]
    path = " ".join(f"{'M' if i == 0 else 'L'}{x} {y}" for i, (x, y) in enumerate(points))
    body.append(f'<path d="{path}" fill="none" stroke="{t["rust"]}" stroke-width="2" stroke-linejoin="round"/>')
    for x, y in points[:-1]:
        body.append(f'<rect x="{x - 3}" y="{y - 3}" width="6" height="6" fill="{t["bg"]}" stroke="{t["rust"]}" stroke-width="1.5"/>')
    x, y = points[-1]
    body.append(f'<rect x="{x - 4}" y="{y - 4}" width="8" height="8" fill="{t["rust"]}"/>')
    body.append(label(points[0][0] - 4, bottom + 24, month(start), t))
    if start != end:
        body.append(label(x + 4, bottom + 24, month(end), t, anchor="end"))
    description = (f"Codeforces {HANDLE}: rating {data['rating']}, peak {data['max_rating']}, "
                   f"{data['problems_solved']} problems solved, {len(history)} rated contests.")
    meta = f"{HANDLE} · {len(history)} RATED CONTESTS"
    return card(t, "Codeforces", meta, bottom + 24, body, description, keep_case=True)


def render_all(data):
    return {filename("codeforces", theme): render(data, THEMES[theme]) for theme in THEMES}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("refresh", "check", "render"))
    args = parser.parse_args()
    previous = json.loads(DATA.read_text()) if DATA.exists() else None
    if previous:
        validate(previous)
    if args.action in ("check", "render"):
        if previous is None:
            raise ValueError("No Codeforces snapshot")
        for name, image in render_all(previous).items():
            if args.action == "render":
                write_atomic(ASSETS / name, image)
            elif not (ASSETS / name).exists() or (ASSETS / name).read_text() != image:
                raise ValueError("Codeforces snapshot and card differ")
        return
    snapshot = collect()
    if previous and (snapshot["observed_on"] < previous["observed_on"]
                     or snapshot["problems_solved"] < previous["problems_solved"]
                     or len(snapshot["history"]) < len(previous["history"])):
        raise ValueError("Codeforces coverage decreased")
    images = render_all(snapshot)
    write_atomic(DATA, json.dumps(snapshot, indent=2, sort_keys=True) + "\n")
    for name, image in images.items():
        write_atomic(ASSETS / name, image)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError):
        sys.exit("Codeforces collection or validation failed. The last published card stays in place.")
