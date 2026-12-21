"""Rank stored postings against a CV with TF-IDF and cosine similarity.

This is plain information retrieval, not a language model:

* every posting becomes one document: its title, its tags and its description;
* ``TfidfVectorizer`` turns those documents into sparse vectors, so a word that
  appears in every posting (``team``, ``work``) weighs almost nothing and a rare
  word (``pytorch``, ``kubernetes``) weighs a lot;
* the CV becomes a query vector in the same space, and the score is the cosine
  similarity between the query and each document, which is what the page shows
  as a percentage.

Because both sides are L2-normalised, the cosine is exactly the dot product, so
the per-term contributions we show under a match add up to the score itself.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable, Sequence

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import linear_kernel

from .models import Job
from .storage import JobStore, _row_to_job

#: Words that carry no signal in a CV or a posting, on top of scikit-learn's list.
_EXTRA_STOPWORDS = frozenset(
    """
    job jobs role roles work working works company companies team teams candidate
    candidates applicant applicants application apply applying position positions
    looking look join us our you your we are will would can also may more most
    new good great strong plus etc via per within across using use used year years
    experience experienced skills skill knowledge ability able including include
    wrote written worked responsible duties tasks various
    """.split()
)

#: Keeps C++, C#, Node.js and scikit-learn in one piece instead of splitting them.
_TOKEN_PATTERN = r"(?u)\b[A-Za-z][A-Za-z0-9+#._-]{1,}\b"

_MAX_CV_CHARS = 60_000
_MAX_TERMS_PER_MATCH = 8
_MAX_KEY_TERMS = 25
SUPPORTED_UPLOADS = (".pdf", ".docx", ".txt", ".md")
MAX_UPLOAD_BYTES = 5 * 1024 * 1024


class CvError(ValueError):
    """The CV could not be read or holds nothing worth matching."""


@dataclass(frozen=True)
class MatchTerm:
    """One keyword the CV and the posting share, and what it added to the score."""

    term: str
    weight: float  # share of the cosine similarity, 0..1


@dataclass(frozen=True)
class JobMatch:
    job: Job
    score: float  # cosine similarity as a percentage, 0..100
    terms: tuple[MatchTerm, ...]
    coverage: int  # how many of the CV's key terms the posting contains
    key_terms: int


@dataclass(frozen=True)
class MatchResult:
    matches: list[JobMatch]
    postings: int  # how many postings were compared
    cv_terms: int  # how many distinct terms the CV contributed
    limit: int

    @property
    def is_empty(self) -> bool:
        return not self.matches


def _build_vectorizer(max_df: float) -> TfidfVectorizer:
    return TfidfVectorizer(
        lowercase=True,
        strip_accents="unicode",
        stop_words="english",
        token_pattern=_TOKEN_PATTERN,
        ngram_range=(1, 2),
        sublinear_tf=True,
        min_df=1,
        max_df=max_df,
        max_features=100_000,
    )


def _vectorize(documents: list[str]) -> tuple[TfidfVectorizer, object]:
    """Fit TF-IDF on the postings.

    ``max_df`` drops boilerplate that sits in nearly every advert, but it also
    empties the vocabulary of a tiny database, so small corpora keep everything.
    """
    max_df = 0.85 if len(documents) >= 20 else 1.0
    for candidate in (max_df, 1.0):
        vectorizer = _build_vectorizer(candidate)
        try:
            matrix = vectorizer.fit_transform(documents)
        except ValueError:  # empty vocabulary: every term was pruned
            continue
        return vectorizer, matrix
    raise CvError("The stored postings have no text to compare a CV against.")


def posting_text(job: Job) -> str:
    """The text a posting contributes to the index: title, tags, description."""
    return "\n".join([job.title, " ".join(job.tags), job.description]).strip()


def clean_cv_text(raw: str) -> str:
    """Collapse whitespace and refuse a CV that is too short to score."""
    text = re.sub(r"[ \t\u00a0]+", " ", raw or "")
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if len(text) < 40:
        raise CvError("The CV is too short to compare with a posting (40 characters minimum).")
    return text[:_MAX_CV_CHARS]


def _is_signal(term: str) -> bool:
    """False for filler like "skills python" or "wrote" that says nothing about fit."""
    words = term.split()
    if not words or any(word in _EXTRA_STOPWORDS for word in words):
        return False
    return not all(word.isdigit() for word in words)


def _drop_extra_stopwords(terms: Iterable[str]) -> list[str]:
    return [term for term in terms if _is_signal(term)]


def _contains_words(haystack: str, needle: str) -> bool:
    return f" {needle} " in f" {haystack} "


def _collapse_terms(terms: list[MatchTerm]) -> list[MatchTerm]:
    """Keep "machine learning" instead of also showing "machine" and "learning".

    ``terms`` must already be sorted by weight, so the fuller phrase is kept.
    """
    kept: list[MatchTerm] = []
    for term in terms:
        if any(_contains_words(other.term, term.term) for other in kept):
            continue
        kept.append(term)
    return kept


#: Fitted indexes, keyed by database path and row count. A page load reuses one
#: instead of re-fitting TF-IDF over every posting (about 1.5 s for 900 postings).
_INDEX_CACHE: dict[tuple[str, int, str], tuple[TfidfVectorizer, object, list[Job]]] = {}
_CACHE_SIZE = 2


def clear_cache() -> None:
    """Forget cached indexes (used by tests and after a fresh import)."""
    _INDEX_CACHE.clear()


def _cache_key(store: JobStore) -> tuple[str, int, str]:
    row = store.conn.execute(
        "SELECT COUNT(*) AS n, MAX(last_seen_at) AS newest FROM jobs"
    ).fetchone()
    return (str(store.db_path), int(row["n"]), str(row["newest"] or ""))


def _cached_index(store: JobStore) -> tuple[TfidfVectorizer, object, list[Job]]:
    key = _cache_key(store)
    cached = _INDEX_CACHE.get(key)
    if cached is not None:
        return cached

    rows = store.conn.execute("SELECT * FROM jobs").fetchall()
    jobs = [_row_to_job(row) for row in rows]
    vectorizer, matrix = _vectorize([posting_text(job) for job in jobs])
    while len(_INDEX_CACHE) >= _CACHE_SIZE:
        _INDEX_CACHE.pop(next(iter(_INDEX_CACHE)))
    _INDEX_CACHE[key] = (vectorizer, matrix, jobs)
    return _INDEX_CACHE[key]


def rank_jobs(
    store: JobStore,
    cv_text: str,
    *,
    limit: int = 20,
    jobs: Sequence[Job] | None = None,
) -> MatchResult:
    """Score every stored posting against ``cv_text`` and return the best ones."""
    query_text = clean_cv_text(cv_text)
    limit = max(1, min(100, int(limit)))

    if jobs is None:
        if store.count() == 0:
            return MatchResult(matches=[], postings=0, cv_terms=0, limit=limit)
        vectorizer, documents, jobs = _cached_index(store)
        if not jobs:
            return MatchResult(matches=[], postings=0, cv_terms=0, limit=limit)
    else:
        if not jobs:
            return MatchResult(matches=[], postings=0, cv_terms=0, limit=limit)
        vectorizer, documents = _vectorize([posting_text(job) for job in jobs])

    query = vectorizer.transform([query_text])

    vocabulary = vectorizer.get_feature_names_out()
    query_row = query.tocoo()
    cv_weights = {int(col): float(val) for col, val in zip(query_row.col, query_row.data)}
    if not cv_weights:
        return MatchResult(matches=[], postings=len(jobs), cv_terms=0, limit=limit)

    key_columns = [
        col
        for col in sorted(cv_weights, key=cv_weights.get, reverse=True)
        if _is_signal(str(vocabulary[col]))
    ][:_MAX_KEY_TERMS]

    scores = linear_kernel(documents, query).ravel()
    order = scores.argsort()[::-1][:limit]

    matches: list[JobMatch] = []
    for index in order:
        cosine = float(scores[index])
        if cosine <= 0:
            continue
        row = documents.getrow(int(index)).tocoo()
        row_weights = {int(col): float(val) for col, val in zip(row.col, row.data)}
        shared = [
            MatchTerm(term=str(vocabulary[col]), weight=round(cv_weights[col] * row_weights[col], 6))
            for col in row_weights
            if col in cv_weights and _is_signal(str(vocabulary[col]))
        ]
        shared.sort(key=lambda term: term.weight, reverse=True)
        matched_keys = sum(1 for col in key_columns if col in row_weights)
        matches.append(
            JobMatch(
                job=jobs[int(index)],
                score=round(cosine * 100, 1),
                terms=tuple(_collapse_terms(shared)[:_MAX_TERMS_PER_MATCH]),
                coverage=matched_keys,
                key_terms=len(key_columns),
            )
        )

    return MatchResult(matches=matches, postings=len(jobs), cv_terms=len(cv_weights), limit=limit)


#: A made-up CV used by the "Use an example CV" link, so a visitor with no CV
#: handy can still see the page work. Nothing here is a real person.
EXAMPLE_CV = """\
AMIRA HASSAN
Junior Python Developer - Data and Backend
Berlin, Germany - amira.hassan@example.com

SUMMARY
Computer science student finishing a BSc in artificial intelligence. Two years of
building small Flask and FastAPI services, data pipelines in pandas, and machine
learning notebooks in scikit-learn.

SKILLS
Python, SQL, Flask, FastAPI, pandas, NumPy, scikit-learn, PostgreSQL, Docker, Git,
Linux, pytest, REST APIs, HTML, CSS, JavaScript, TypeScript, React

EXPERIENCE
Data Engineering Intern, Nordwind Analytics (2025)
Built ETL pipelines in Python and SQL, moved four million rows a day into
PostgreSQL, wrote pytest suites and Airflow DAGs.

Student assistant, university lab (2024)
Trained scikit-learn models for text classification, documented experiments in
Jupyter notebooks.

EDUCATION
BSc Artificial Intelligence, Delta University, expected 2027.

LANGUAGES
Arabic (native), English (fluent), German (B1).
"""
