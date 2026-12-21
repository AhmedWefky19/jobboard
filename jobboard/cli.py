"""Command line interface: fetch, list, stats, export, serve."""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from pathlib import Path
from typing import Sequence

from . import __version__
from .client import ApiError, ArbeitnowClient
from .formatting import format_date
from .queries import DEFAULT_SORT, SORTS, JobFilter, search_all, search_jobs
from .service import ingest
from .storage import JobStore
from .text import shorten

DEFAULT_DB = "jobs.db"


def default_db_path() -> str:
    """The database path: $JOBBOARD_DB if set, otherwise ./jobs.db."""
    return os.environ.get("JOBBOARD_DB", DEFAULT_DB)


def build_client() -> ArbeitnowClient:
    """Separate function so tests can swap in a fake API client."""
    return ArbeitnowClient()


def _open_store(args: argparse.Namespace) -> JobStore:
    store = JobStore(getattr(args, "db", None) or default_db_path())
    store.init_schema()
    return store


def _add_common(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--db",
        default=None,
        help=f"path to the SQLite file (default: {DEFAULT_DB}, or $JOBBOARD_DB)",
    )


def _add_filters(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("-k", "--keyword", default="", help="words to look for")
    parser.add_argument("-l", "--location", default="", help="city, e.g. Berlin")
    parser.add_argument("-c", "--company", default="", help="company name")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--remote", dest="remote", action="store_true", default=None,
                       help="only remote-friendly postings")
    group.add_argument("--onsite", dest="remote", action="store_false",
                       help="only postings that are not marked remote")
    parser.add_argument("--sort", choices=sorted(SORTS), default=DEFAULT_SORT,
                        help=f"result order (default: {DEFAULT_SORT})")


def _filter_from_args(args: argparse.Namespace) -> JobFilter:
    return JobFilter(
        keyword=args.keyword or "",
        location=args.location or "",
        company=args.company or "",
        remote=args.remote,
        sort=args.sort,
        page=getattr(args, "page", 1),
        per_page=getattr(args, "limit", 20),
    )


def render_table(rows: list[list[str]], headers: list[str]) -> str:
    """Render a simple aligned text table."""
    widths = [len(h) for h in headers]
    for row in rows:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], len(cell))

    def line(cells: list[str]) -> str:
        return "  ".join(cell.ljust(widths[i]) for i, cell in enumerate(cells)).rstrip()

    out = [line(headers), line(["-" * w for w in widths])]
    out.extend(line(row) for row in rows)
    return "\n".join(out)


# -- commands ------------------------------------------------------------
def cmd_fetch(args: argparse.Namespace) -> int:
    store = _open_store(args)
    try:
        client = build_client()
        if args.pages is not None and args.pages < 1:
            print("error: --pages must be 1 or more", file=sys.stderr)
            return 2

        def progress(page_number: int, fetched: int) -> None:
            if not args.quiet:
                print(f"  page {page_number}: {fetched} postings so far", file=sys.stderr)

        report = ingest(store, client, max_pages=args.pages, progress=progress)
        print(f"Fetched {report.summary()}")
        print(f"Database: {Path(store.db_path).resolve()} ({store.count()} postings stored)")
        return 0
    except ApiError as exc:
        print(f"error: {exc}", file=sys.stderr)
        print("hint: check your internet connection and try again", file=sys.stderr)
        return 1
    finally:
        store.close()


def cmd_list(args: argparse.Namespace) -> int:
    store = _open_store(args)
    try:
        result = search_jobs(store, _filter_from_args(args))
        if result.total == 0:
            print("No postings matched. Try a wider search, or run: python -m jobboard fetch")
            return 0

        rows = [
            [
                format_date(job.posted_at),
                shorten(job.title, 46),
                shorten(job.company, 24) or "-",
                shorten(job.location, 18) or "-",
                "yes" if job.remote else "",
            ]
            for job in result.jobs
        ]
        print(render_table(rows, ["Posted", "Title", "Company", "Location", "Remote"]))
        print()
        print(
            f"Showing {result.first_index}-{result.last_index} of {result.total} "
            f"(page {result.page} of {result.pages})"
        )
        return 0
    finally:
        store.close()


