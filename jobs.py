#!/usr/bin/env python3
"""jobs - log job postings to a local file and flag duplicates.

Usage:
    jobs.py add <url> [--company NAME] [--title TITLE]
    jobs.py list [--status STATE]
    jobs.py status <id> <state>

The log lives at ~/.jobs.json, or wherever JOBS_FILE points.
"""

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.request
from datetime import date
from html import unescape
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

STATES = ("saved", "applied", "interviewing", "rejected", "offer")

# Query parameters that job boards append for analytics. They identify where a
# click came from, not which job it points at, so two URLs that differ only in
# these are the same posting.
TRACKING_KEYS = {
    "src", "source", "ref", "referrer", "trk", "trk_location",
    "gh_src", "gns", "lipi", "refid", "savedSearchId", "fromjob",
}
TRACKING_PREFIXES = ("utm_",)

TITLE_PATTERN = re.compile(r"<title[^>]*>(.*?)</title>", re.IGNORECASE | re.DOTALL)
USER_AGENT = "job-application-tracker/0.1"


def log_path():
    """Where the log lives. JOBS_FILE overrides the default."""
    return Path(os.environ.get("JOBS_FILE", Path.home() / ".jobs.json"))


def load_entries():
    path = log_path()
    if not path.exists():
        return []
    text = path.read_text(encoding="utf-8")
    if not text.strip():
        # An empty file is how most people create the log: `touch ~/.jobs.json`.
        return []
    try:
        data = json.loads(text)
    except json.JSONDecodeError as error:
        raise SystemExit(
            f"{path} is not valid JSON ({error}).\n"
            "Fix or delete the file, then try again."
        )
    if not isinstance(data, list):
        raise SystemExit(f"{path} should contain a list of entries.")
    return data


def save_entries(entries):
    path = log_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(entries, indent=2) + "\n"

    # Write to a temporary file first so an interrupted write cannot leave a
    # half-written log behind.
    temp = path.with_suffix(path.suffix + ".tmp")
    try:
        temp.write_text(payload, encoding="utf-8")
        temp.replace(path)
    except OSError:
        # A bind-mounted single file cannot be replaced, only written through.
        # Clean up the temp file and write in place instead.
        temp.unlink(missing_ok=True)
        path.write_text(payload, encoding="utf-8")


def normalize_url(url):
    """Strip the parts of a URL that do not identify the posting."""
    parts = urlsplit(url.strip())

    host = parts.netloc.lower()
    if host.startswith("www."):
        host = host[4:]

    kept = [
        (key, value)
        for key, value in parse_qsl(parts.query, keep_blank_values=False)
        if key.lower() not in TRACKING_KEYS
        and not key.lower().startswith(TRACKING_PREFIXES)
    ]
    kept.sort()

    path = parts.path.rstrip("/") or "/"

    return urlunsplit((parts.scheme.lower(), host, path, urlencode(kept), ""))


