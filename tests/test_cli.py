import csv
import json

import pytest

import jobboard.cli as cli
from jobboard.client import ApiError, Page
from jobboard.storage import JobStore


class FakeClient:
    def __init__(self, jobs, error=None):
        self.jobs = jobs
        self.error = error

    def iter_pages(self, max_pages=None):
        if self.error is not None:
            raise self.error
        yield Page(number=1, jobs=tuple(self.jobs), skipped=0, has_next=False)


def test_render_table_produces_aligned_columns():
    table = cli.render_table([["a", "bb"], ["ccc", "d"]], ["h1", "h2"])
    lines = table.splitlines()

    assert len(lines) == 4  # header, separator, two rows
    assert lines[0].startswith("h1")
    assert "ccc" in lines[3]


def test_default_db_path_uses_environment(monkeypatch):
    monkeypatch.setenv("JOBBOARD_DB", "/tmp/custom.db")
    assert cli.default_db_path() == "/tmp/custom.db"

    monkeypatch.delenv("JOBBOARD_DB")
    assert cli.default_db_path() == "jobs.db"


def test_fetch_stores_postings(monkeypatch, tmp_path, sample_jobs, capsys):
    db = tmp_path / "jobs.db"
    monkeypatch.setattr(cli, "build_client", lambda: FakeClient(sample_jobs))

    code = cli.main(["fetch", "--db", str(db), "--quiet"])
    out = capsys.readouterr()

    assert code == 0
    assert "Fetched 5 postings" in out.out
    with JobStore(db) as store:
        assert store.count() == 5


def test_fetch_reports_api_errors(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(cli, "build_client", lambda: FakeClient([], error=ApiError("upstream down")))

    code = cli.main(["fetch", "--db", str(tmp_path / "jobs.db"), "--quiet"])
    captured = capsys.readouterr()

    assert code == 1
    assert "upstream down" in captured.err


def test_fetch_rejects_zero_pages(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(cli, "build_client", lambda: FakeClient([]))

    code = cli.main(["fetch", "--db", str(tmp_path / "jobs.db"), "--pages", "0", "--quiet"])

    assert code == 2
    assert "1 or more" in capsys.readouterr().err


def seed(db_path, sample_jobs):
    with JobStore(db_path) as store:
        store.upsert_many(sample_jobs)


def test_list_prints_a_table(tmp_path, sample_jobs, capsys):
    db = tmp_path / "jobs.db"
    seed(db, sample_jobs)

    code = cli.main(["list", "--db", str(db), "--limit", "3"])
    out = capsys.readouterr().out

    assert code == 0
    assert "Posted" in out and "Title" in out
    assert "Showing 1-3 of 5" in out


def test_list_filters_by_keyword_and_remote(tmp_path, sample_jobs, capsys):
    db = tmp_path / "jobs.db"
    seed(db, sample_jobs)

    cli.main(["list", "--db", str(db), "--keyword", "python", "--remote"])
    out = capsys.readouterr().out

    assert "Senior Python Engineer" in out
    assert "Data Engineer" not in out


def test_list_on_empty_database_suggests_fetch(tmp_path, capsys):
    code = cli.main(["list", "--db", str(tmp_path / "empty.db")])

    assert code == 0
    assert "python -m jobboard fetch" in capsys.readouterr().out


def test_stats_summarises_the_database(tmp_path, sample_jobs, capsys):
    db = tmp_path / "jobs.db"
    seed(db, sample_jobs)

    code = cli.main(["stats", "--db", str(db)])
    out = capsys.readouterr().out

    assert code == 0
    assert "Postings       : 5" in out
    assert "Remote-friendly: 2" in out


def test_export_csv(tmp_path, sample_jobs, capsys):
    db = tmp_path / "jobs.db"
    seed(db, sample_jobs)
    target = tmp_path / "out.csv"

    code = cli.main(["export", "--db", str(db), "--format", "csv", "--output", str(target)])

    assert code == 0
    with target.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 5
    assert rows[0]["title"]


def test_export_json(tmp_path, sample_jobs):
    db = tmp_path / "jobs.db"
    seed(db, sample_jobs)
    target = tmp_path / "out.json"

    cli.main(["export", "--db", str(db), "--format", "json", "--output", str(target)])

    payload = json.loads(target.read_text(encoding="utf-8"))
    assert len(payload) == 5
    assert {"slug", "title", "company", "posted_at"} <= set(payload[0])


def test_export_with_no_matches_fails(tmp_path, sample_jobs, capsys):
    db = tmp_path / "jobs.db"
    seed(db, sample_jobs)

    code = cli.main([
        "export", "--db", str(db), "--keyword", "cobol",
        "--output", str(tmp_path / "none.csv"),
    ])

    assert code == 1
    assert "Nothing to export" in capsys.readouterr().err


def test_missing_command_exits_with_usage_error():
    with pytest.raises(SystemExit) as excinfo:
        cli.main([])
    assert excinfo.value.code == 2
