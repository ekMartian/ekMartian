"""Publish contribution and source analytics using fixed, numeric schemas."""
import argparse
import calendar
from collections import Counter
import datetime as dt
import json
import os
import subprocess
import sys
from urllib.parse import quote

from scripts.design import PAD, THEMES, WIDTH, card, filename, label, rect, stat, text
from scripts.activity import ROOT, dates, graphql_days, public_days, write_atomic
from scripts.repository_inventory import EXTENSIONS, LIST, api, language_for

LANGUAGES = set(EXTENSIONS.values())
CATEGORIES = ("Native desktop", "Web platform", "Browser tooling")
ERRORS = (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError)


def read(name):
    path = ROOT / "data" / f"{name}.json"
    return json.loads(path.read_text()) if path.exists() else None


def utc_today():
    return dt.datetime.now(dt.timezone.utc).date()


def number(value, maximum=10**12):
    if type(value) is not int or not 0 <= value <= maximum:
        raise ValueError("Invalid numeric value")
    return value


def day(value):
    date = dt.date.fromisoformat(value)
    if str(date) != value:
        raise ValueError("Invalid date")
    return date


def fields(data, keys):
    if type(data) is not dict or set(data) != set(keys.split()):
        raise ValueError("Unexpected fields")


def first_month(end):
    return dt.date(end.year - (end.month < 12), end.month % 12 + 1, 1)


