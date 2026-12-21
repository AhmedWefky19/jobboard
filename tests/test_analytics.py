"""The aggregates behind the dashboard strip."""

from datetime import timedelta

from jobboard.analytics import board_analytics
from jobboard.storage import JobStore

from conftest import BASE_TIME, make_job


def test_counts_match_the_board(seeded_store):
    board = board_analytics(seeded_store)

    assert board.total == 5
    assert board.companies == 4
    assert board.remote_count == 2
    assert board.onsite_count == 3
    assert board.has_data is True


def test_remote_share_is_a_share_of_everything(seeded_store):
    board = board_analytics(seeded_store)

    assert board.remote_share == 2 / 5
    assert board.remote_percent == 40
    assert board.onsite_percent == 60


def test_top_companies_are_ordered_and_relative_to_the_biggest(seeded_store):
    board = board_analytics(seeded_store)
    labels = [bar.label for bar in board.top_companies]

    assert labels[0] == "Acme GmbH"
    assert board.top_companies[0].count == 2
    assert board.top_companies[0].percent == 100
    assert all(0 < bar.percent <= 100 for bar in board.top_companies)


def test_top_tags_count_each_posting_once(store):
    store.upsert_many([
        make_job(slug="a", tags=("Python", "Python", "SQL")),
        make_job(slug="b", tags=("Python",)),
        make_job(slug="c", tags=()),
    ])

    board = board_analytics(store)
    counted = {bar.label: bar.count for bar in board.top_tags}

    assert counted["Python"] == 2
    assert counted["SQL"] == 1
    assert board.top_tags[0].label == "Python"


def test_blank_labels_are_left_out(store):
    store.upsert_many([
        make_job(slug="a", company="", location=""),
        make_job(slug="b", company="Acme GmbH", location="Berlin"),
    ])

    board = board_analytics(store)

    assert [bar.label for bar in board.top_companies] == ["Acme GmbH"]
    assert [bar.label for bar in board.top_locations] == ["Berlin"]


def test_limit_caps_every_group(seeded_store):
    board = board_analytics(seeded_store, limit=1)

    assert len(board.top_companies) == 1
    assert len(board.top_tags) == 1
    assert len(board.top_locations) == 1


def test_fresh_count_uses_a_moving_window(seeded_store):
    recent = board_analytics(seeded_store, fresh_days=7, now=BASE_TIME + timedelta(hours=1))
    stale = board_analytics(seeded_store, fresh_days=1, now=BASE_TIME + timedelta(days=30))

    assert recent.fresh_count == 5
    assert stale.fresh_count == 0
    assert stale.fresh_percent == 0


def test_empty_board_is_safe(tmp_path):
    store = JobStore(tmp_path / "empty.db")
    store.init_schema()

    board = board_analytics(store)

    assert board.has_data is False
    assert board.total == 0
    assert board.remote_percent == 0
    assert board.onsite_percent == 0
    assert board.fresh_percent == 0
    assert board.top_companies == ()
    store.close()


def test_distinct_locations_are_counted(seeded_store):
    board = board_analytics(seeded_store)

    # Berlin, Munich, Hamburg, Cologne
    assert board.locations == 4