def cmd_stats(args: argparse.Namespace) -> int:
    store = _open_store(args)
    try:
        summary = store.summary()
        if summary["total"] == 0:
            print("The database is empty. Run: python -m jobboard fetch")
            return 0

        remote_share = 100 * summary["remote_jobs"] / summary["total"]
        print(f"Database       : {Path(store.db_path).resolve()}")
        print(f"Postings       : {summary['total']}")
        print(f"Companies      : {summary['companies']}")
        print(f"Remote-friendly: {summary['remote_jobs']} ({remote_share:.0f}%)")
        print(f"Newest posting : {summary['newest']}")
        print(f"Oldest posting : {summary['oldest']}")

        locations = store.top_locations(5)
        if locations:
            print("Top locations  : " + ", ".join(locations))

        last = store.last_sync()
        if last:
            print()
            print(
                f"Last sync      : {last['finished_at']} - {last['fetched']} fetched, "
                f"{last['inserted']} new, {last['updated']} updated"
            )
        return 0
    finally:
        store.close()


def cmd_export(args: argparse.Namespace) -> int:
    store = _open_store(args)
    try:
        jobs = search_all(store, _filter_from_args(args))
        if not jobs:
            print("Nothing to export: no postings matched.", file=sys.stderr)
            return 1

        output = Path(args.output)
        if output.parent and str(output.parent) not in ("", "."):
            output.parent.mkdir(parents=True, exist_ok=True)

        if args.format == "json":
            payload = [
                {
                    "slug": job.slug,
                    "title": job.title,
                    "company": job.company,
                    "location": job.location,
                    "remote": job.remote,
                    "url": job.url,
                    "tags": list(job.tags),
                    "posted_at": job.posted_at.isoformat(),
                }
                for job in jobs
            ]
            output.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        else:
            with output.open("w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(["slug", "title", "company", "location", "remote", "posted_at", "url"])
                for job in jobs:
                    writer.writerow([
                        job.slug, job.title, job.company, job.location,
                        "yes" if job.remote else "no",
                        format_date(job.posted_at), job.url,
                    ])

        print(f"Wrote {len(jobs)} postings to {output}")
        return 0
    finally:
        store.close()


def cmd_serve(args: argparse.Namespace) -> int:
    from .web import create_app  # imported lazily so the CLI works without Flask installed

    db_path = args.db or default_db_path()
    app = create_app(db_path=db_path, per_page=args.per_page)
    print(f"Serving on http://{args.host}:{args.port}  (database: {Path(db_path).resolve()})")
    print("Press Ctrl+C to stop.")
    app.run(host=args.host, port=args.port, debug=args.debug)
    return 0


# -- parser --------------------------------------------------------------
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="jobboard",
        description="Collect job postings from a public API, store them in SQLite, search them.",
    )
    parser.add_argument("--version", action="version", version=f"jobboard {__version__}")
    subparsers = parser.add_subparsers(dest="command", required=True, metavar="command")

    fetch = subparsers.add_parser("fetch", help="download postings from the API")
    fetch.add_argument("-p", "--pages", type=int, default=None,
                       help="how many API pages to read (default: all)")
    fetch.add_argument("-q", "--quiet", action="store_true", help="no progress output")
    _add_common(fetch)
    fetch.set_defaults(func=cmd_fetch)

    listing = subparsers.add_parser("list", help="search the stored postings")
    _add_filters(listing)
    listing.add_argument("-n", "--limit", type=int, default=20, help="rows per page (default: 20)")
    listing.add_argument("--page", type=int, default=1, help="page number (default: 1)")
    _add_common(listing)
    listing.set_defaults(func=cmd_list)

    stats = subparsers.add_parser("stats", help="show what is in the database")
    _add_common(stats)
    stats.set_defaults(func=cmd_stats)

    export = subparsers.add_parser("export", help="write matching postings to a file")
    _add_filters(export)
    export.add_argument("-f", "--format", choices=["csv", "json"], default="csv")
    export.add_argument("-o", "--output", default="jobs_export.csv", help="output file")
    _add_common(export)
    export.set_defaults(func=cmd_export)

    serve = subparsers.add_parser("serve", help="start the web interface")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=5000)
    serve.add_argument("--per-page", type=int, default=10, dest="per_page")
    serve.add_argument("--debug", action="store_true", help="Flask debug mode")
    _add_common(serve)
    serve.set_defaults(func=cmd_serve)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args) or 0)


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