def calendar_snapshot(today, previous):
    end = today - dt.timedelta(days=1)
    heat_start = end - dt.timedelta(days=181)
    first = first_month(end)
    try:
        public = public_days()
    except ERRORS:
        public = {}
    monthly = Counter()
    annual = []
    recent = {}
    for year in (end.year - 1, end.year):
        start = dt.date(year, 1, 1)
        stop = min(end, dt.date(year, 12, 31))
        # Prefer anonymous calendar data where it covers the full requested window.
        candidates = public if all(str(d) in public for d in dates(start, stop)) else graphql_days(start, stop)
        total = 0
        for date in dates(start, stop):
            count = number(candidates[str(date)], 100_000)
            if date >= first:
                monthly[str(date)[:7]] += count
            if date >= heat_start:
                recent[str(date)] = count
            total += count
        annual.append({"year": year, "contributions": total})
    result = {
        "schema_version": 2, "coverage": "github-profile-calendar", "through": str(end),
        "years": annual, "months": dict(sorted(monthly.items())), "heatmap_start": str(heat_start),
        "daily": list(recent.values()),
    }
    validate_calendar(result)
    if previous:
        old_through = day(previous["through"])
        if end < old_through:
            raise ValueError("Snapshot went backwards")
        old = previous["months"]
        # Compare complete months only. A fallback with missing private activity must not replace the chart.
        for month, count in result["months"].items():
            if month in old and month < str(old_through)[:7] and old[month] - count > max(5, old[month] // 5):
                raise ValueError("Calendar coverage changed")
        old_years = {row["year"]: row["contributions"] for row in previous["years"]}
        for row in annual:
            old_total = old_years.get(row["year"], 0)
            if old_total - row["contributions"] > max(5, old_total // 5):
                raise ValueError("Annual calendar coverage changed")
    return result


def validate_calendar(data):
    fields(data, "schema_version coverage through years months heatmap_start daily")
    if number(data["schema_version"]) != 2 or data["coverage"] != "github-profile-calendar":
        raise ValueError("Unexpected calendar schema")
    end, start = day(data["through"]), day(data["heatmap_start"])
    if (end - start).days != 181 or len(data["daily"]) != 182:
        raise ValueError("Unexpected heatmap window")
    for count in data["daily"]:
        number(count, 100_000)
    if len(data["years"]) != 2:
        raise ValueError("Unexpected annual window")
    for row, year in zip(data["years"], (end.year - 1, end.year)):
        fields(row, "year contributions")
        if number(row["year"]) != year:
            raise ValueError("Unexpected year")
        number(row["contributions"], 36_600_000)
    first = first_month(end)
    expected = {str(d)[:7] for d in dates(first, end)}
    if set(data["months"]) != expected:
        raise ValueError("Unexpected month window")
    for count in data["months"].values():
        number(count, 3_100_000)
    current = sum(count for month, count in data["months"].items() if month.startswith(str(end.year)))
    if current != data["years"][-1]["contributions"]:
        raise ValueError("Monthly and annual totals disagree")
    for date, count in zip(dates(start, end), data["daily"]):
        if date.day == 1 and str(date)[:7] != str(end)[:7]:
            month = str(date)[:7]
            offset = (date - start).days
            length = calendar.monthrange(date.year, date.month)[1]
            if data["months"][month] != sum(data["daily"][offset:offset + length]):
                raise ValueError("Daily and monthly totals disagree")


def repository_snapshot(today, previous):
    credential = os.environ["PROFILE_READ_TOKEN"]
    cohort = json.loads(os.environ["PROFILE_SOURCE_COHORT"])
    if not isinstance(cohort, dict) or not cohort:
        raise ValueError("Invalid source cohort")
    category_by_group = {}
    for group, category in cohort.values():
        if type(group) is not int or group < 1 or category not in CATEGORIES:
            raise ValueError("Invalid cohort group")
        if category_by_group.setdefault(group, category) != category:
            raise ValueError("Inconsistent project grouping")
    repos = api(LIST, credential, paginate=True)
    owned = {r["full_name"].lower(): r for r in repos if r["full_name"].split("/")[0].lower() == "ekmartian"}
    if not set(cohort) <= owned.keys():
        raise ValueError("A cohort repository is missing")
    totals = Counter()
    seen = set()
    measured = private_measured = 0
    groups, active = set(), set()
    for name, (group, _) in sorted(cohort.items()):
        repo = owned[name]
        if any(repo[key] for key in ("fork", "is_template", "disabled", "archived")):
            raise ValueError("Cohort eligibility changed")
        ref = quote(repo["default_branch"], safe="")
        tree = api(f'repos/{name}/git/trees/{ref}?recursive=1', credential)
        if tree.get("truncated"):
            raise ValueError("Source tree incomplete")
        if tree["sha"] in seen:
            continue
        seen.add(tree["sha"])
        measured += 1
        private_measured += repo["private"]
        groups.add(group)
        if repo["pushed_at"] and day(repo["pushed_at"][:10]) >= today - dt.timedelta(days=89):
            active.add(group)
        for entry in tree["tree"]:
            if entry["type"] != "blob" or entry["mode"] not in ("100644", "100755"):
                continue
            language = language_for(entry["path"])
            if language and entry["size"]:
                totals[language] += entry["size"]
    if not private_measured or not totals:
        raise ValueError("Private source coverage unavailable")
    private = sum(r["private"] for r in owned.values())
    result = {
        "schema_version": 1, "coverage": "authorized-owned-inventory-curated-source",
        "as_of": str(today), "visible_public": len(owned) - private, "visible_private": private,
        "measured_repositories": measured, "private_measured": private_measured,
        "projects": len(groups), "active_projects_90d": len(active),
        "source_bytes": dict(totals), "monthly_samples": [],
        "project_categories": dict(Counter(category_by_group[group] for group in groups)),
    }
    if previous:
        for key in ("visible_private", "private_measured", "measured_repositories"):
            if result[key] < previous[key]:
                raise ValueError("Repository coverage decreased")
        result["monthly_samples"] = previous["monthly_samples"][:]
    samples = result["monthly_samples"]
    if not samples or samples[-1]["date"][:7] != str(today)[:7]:
        samples.append({"date": str(today), "source_bytes": dict(totals)})
    result["monthly_samples"] = samples[-24:]
    validate_repository(result)
    return result


def source_bytes(counts):
    if not counts or set(counts) - LANGUAGES:
        raise ValueError("Unrecognized language")
    for count in counts.values():
        if not number(count):
            raise ValueError("Empty language")


def validate_repository(data):
    fields(data, "schema_version coverage as_of visible_public visible_private measured_repositories private_measured projects active_projects_90d source_bytes monthly_samples project_categories")
    if number(data["schema_version"]) != 1 or data["coverage"] != "authorized-owned-inventory-curated-source":
        raise ValueError("Unexpected repository schema")
    end = day(data["as_of"])
    public, private, measured, private_measured, projects, active = (
        number(data[key], 100_000) for key in ("visible_public", "visible_private", "measured_repositories",
                                              "private_measured", "projects", "active_projects_90d")
    )
    if not 0 < private_measured <= min(private, measured) or measured - private_measured > public or not 0 <= active <= projects <= measured:
        raise ValueError("Inconsistent inventory")
    categories = data["project_categories"]
    if set(categories) - set(CATEGORIES) or sum(number(value, 100_000) for value in categories.values()) != projects:
        raise ValueError("Inconsistent project categories")
    source_bytes(data["source_bytes"])
    samples = data["monthly_samples"]
    if not 1 <= len(samples) <= 24:
        raise ValueError("Invalid history")
    previous_month = ""
    for row in samples:
        fields(row, "date source_bytes")
        date = day(row["date"])
        if date > end or row["date"][:7] <= previous_month:
            raise ValueError("Invalid sample date")
        previous_month = row["date"][:7]
        source_bytes(row["source_bytes"])


def months_label(date):
    return f"{date.day} {calendar.month_abbr[date.month]} {date.year}"


def heat_levels(values):
    """Four steps split at the quartiles of active days, as GitHub's own calendar does."""
    active = sorted(v for v in values if v)
    if not active:
        return lambda count: 0
    cuts = [active[max(0, len(active) * q // 4 - 1)] for q in (1, 2, 3)]
    return lambda count: 0 if not count else 1 + sum(count > cut for cut in cuts)


def render_calendar(data, t):
    end, start = day(data["through"]), day(data["heatmap_start"])
    daily = data["daily"]
    year = data["years"][-1]
    level = heat_levels(daily)
    body = [
        stat(PAD, 96, f'{year["contributions"]:,}', f'contributions in {year["year"]}', t, accent=True),
        stat(PAD + 230, 96, f"{sum(daily[-28:]):,}", "in the last 28 days", t),
        stat(630, 96, f"{sum(1 for count in daily if count)}", "active days in 26 weeks", t),
    ]

    # Heatmap: one column per week, Sunday at the top.
    cell, step, top, left = 14, 18, 182, PAD + 36
    offset = (start.weekday() + 1) % 7
    body.append(label(PAD, 150, "Last 26 weeks", t))
    for row, name in ((1, "Mon"), (3, "Wed"), (5, "Fri")):
        body.append(text(PAD, top + row * step + 11, name, 11, t["faint"], mono=True))
    labelled = -9
    for index, count in enumerate(daily):
        week, weekday = divmod(index + offset, 7)
        date = start + dt.timedelta(days=index)
        x, y = left + week * step, top + weekday * step
        # Name a month above the first full week that starts in it.
        if weekday == 0 and date.day <= 7 and week - labelled >= 3:
            body.append(text(x, top - 9, calendar.month_abbr[date.month], 11, t["faint"], mono=True))
            labelled = week
        body.append(rect(x, y, cell, cell, t["heat"][level(count)], 2))
    bottom = top + 7 * step
    weeks = (len(daily) + offset + 6) // 7
    right = left + weeks * step - (step - cell)
    body.append(label(left, bottom + 18, f"{months_label(start)} – {months_label(end)}", t))
    legend = right - 5 * step + (step - cell)
    body.append(text(legend - 8, bottom + 18, "Less", 11, t["faint"], mono=True, anchor="end"))
    for i, color in enumerate(t["heat"]):
        body.append(rect(legend + i * step, bottom + 8, cell, cell, color, 2))
    body.append(text(right + 8, bottom + 18, "More", 11, t["faint"], mono=True))

    # Monthly bars for the rolling twelve months; the month in progress is drawn as an outline.
    months = sorted(data["months"].items())[-12:]
    peak = max(1, *(count for _, count in months))
    x0, x1, height = 630, WIDTH - PAD, bottom - top - 22
    slot = (x1 - x0) / len(months)
    width = slot - 6
    body.append(label(x0, 150, "Last 12 months", t))
    body.append(f'<path d="M{x0} {bottom + 0.5}H{x1}" stroke="{t["border"]}"/>')
    for i, (month, count) in enumerate(months):
        x = x0 + i * slot + 3
        bar = max(1, round(height * count / peak)) if count else 0
        current = month == str(end)[:7] and end.day != calendar.monthrange(end.year, end.month)[1]
        if bar and current:
            body.append(rect(x + 0.5, bottom - bar + 0.5, width - 1, bar - 1, "none", 1, t["rust"]))
        elif bar:
            body.append(rect(x, bottom - bar, width, bar, t["rust"] if count == peak else t["heat"][3], 1))
        if count == peak:
            body.append(text(x + width / 2, bottom - bar - 7, f"{count:,}", 11, t["muted"], mono=True, anchor="middle"))
        body.append(text(x + width / 2, bottom + 18, calendar.month_abbr[int(month[5:])][0], 11, t["faint"],
                         mono=True, anchor="middle"))
    description = (f'{year["contributions"]:,} GitHub contributions in {year["year"]}, '
                   f"{sum(daily[-28:])} in the last 28 days, through {end}.")
    return card(t, "GitHub activity", f"Through {months_label(end)}", bottom + 46, body, description)


def render_repository(data, t):
    counts = data["source_bytes"]
    total = sum(counts.values())
    ordered = sorted(counts.items(), key=lambda pair: (-pair[1], pair[0]))
    shown = ordered[:5]
    rest = sum(size for _, size in ordered[5:])
    if rest:
        shown.append(("Other", rest))
    body = [text(PAD, 72, "Share of the source code in my own projects, public and private.", 14, t["muted"])]
    x, bar_y, span = PAD, 90, WIDTH - 2 * PAD
    gap = 3
    usable = span - gap * (len(shown) - 1)
    for i, (_, size) in enumerate(shown):
        width = usable * size / total
        body.append(rect(round(x, 2), bar_y, max(2, round(width, 2)), 12, t["series"][i], 1))
        x += width + gap
    for i, (language, size) in enumerate(shown):
        column, row = i % 3, i // 3
        lx, ly = PAD + column * 270, 140 + row * 30
        body += [rect(lx, ly - 10, 10, 10, t["series"][i], 1),
                 text(lx + 20, ly, language, 15, t["text"]),
                 text(lx + 240, ly, f"{100 * size / total:.1f}%", 13, t["muted"], mono=True, anchor="end")]
    height = 140 + ((len(shown) + 2) // 3 - 1) * 30 + 34
    description = "Languages in my own projects: " + ", ".join(
        f"{language} {100 * size / total:.1f}%" for language, size in shown) + "."
    return card(t, "Languages", f"Measured {months_label(day(data['as_of']))}", height, body, description)


def render_all(name, data):
    return {filename(name, theme): RENDERERS[name][1](data, THEMES[theme]) for theme in THEMES}


RENDERERS = {"calendar": (validate_calendar, render_calendar), "source": (validate_repository, render_repository)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", choices=RENDERERS)
    parser.add_argument("action", choices=("collect", "apply", "check", "render"))
    args = parser.parse_args()
    validator = RENDERERS[args.dataset][0]
    previous = read(args.dataset)
    if previous:
        validator(previous)
    assets = ROOT / "assets"
    today = utc_today()
    if args.action == "collect":
        collector = calendar_snapshot if args.dataset == "calendar" else repository_snapshot
        result = collector(today, previous)
        print(json.dumps(result, separators=(",", ":"), sort_keys=True))
    elif args.action == "apply":
        result = json.loads(sys.stdin.read(32_768))
        validator(result)
        cutoff = "through" if args.dataset == "calendar" else "as_of"
        expected = today - dt.timedelta(days=1) if args.dataset == "calendar" else today
        if result[cutoff] != str(expected) or previous and result[cutoff] < previous[cutoff]:
            raise ValueError("Snapshot date mismatch")
        images = render_all(args.dataset, result)
        write_atomic(ROOT / "data" / f"{args.dataset}.json", json.dumps(result, sort_keys=True, indent=2) + "\n")
        for name, image in images.items():
            write_atomic(assets / name, image)
    elif not previous:
        raise ValueError("No published snapshot")
    elif args.action == "render":
        # Redraw the images from the committed data, e.g. after a design change.
        for name, image in render_all(args.dataset, previous).items():
            write_atomic(assets / name, image)
    elif any(not (assets / name).exists() or (assets / name).read_text() != image
             for name, image in render_all(args.dataset, previous).items()):
        raise ValueError("Published files do not match")


if __name__ == "__main__":
    try:
        main()
    except ERRORS:
        sys.exit("Dashboard collection or validation failed. Prior publication stays in place.")
