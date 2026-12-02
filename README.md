# job-application-tracker

> Seniors applying to new-grad roles waste time re-checking listings they have
> already applied to or already dismissed. The smallest version is a command
> that takes a job posting URL and logs it to a file, flagging anything that
> duplicates a role already in the log.

A command-line tool that keeps one honest record of every role you have touched,
so you stop opening the same listing three times in a week.

## The problem

New-grad listings get reposted constantly. The same role appears under a
different URL, through a different job board, weeks apart, usually with a
tracking parameter stapled to the end. Without a record you re-read a posting
you already rejected, or apply to the same job twice.

## Prerequisites

Python 3.9 or newer. Nothing else — no pip install, no accounts, no network
except to read a posting's title.

Check yours:

```bash
python3 --version
```

## Run it

Clone the repo and run the script directly:

```bash
git clone https://github.com/kooey11/job-application-tracker.git
cd job-application-tracker
python3 jobs.py list
```

### Log a posting

```bash
python3 jobs.py add https://boards.greenhouse.io/anthropic
```

```text
Added #1: anthropic - Jobs at Anthropic
```

### Add the same posting again

```bash
python3 jobs.py add "https://www.boards.greenhouse.io/anthropic/?utm_source=linkedin"
```

```text
Already logged 2026-12-01 as "saved" (#1) - anthropic, Jobs at Anthropic
```

Same job, different URL. The tracking parameter, the `www.`, and the trailing
slash are all ignored when comparing.

### See what you have logged

```bash
python3 jobs.py list
```

```text
#2    2026-12-01   saved         example - Example Domain
#1    2026-12-01   applied       anthropic - Jobs at Anthropic

2 logged.
```

Filter by status with `--status applied`.

### Update a status

```bash
python3 jobs.py status 1 applied
```

```text
#1: saved -> applied
```

Valid statuses: `saved`, `applied`, `interviewing`, `rejected`, `offer`.

### Override what it guessed

The company and title come from the page. If a posting hides behind JavaScript
or a login, set them yourself:

```bash
python3 jobs.py add https://example.com/j/412 --company "Acme" --title "Data Analyst, New Grad"
```

## Settings

| Setting | Default | What it does |
| --- | --- | --- |
| `JOBS_FILE` | `~/.jobs.json` | Where the log is stored |

```bash
JOBS_FILE=./my-search.json python3 jobs.py list
```

## Run it in a container

```bash
podman build -t job-application-tracker .
```

```bash
mkdir -p ~/.job-tracker
podman run --rm -v "$HOME/.job-tracker:/data" job-application-tracker add https://example.com
podman run --rm -v "$HOME/.job-tracker:/data" job-application-tracker list
```

The volume keeps your log on your laptop rather than inside the container, at
`~/.job-tracker/jobs.json`. Mount the **directory**, not the file: a container
cannot replace a single bind-mounted file when saving.

## Run the tests

```bash
python3 -m unittest discover -s tests
```

16 tests covering URL normalization, duplicate detection, storage, and the
error paths.

## How duplicate detection works

Two checks, in order:

1. **Normalized URL.** Lowercase the host, drop `www.`, strip tracking
   parameters (`utm_*`, `src`, `ref`, `trk`, and others), sort what remains,
   and drop a trailing slash. `?id=123` is kept — that identifies the job.
2. **Company and title.** If a posting reappears on a different board under
   the same company and role, that counts as the same job.

## What it does not do

No web interface, no database, no accounts, no résumé tailoring, and no
scraping behind a login. See [SPEC.md](SPEC.md) for the full boundary.
