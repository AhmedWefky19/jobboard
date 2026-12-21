from jobboard.queries import JobFilter, search_all, search_jobs


def titles(result):
    return [job.title for job in result.jobs]


def test_empty_filter_returns_everything_newest_first(seeded_store):
    result = search_jobs(seeded_store, JobFilter())

    assert result.total == 5
    assert result.jobs[0].title == "Senior Python Engineer"


def test_keyword_matches_title_company_tags_and_description(seeded_store):
    by_title = search_jobs(seeded_store, JobFilter(keyword="designer"))
    by_tag = search_jobs(seeded_store, JobFilter(keyword="sql"))
    by_description = search_jobs(seeded_store, JobFilter(keyword="figma"))

    assert titles(by_title) == ["Product Designer"]
    assert sorted(titles(by_tag)) == ["Data Engineer"]
    assert titles(by_description) == ["Product Designer"]


def test_keyword_terms_are_combined_with_and(seeded_store):
    both = search_jobs(seeded_store, JobFilter(keyword="python backend"))
    only_python = search_jobs(seeded_store, JobFilter(keyword="python"))

    assert titles(both) == ["Senior Python Engineer"]
    assert only_python.total == 2


def test_keyword_is_case_insensitive(seeded_store):
    assert search_jobs(seeded_store, JobFilter(keyword="PYTHON")).total == 2


def test_keyword_without_matches(seeded_store):
    result = search_jobs(seeded_store, JobFilter(keyword="cobol"))

    assert result.total == 0
    assert result.jobs == []
    assert result.pages == 1


def test_like_wildcards_in_keyword_are_escaped(seeded_store):
    # Without escaping, "100%" would match every posting.
    result = search_jobs(seeded_store, JobFilter(keyword="100%"))

    assert titles(result) == ["Sales Manager 100% Remote"]


def test_location_filter(seeded_store):
    result = search_jobs(seeded_store, JobFilter(location="berlin"))

    assert result.total == 2
    assert {job.location for job in result.jobs} == {"Berlin"}


def test_company_filter(seeded_store):
    result = search_jobs(seeded_store, JobFilter(company="acme"))

    assert result.total == 2


def test_remote_true_filter(seeded_store):
    result = search_jobs(seeded_store, JobFilter(remote=True))

    assert result.total == 2
    assert all(job.remote for job in result.jobs)


def test_remote_false_filter(seeded_store):
    result = search_jobs(seeded_store, JobFilter(remote=False))

    assert result.total == 3
    assert all(not job.remote for job in result.jobs)


def test_combined_filters(seeded_store):
    result = search_jobs(seeded_store, JobFilter(keyword="python", location="Berlin", remote=False))

    assert titles(result) == ["Data Engineer"]


def test_sort_by_title(seeded_store):
    result = search_jobs(seeded_store, JobFilter(sort="title"))

    assert titles(result)[0] == "Data Engineer"


def test_sort_by_oldest(seeded_store):
    result = search_jobs(seeded_store, JobFilter(sort="oldest"))

    assert result.jobs[0].title == "Sales Manager 100% Remote"


def test_unknown_sort_falls_back_to_newest(seeded_store):
    result = search_jobs(seeded_store, JobFilter(sort="nonsense"))

    assert result.jobs[0].title == "Senior Python Engineer"


def test_pagination(seeded_store):
    first = search_jobs(seeded_store, JobFilter(per_page=2, page=1))
    second = search_jobs(seeded_store, JobFilter(per_page=2, page=2))

    assert first.total == 5
    assert first.pages == 3
    assert (first.first_index, first.last_index) == (1, 2)
    assert first.has_next and not first.has_previous
    assert second.page == 2
    assert (second.first_index, second.last_index) == (3, 4)
    assert set(titles(first)).isdisjoint(titles(second))


def test_page_beyond_the_end_is_clamped(seeded_store):
    result = search_jobs(seeded_store, JobFilter(per_page=2, page=99))

    assert result.page == 3
    assert result.total == 5


def test_per_page_is_clamped(seeded_store):
    assert search_jobs(seeded_store, JobFilter(per_page=10_000)).per_page == 100
    assert search_jobs(seeded_store, JobFilter(per_page=0)).per_page == 1


def test_search_all_is_not_paged(seeded_store):
    jobs = search_all(seeded_store, JobFilter(per_page=1))

    assert len(jobs) == 5
