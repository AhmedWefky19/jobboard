"""The scoring itself: TF-IDF vectors, cosine similarity and the terms behind it."""

from datetime import datetime, timezone

import pytest

from jobboard.matching import CvError, clean_cv_text, posting_text, rank_jobs
from jobboard.models import Job
from jobboard.storage import JobStore

PYTHON_CV = """\
Backend developer. Python, Flask, REST APIs, SQLAlchemy, PostgreSQL, Docker and
Linux. Wrote pytest suites for every service I shipped.
"""

DESIGN_CV = """\
Product designer. Figma, design systems, user research, prototyping and
usability testing for mobile applications.
"""

CHEF_CV = """\
Pastry chef de partie. Kitchen brigade, bread baking, dessert plating, stock
rotation and hygiene certificates.
"""


def _titles(result) -> list[str]:
    return [match.job.title for match in result.matches]


def test_python_cv_ranks_the_python_posting_first(seeded_store):
    result = rank_jobs(seeded_store, PYTHON_CV)

    assert result.matches
    assert result.matches[0].job.slug == "python-engineer-berlin"


def test_designer_cv_ranks_the_design_posting_first(seeded_store):
    result = rank_jobs(seeded_store, DESIGN_CV)

    assert result.matches[0].job.slug == "product-designer-munich"


def test_scores_are_percentages_and_sorted(seeded_store):
    result = rank_jobs(seeded_store, PYTHON_CV)
    scores = [match.score for match in result.matches]

    assert all(0 < score <= 100 for score in scores)
    assert scores == sorted(scores, reverse=True)


def test_a_cv_with_nothing_in_common_matches_nothing(seeded_store):
    result = rank_jobs(seeded_store, CHEF_CV)

    assert result.is_empty
    assert result.postings == 5


def test_shared_terms_never_exceed_the_score(seeded_store):
    result = rank_jobs(seeded_store, PYTHON_CV)

    for match in result.matches:
        contribution = sum(term.weight for term in match.terms)
        # the score is rounded to one decimal, so allow half of that step
        assert contribution <= match.score / 100 + 5e-4


def test_the_terms_add_up_to_the_cosine(seeded_store):
    """Every posting shares few enough terms to be listed, so the parts are the whole."""
    result = rank_jobs(seeded_store, DESIGN_CV)
    best = result.matches[0]

    assert sum(term.weight for term in best.terms) == pytest.approx(best.score / 100, abs=5e-4)


def test_terms_come_from_both_sides(seeded_store):
    result = rank_jobs(seeded_store, PYTHON_CV)

    for match in result.matches:
        haystack = posting_text(match.job).lower()
        for term in match.terms:
            assert all(word in haystack for word in term.term.split())


def test_terms_are_ordered_by_what_they_added(seeded_store):
    weights = [term.weight for term in rank_jobs(seeded_store, PYTHON_CV).matches[0].terms]

    assert weights == sorted(weights, reverse=True)


def test_coverage_counts_the_cv_key_terms_a_posting_contains(seeded_store):
    match = rank_jobs(seeded_store, PYTHON_CV).matches[0]

    assert 0 < match.coverage <= match.key_terms


def test_an_identical_text_scores_one_hundred(store):
    job = Job(
        slug="rust",
        title="Rust Engineer",
        company="Crab",
        location="Berlin",
        remote=True,
        url="",
        description="Ownership, the borrow checker, Cargo and async runtimes.",
        tags=("Rust",),
        posted_at=datetime(2026, 12, 20, tzinfo=timezone.utc),
    )
    store.upsert_many([job])

    result = rank_jobs(store, posting_text(job))

    assert result.matches[0].score == pytest.approx(100.0, abs=0.1)


def test_the_limit_is_respected(seeded_store):
    assert len(rank_jobs(seeded_store, PYTHON_CV, limit=2).matches) == 2
    assert len(rank_jobs(seeded_store, PYTHON_CV, limit=1).matches) == 1


def test_an_empty_database_has_nothing_to_rank(store):
    result = rank_jobs(store, PYTHON_CV)

    assert result.is_empty
    assert result.postings == 0


def test_a_short_cv_is_refused(seeded_store):
    with pytest.raises(CvError):
        rank_jobs(seeded_store, "python")
    with pytest.raises(CvError):
        rank_jobs(seeded_store, "   ")


def test_clean_cv_text_collapses_whitespace():
    text = clean_cv_text("Python\tdeveloper, backend\n\n\n\nBerlin   -  remote friendly")

    assert text == "Python developer, backend\n\nBerlin - remote friendly"


def test_posting_text_carries_title_tags_and_description(seeded_store):
    job = seeded_store.get("python-engineer-berlin")
    text = posting_text(job)

    assert "Senior Python Engineer" in text
    assert "Backend" in text
    assert "Build APIs in Python." in text


def test_ranks_against_a_supplied_job_list_without_touching_the_table(store):
    jobs = [
        Job(
            slug="only",
            title="Data Analyst",
            company="C",
            location="L",
            remote=False,
            url="",
            description="SQL, dashboards and reporting in Python.",
            posted_at=datetime(2026, 12, 20, tzinfo=timezone.utc),
        )
    ]

    result = rank_jobs(store, PYTHON_CV, jobs=jobs)

    assert result.postings == 1
    assert _titles(result) == ["Data Analyst"]


def test_an_empty_store_and_a_job_list_is_not_a_crash(store):
    assert rank_jobs(store, PYTHON_CV, jobs=[]).is_empty
