#!/usr/bin/env python3
"""Check that every Torch claim has a tag and a public link that works.

Usage:
  python3 tools/check_links.py            check the structure and open every link
  python3 tools/check_links.py --offline  check the structure only

Exit code 0 means the check passed. Exit code 1 means something must be fixed.

A site that refuses automated tools (HTTP 401, 403, 429 and similar) is
reported as "blocked". That is a warning, because the page may still open in a
browser. A page that is gone (404, 410) or a host that does not exist fails.
"""
import csv
import re
import socket
import sys
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent
TAGS = ("Verified", "Assessed", "Observed", "Claim only")
COLUMNS = ["claim_id", "title", "date", "url", "timecode", "opened_by_us"]
PRIVATE_HOST = re.compile(r"(drive|docs)\.([a-z]+\.)?google\.com")
GONE = (404, 410)
USER_AGENT = "Mozilla/5.0 (compatible; link-check/1.0)"

CLAIM = re.compile(r'<a id="c-(\d{4}-\d{2,3})"></a>(.*?)(?=<a id="c-|^#{2,3} |\Z)', re.S | re.M)
LINK = re.compile(r"\]\(<?(https?://[^\s)>]+)>?\)")
TAG = re.compile(r"^\*\*(%s)\.\*\* \S" % "|".join(TAGS), re.M)
DATE = re.compile(r"\d{4}-(0[1-9]|1[0-2])(-(0[1-9]|[12]\d|3[01]))?")
TOP_ITEM = re.compile(r"^\d+\. \*\*.*$", re.M)


def check_year(report, table):
    """Return (problems, urls) for one report and its source table."""
    problems = []
    text = report.read_text(encoding="utf-8")
    year = report.stem

    with table.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != COLUMNS:
            return [f"{table.name}: columns must be {', '.join(COLUMNS)}"], set()
        rows = list(reader)

    listed = {}
    for number, row in enumerate(rows, 2):
        where = f"{table.name}:{number}"
        if None in row or None in row.values():
            problems.append(f"{where}: wrong number of columns")
            continue
        if not row["claim_id"].startswith(year + "-"):
            problems.append(f"{where}: claim id {row['claim_id']!r} is not from {year}")
        if not DATE.fullmatch(row["date"]) or not row["date"].startswith(year):
            problems.append(f"{where}: date {row['date']!r} is not a {year} date")
        if row["opened_by_us"] not in ("yes", "no"):
            problems.append(f"{where}: opened_by_us must be yes or no")
        listed.setdefault(row["claim_id"], set()).add(row["url"])

    claims = {}
    for claim_id, body in CLAIM.findall(text):
        if claim_id in claims:
            problems.append(f"{report.name}: claim {claim_id} appears twice")
        claims[claim_id] = set(LINK.findall(body))
        if not TAG.search(body):
            problems.append(f"{report.name}: claim {claim_id} has no confidence tag")
        if not claims[claim_id]:
            problems.append(f"{report.name}: claim {claim_id} has no link")
        if claims[claim_id] != listed.get(claim_id, set()):
            problems.append(f"{report.name}: links of claim {claim_id} do not match {table.name}")
    for claim_id in sorted(set(listed) - set(claims)):
        problems.append(f"{table.name}: claim {claim_id} is not in {report.name}")

    for item in TOP_ITEM.findall(text):
        if not any(f"**{tag}.**" in item for tag in TAGS) or not LINK.search(item):
            problems.append(f"{report.name}: a top finding has no tag or no link: {item[:60]}")

    return problems, set().union(*listed.values(), LINK.findall(text)) if listed else set()


def check_local_links():
    """Find links between Torch files that point nowhere."""
    problems = []
    for page in sorted(ROOT.rglob("*.md")):
        if ".git" in page.parts:
            continue
        for target in re.findall(r"\]\((?!<?https?:)([^)\s]+)\)", page.read_text(encoding="utf-8")):
            path, _, anchor = target.partition("#")
            other = (page.parent / path).resolve() if path else page
            if not other.exists():
                problems.append(f"{page.name}: broken link to {target}")
            elif anchor.startswith("c-") and f'<a id="{anchor}">' not in other.read_text(encoding="utf-8"):
                problems.append(f"{page.name}: no claim behind the link {target}")
    return problems


def check_public(url):
    """Say what is wrong with a URL that strangers could never open."""
    parts = urlsplit(url)
    if parts.scheme != "https":
        return "is not https"
    if PRIVATE_HOST.fullmatch(parts.hostname or ""):
        return "points to a private file store"
    if parts.username or "@" in parts.netloc:
        return "has a login in it"
    return None


def open_url(url):
    """Return (state, detail). The state is ok, blocked or broken."""
    detail = ""
    for _ in range(2):
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "*/*"})
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return "ok", str(response.status)
        except urllib.error.HTTPError as error:
            if error.code in GONE:
                return "broken", str(error.code)
            detail = str(error.code)
        except urllib.error.URLError as error:
            if isinstance(error.reason, socket.gaierror):
                return "broken", "host not found"
            detail = type(error.reason).__name__
        except Exception as error:  # timeouts and dropped connections
            detail = type(error).__name__
    return "blocked", detail


def main():
    offline = "--offline" in sys.argv[1:]
    problems, urls = check_local_links(), set()
    reports = sorted((ROOT / "reports").glob("[0-9][0-9][0-9][0-9].md"))
    if not reports:
        problems.append("no yearly reports found")
    for report in reports:
        table = ROOT / "sources" / f"{report.stem}.csv"
        if not table.exists():
            problems.append(f"{report.name}: sources/{table.name} is missing")
            continue
        found, links = check_year(report, table)
        problems += found
        urls |= links
    for url in sorted(urls):
        reason = check_public(url)
        if reason:
            problems.append(f"link {reason}: {url}")

    print(f"Reports: {len(reports)}. Links: {len(urls)}.")
    if not offline:
        ordered = sorted(urls)
        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(zip(ordered, pool.map(open_url, ordered)))
        counts = {state: sum(1 for _, r in results if r[0] == state) for state in ("ok", "blocked", "broken")}
        for url, (state, detail) in results:
            if state != "ok":
                print(f"  {state} ({detail}): {url}")
            if state == "broken":
                problems.append(f"broken link ({detail}): {url}")
        print(f"Opened: {counts['ok']}. Blocked: {counts['blocked']}. Broken: {counts['broken']}.")

    for problem in problems:
        print(f"PROBLEM: {problem}")
    print("Link check FAILED." if problems else "Link check passed.")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
