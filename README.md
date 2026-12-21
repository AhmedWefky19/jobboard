# JobBoard - a job listing aggregator

Pull real job postings from a free public API, store them in SQLite, and search them
from the terminal or from a web page built to be looked at.

![The JobBoard home page: hero with live counters, filter bar and analytics](docs/screenshot.png)

## What it does

- Downloads postings from the [Arbeitnow job board API](https://www.arbeitnow.com/api/job-board-api).
  It is public, needs no API key, and updates hourly.
- Normalises each posting: strips the HTML from the description, turns the Unix
  timestamp into a UTC datetime, and cleans the tag list.
- Stores everything in one SQLite file. Re-running `fetch` upserts on the posting
  slug, so a second run refreshes rows instead of duplicating them.
- Filters by keyword (every word must appear somewhere), location, company, and
  remote / on-site.
- Shows the results as a paginated web page with a filter form, or as a table in
  the terminal.
- Exports the current filter to CSV or JSON.
- Has 118 automated tests that run on Linux, Windows and macOS in GitHub Actions.

## Quick start

You need Python 3.10 or newer. Nothing else, and no API key.

### Windows (PowerShell)

```powershell
cd C:\Users\YOURNAME\Desktop\job-aggregator
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m jobboard fetch
python -m jobboard list --keyword python --remote
python -m jobboard serve
```

Then open <http://127.0.0.1:5000> in a browser.

If PowerShell refuses to run `Activate.ps1`, either run this once in the same
window:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

or use Command Prompt instead of PowerShell:

```bat
.venv\Scripts\activate.bat
```

### macOS and Linux

```bash
cd job-aggregator
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m jobboard fetch
python -m jobboard list --keyword python --remote
python -m jobboard serve
```

## The web interface

`python -m jobboard serve` renders the same filters as the CLI, in a dark, glassy
interface that reads well on a laptop and on a phone:

- **A hero with the live numbers.** Postings, companies, remote roles and cities are
  counted from SQLite on every request and count up once on load.
- **A sticky filter bar.** Keyword, location, company, work mode and sort stay in
  reach while the results scroll underneath, and active filters appear as chips you
  can drop one by one.
- **Job cards that answer the pointer.** Each card lifts slightly and follows the
  cursor with a soft spotlight. Title, company, place, age, tags and a link to the
  original ad are all inside the card.
- **An analytics strip built from the same SQLite file.** Top companies, the share
  of remote roles and the most common tags, drawn as animated bars instead of a
  chart library. Click a tag to search for it.
- **States that are designed, not default.** A staggered reveal for the results, a
  thin progress line while the next result set loads, a reading-progress bar on the
  detail page, and an empty state that suggests the tags people search for.
- **Responsive and keyboard friendly.** One column down to 360 px, visible focus
  rings, a skip link, semantic headings, and `prefers-reduced-motion` turns every
  animation off.

Nothing is built or bundled: one Jinja template, one CSS file and about eighty lines
of vanilla JavaScript, served by Flask. `python -m jobboard serve` is still the only
command you need.

<p align="center">
  <img src="docs/screenshot-phone.png" width="300" alt="The same page on a phone">
  <img src="docs/screenshot-detail.png" width="620" alt="A job detail page">
</p>

## Usage

Every command is a subcommand of `python -m jobboard`, so nothing has to be
installed globally and no `Scripts` directory has to be on your PATH.

### `fetch` - download postings

```console
$ python -m jobboard fetch
  page 1: 300 postings so far
  page 2: 600 postings so far
  ...
Fetched 1500 postings from 5 page(s) in 2.4s - 1500 new, 0 updated, 0 skipped
Database: /home/me/job-aggregator/jobs.db (1500 postings stored)
```

`--pages N` stops after N API pages (300 postings each). Leave it out to read
every page. `--quiet` hides the per-page progress. If the API is unreachable the
command prints the reason, exits with code 1, and leaves the existing database
untouched.

### `list` - search from the terminal

```console
$ python -m jobboard list --keyword python --remote --limit 5
Posted      Title                                           Company           Location  Remote
----------  ----------------------------------------------  ----------------  --------  ------
2026-12-21  Senior IT Systems Engineer (Linux)              noris network AG  Berlin    yes
2026-12-20  Full-Stack Engineer (Backend Leaning) - Pay...  ElevenLabs        Remote    yes

Showing 1-5 of 17 (page 1 of 4)
```

Filters: `--keyword`, `--location`, `--company`, `--remote`, `--onsite`,
`--sort newest|oldest|title|company`, `--limit`, `--page`.

### `stats` - what is in the database

```console
$ python -m jobboard stats
Database       : /home/me/job-aggregator/jobs.db
Postings       : 1500
Companies      : 663
Remote-friendly: 82 (5%)
Newest posting : 2026-12-21T15:01:05Z
Oldest posting : 2026-12-15T12:51:29Z
Top locations  : Paris, London, Berlin, Munich, Zürich

Last sync      : 2026-12-21T16:07:01Z - 1500 fetched, 1500 new, 0 updated
```

### `export` - CSV or JSON

```console
$ python -m jobboard export --keyword data --format csv --output data_jobs.csv
Wrote 47 postings to data_jobs.csv
```

### `serve` - the web page

```console
$ python -m jobboard serve
Serving on http://127.0.0.1:5000  (database: /home/me/job-aggregator/jobs.db)
```

`--port`, `--host`, `--per-page` and `--debug` are available. `GET /healthz`
returns a small JSON health check.

## How filtering behaves

- **Keyword**: the input is split on spaces and every word must match at least
  one of title, company, location, tags, or description (case-insensitive). So
  `python backend` is narrower than `python`.
- **Location** and **company**: case-insensitive substring match, so `ber` finds
  `Berlin`.
- **Work mode**: `remote=1` keeps only postings the source marks remote,
  `remote=0` keeps only the rest, empty means both.
- **LIKE wildcards are escaped**, so searching for `100%` does not match
  everything, and `_` is a literal underscore.
- All values reach SQLite as bound parameters. The only strings placed into the
  SQL text are the ORDER BY fragments from a fixed dictionary.

## Configuration

| Setting | Default | Meaning |
| --- | --- | --- |
| `--db PATH` | `jobs.db` | Database file for this command |
| `JOBBOARD_DB` | `jobs.db` | Default database file when `--db` is omitted |

The database is created on first use, including any missing parent directory.

## Deploy (free, on Render)

The app runs as-is on [Render](https://render.com)'s free web service plan:

**Live demo:** https://jobboard-xxxx.onrender.com <!-- replace with the URL Render gives you -->

Everything the deploy needs is in the repository:

| File | Why |
| --- | --- |
| `wsgi.py` | Exposes the Flask app as `app` for gunicorn (`create_app()` is a factory, so there is no importable `app` otherwise) |
| `requirements-prod.txt` | `requirements.txt` plus gunicorn, installed at build time |
| `render.yaml` | Blueprint: Python web service, free plan, build and start commands, `/healthz` health check |
| `scripts/render-start.sh` | Seeds the database when it is empty, then starts gunicorn on `$PORT` |

Render's disk is ephemeral and `jobs.db` is git-ignored, so a fresh container starts
empty. `scripts/render-start.sh` therefore fetches two API pages (600 postings) on
first boot and then execs:

```console
gunicorn wsgi:app --bind 0.0.0.0:$PORT --workers 2 --threads 4
```

The seed is safe to repeat: it only runs when the `jobs` table is empty, it is capped
by `timeout 90`, the API client retries with a backoff and treats HTTP 429 as
retryable, and a failed seed still lets the server start (the page then shows its
empty state). A restart re-seeds, because the SQLite file does not survive it.

| Environment variable | Default | Meaning |
| --- | --- | --- |
| `PORT` | set by Render (`10000`) | Port gunicorn binds to |
| `JOBBOARD_DB` | `jobs.db` | Where the SQLite file lives |
| `WEB_CONCURRENCY` | `2` | gunicorn workers |
| `JOBBOARD_SEED_PAGES` | `2` | API pages fetched on first boot |
| `JOBBOARD_SEED_TIMEOUT` | `90` | Seconds the seed may take before it is abandoned |

### First deploy, click by click

1. Push this repository to GitHub with `render.yaml` at the root.
2. Sign in at <https://dashboard.render.com> and connect the GitHub account that owns the repo.
3. **New +** (top right) -> **Blueprint**.
4. Pick the `AhmedWefky19/jobboard` repository -> **Connect**.
5. Blueprint name `jobboard`, branch `main` (Render pre-fills both from `render.yaml`) -> **Apply**.
6. Wait for the build to finish (2-4 minutes); the service shows **Live** and the URL
   `https://jobboard-xxxx.onrender.com` appears at the top of the service page.
7. Open the URL. The seed ran during the deploy, so the counters and job cards are
   already filled.

Free services sleep after 15 minutes without traffic, so the first visit afterwards
takes 30-60 seconds to wake. Nothing else is limited: no card, no cost.

### Deploying without the blueprint

If you prefer to click through the service form instead of the blueprint:

- **New +** -> **Web Service** -> pick the repo
- Runtime **Python 3**, Build command `pip install -r requirements-prod.txt`,
  Start command `bash scripts/render-start.sh`, Instance type **Free**,
  Health check path `/healthz`

## Architecture

```
Arbeitnow API (JSON)
        |
        v
client.ArbeitnowClient   retries, timeouts, pagination, parsing
        |
        v
models.Job               one normalised posting (frozen dataclass)
        |
        v
service.ingest           fetch all pages, then upsert once
        |
        v
storage.JobStore         SQLite: jobs table + sync_runs audit table
        |
        v
queries.search_jobs      JobFilter -> WHERE / ORDER BY / LIMIT
        |
        +--> cli.py   table output, CSV/JSON export
        +--> web.py   Flask page with the same filters
```

| Module | Responsibility |
| --- | --- |
| `jobboard/client.py` | HTTP access: one request per page, 3 attempts, linear backoff, `ApiError` on failure |
| `jobboard/models.py` | `Job` dataclass and `Job.from_api_record`, the only place that knows the API's field names |
| `jobboard/text.py` | HTML to plain text, whitespace collapsing, shortening |
| `jobboard/storage.py` | Schema, upsert, indexes, sync log, summary queries |
| `jobboard/queries.py` | `JobFilter` plus parameterised search and paging |
| `jobboard/analytics.py` | Aggregates for the dashboard strip: companies, tags, places, remote share |
| `jobboard/service.py` | Orchestrates one ingestion run and returns a report |
| `jobboard/cli.py` | Argument parsing and the five commands |
| `jobboard/web.py` | Flask app factory, blueprint, templates, CSS and JavaScript |

Decisions worth knowing about:

- **Upsert on the posting slug.** The API has no stable numeric id, but the slug
  is stable per posting, so it is the primary key. `first_seen_at` is written
  once, `last_seen_at` on every run, which makes re-runs cheap and auditable.
- **The dashboard numbers come from SQL, not from the page.**
  `analytics.board_analytics` runs the same grouped queries the CLI's `stats` uses, so
  the strip and the terminal can never disagree.
- **One connection per request in the web app.** SQLite connections are bound to
  the thread that created them, and Flask serves requests on several threads, so
  the app opens a store per request and closes it on teardown.
- **WAL is best effort.** It is enabled for speed but allowed to fail, because
  synced folders (OneDrive, some network drives) reject it.
- **Failures stay visible.** A network error exits non-zero and prints the reason
  instead of writing an empty database; broken API records are counted as
  `skipped` rather than crashing the run.

## Tests

```console
$ python -m pip install -r requirements-dev.txt
$ python -m pytest -q
........................................................................ [ 76%]
......................                                                   [100%]
118 passed in 0.80s
```

The suite covers HTML stripping, record parsing, retries and API errors,
pagination, the upsert and its counters, every filter and sort, paging edges,
the CSV/JSON export, the CLI exit codes, and the web routes including HTML
escaping. The dashboard has its own tests for the aggregates, and the pages are
tested for the counters, the analytics panels, the filter chips, the empty state
and the detail layout. No test touches the network: a fake session and a fake API
client stand in for the real one.

## Continuous integration

`.github/workflows/tests.yml` runs `python -m pytest -q` on Ubuntu, Windows and
macOS for Python 3.10 to 3.13 on every push and pull request.

## Data source and terms

The postings come from the free [Arbeitnow](https://www.arbeitnow.com) job board
API. Their terms ask callers to be gentle and to link back to the site, so this
project sends an identifying User-Agent, uses a timeout on every request,
retries with a backoff instead of hammering the endpoint, and credits the source
in the page footer. Use `--pages` while experimenting. Nothing is scraped, and
no credentials are used anywhere.

## Project structure

```
job-aggregator/
├── jobboard/              the package
│   ├── cli.py             command line entry point
│   ├── web.py             Flask app
│   ├── client.py          API client
│   ├── models.py          Job dataclass
│   ├── storage.py         SQLite layer
│   ├── queries.py         filtering and paging
│   ├── service.py         ingestion orchestration
│   ├── text.py            HTML to text
│   ├── formatting.py      dates and "3 h ago"
│   ├── analytics.py       dashboard aggregates
│   ├── templates/         Jinja templates
│   └── static/            style.css and app.js
├── tests/                 118 tests and a sample API payload
├── docs/                  the screenshots above
├── wsgi.py                WSGI entry point for gunicorn
├── scripts/render-start.sh  seed-if-empty + gunicorn (used by Render)
├── render.yaml            Render blueprint (free plan)
├── .github/workflows/tests.yml
├── requirements.txt
├── requirements-dev.txt
├── requirements-prod.txt  requirements.txt + gunicorn
├── pyproject.toml
└── README.md
```

## Possible next steps

- A `--watch` mode that re-runs `fetch` on a timer.
- SQLite FTS5 instead of `LIKE` once the table grows past a few hundred thousand rows.
- Saved searches that email new matches.
- A second data source behind the same `Job` model, to show the parser is not
  tied to one API.

## License

MIT. See [LICENSE](LICENSE).
