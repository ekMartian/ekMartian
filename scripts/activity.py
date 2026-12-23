"""Read GitHub's contribution calendar: the public profile page first, the API as a fallback."""
import datetime as dt
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import urllib.request
from html.parser import HTMLParser

ROOT = Path(__file__).resolve().parents[1]
LOGIN = "ekMartian"
QUERY = """
query($login:String!, $from:DateTime!, $to:DateTime!) {
  user(login:$login) { contributionsCollection(from:$from,to:$to) {
    contributionCalendar { weeks { contributionDays { date contributionCount } } }
  } }
}
"""


def dates(start, end):
    return (start + dt.timedelta(days=i) for i in range((end - start).days + 1))


class CalendarHTML(HTMLParser):
    def __init__(self):
        super().__init__()
        self.cells = {}
        self.tooltips = {}
        self.target = None

    def handle_starttag(self, tag, attributes):
        attrs = dict(attributes)
        if tag in ("td", "div") and attrs.get("data-date") and attrs.get("id"):
            self.cells[attrs["id"]] = attrs["data-date"]
        if tag == "tool-tip":
            self.target = attrs.get("for")

    def handle_data(self, data):
        if self.target:
            self.tooltips[self.target] = self.tooltips.get(self.target, "") + data

    def handle_endtag(self, tag):
        if tag == "tool-tip":
            self.target = None

    def counts(self):
        result = {}
        for key, day in self.cells.items():
            label = self.tooltips.get(key, "").strip()
            match = re.match(r"^(No|[0-9,]+) contributions? on ", label)
            if match:
                count = match[1]
                result[day] = 0 if count == "No" else int(count.replace(",", ""))
        return result


def public_days():
    url = f"https://github.com/users/{LOGIN}/contributions"
    request = urllib.request.Request(url, headers={"User-Agent": "ekMartian-profile-calendar", "Accept-Language": "en"})
    with urllib.request.urlopen(request, timeout=25) as response:
        page = response.read(2_000_001)
    if len(page) > 2_000_000:
        raise ValueError("Unexpected calendar size")
    parser = CalendarHTML()
    parser.feed(page.decode())
    return parser.counts()


def graphql_days(start, end):
    response = subprocess.run(
        ["gh", "api", "graphql", "-f", f"query={QUERY}", "-f", f"login={LOGIN}",
         "-f", f"from={start}T00:00:00Z", "-f", f"to={end}T23:59:59Z"],
        check=True, capture_output=True, text=True, timeout=30,
    )
    calendar_data = json.loads(response.stdout)["data"]["user"]["contributionsCollection"]["contributionCalendar"]
    return {day["date"]: day["contributionCount"] for week in calendar_data["weeks"] for day in week["contributionDays"]}


def write_atomic(path, content):
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as file:
        temporary = Path(file.name)
        file.write(content)
    try:
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)