def fetch_title(url):
    """Return the page's <title>, or None if the page cannot be read."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            charset = response.headers.get_content_charset() or "utf-8"
            # Postings are long; the title is always near the top.
            body = response.read(200_000).decode(charset, errors="replace")
    except (urllib.error.URLError, urllib.error.HTTPError, OSError, ValueError):
        return None

    match = TITLE_PATTERN.search(body)
    if not match:
        return None
    title = " ".join(unescape(match.group(1)).split())
    return title if title and not is_placeholder_title(title) else None


def is_placeholder_title(title):
    """True for an unrendered template, not a real page title.

    Job boards are often JavaScript-rendered. Fetching one can return the
    template shell, whose title is something like `page_title` or `{{title}}`
    rather than the role. Greenhouse does this.
    """
    stripped = title.strip()
    if "{{" in stripped or "}}" in stripped or "%s" in stripped:
        return True
    # A single lowercase snake_case or kebab-case token is a variable name,
    # not a title a human wrote.
    return bool(re.fullmatch(r"[a-z]+([_-][a-z]+)+", stripped))


def company_from_url(url):
    """A readable fallback name taken from the host."""
    host = urlsplit(url).netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    # boards.greenhouse.io/acme -> prefer the path segment over the board's name
    parts = [p for p in urlsplit(url).path.split("/") if p]
    if host.split(".")[0] in {"boards", "jobs", "job-boards", "apply"} and parts:
        return parts[0]
    return host.split(".")[0]


def find_duplicate(entries, normalized, company, title):
    """Return the first entry that looks like the same posting, else None."""
    for entry in entries:
        if entry.get("normalized") == normalized:
            return entry
    if company and title:
        for entry in entries:
            if (
                entry.get("company", "").lower() == company.lower()
                and entry.get("title", "").lower() == title.lower()
            ):
                return entry
    return None


def next_id(entries):
    return max((entry.get("id", 0) for entry in entries), default=0) + 1


def looks_like_host(host):
    """A bare hostname: no spaces, at least one dot, nothing empty."""
    if not host or " " in host:
        return False
    labels = host.split(":")[0].split(".")
    return len(labels) > 1 and all(labels)


def cmd_add(args):
    url = args.url.strip()
    if not urlsplit(url).scheme:
        url = "https://" + url
    if not looks_like_host(urlsplit(url).netloc):
        raise SystemExit(
            f"'{args.url}' does not look like a URL. "
            "Expected something like https://example.com/careers/analyst"
        )

    entries = load_entries()
    normalized = normalize_url(url)

    title = args.title or fetch_title(url)
    unreachable = args.title is None and title is None
    company = args.company or company_from_url(url)

    duplicate = find_duplicate(entries, normalized, company, title)
    if duplicate:
        print(
            f"Already logged {duplicate['added']} as \"{duplicate['status']}\" "
            f"(#{duplicate['id']}) - {duplicate['company']}, {duplicate['title']}"
        )
        return 0

    entry = {
        "id": next_id(entries),
        "url": url,
        "normalized": normalized,
        "company": company,
        "title": title or "(title unavailable)",
        "status": "saved",
        "added": date.today().isoformat(),
    }
    entries.append(entry)
    save_entries(entries)

    if unreachable:
        print(f"Could not read {urlsplit(url).netloc}; logged without a title.")
    print(f"Added #{entry['id']}: {entry['company']} - {entry['title']}")
    return 0


def cmd_list(args):
    entries = load_entries()
    if args.status:
        entries = [e for e in entries if e.get("status") == args.status]

    if not entries:
        where = f" with status '{args.status}'" if args.status else ""
        print(f"Nothing logged yet{where}. Add one with: jobs.py add <url>")
        return 0

    for entry in sorted(entries, key=lambda e: (e.get("added", ""), e.get("id", 0)), reverse=True):
        print(
            f"#{entry['id']:<4} {entry.get('added', '?'):<12} "
            f"{entry.get('status', '?'):<13} {entry.get('company', '?')} - "
            f"{entry.get('title', '?')}"
        )
    print(f"\n{len(entries)} logged.")
    return 0


def cmd_status(args):
    if args.state not in STATES:
        raise SystemExit(
            f"'{args.state}' is not a status. Use one of: {', '.join(STATES)}"
        )

    entries = load_entries()
    for entry in entries:
        if entry.get("id") == args.id:
            previous = entry.get("status", "?")
            entry["status"] = args.state
            save_entries(entries)
            print(f"#{args.id}: {previous} -> {args.state}")
            return 0

    raise SystemExit(f"No entry #{args.id}. Run 'jobs.py list' to see what is logged.")


def build_parser():
    parser = argparse.ArgumentParser(
        prog="jobs.py", description="Log job postings and flag duplicates."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    add = subparsers.add_parser("add", help="log a posting")
    add.add_argument("url")
    add.add_argument("--company", help="override the company name")
    add.add_argument("--title", help="override the role title")
    add.set_defaults(func=cmd_add)

    listing = subparsers.add_parser("list", help="show what is logged")
    listing.add_argument("--status", choices=STATES, help="show only this status")
    listing.set_defaults(func=cmd_list)

    status = subparsers.add_parser("status", help="change an entry's status")
    status.add_argument("id", type=int)
    status.add_argument("state", help=f"one of: {', '.join(STATES)}")
    status.set_defaults(func=cmd_status)

    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
