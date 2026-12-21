"""What the redesigned page actually renders."""

from jobboard.web import create_app


def test_hero_shows_the_live_numbers_as_counters(client):
    body = client.get("/").get_data(as_text=True)

    assert 'data-count-to="5"' in body          # postings
    assert 'data-count-to="4"' in body          # companies
    assert 'data-count-to="2"' in body          # remote friendly
    assert "postings" in body
    assert "companies" in body


def test_analytics_strip_renders_all_three_panels(client):
    body = client.get("/").get_data(as_text=True)

    assert "Top companies" in body
    assert "Remote share" in body
    assert "Most common tags" in body
    # the biggest company is the full-width bar
    assert 'style="--w: 100%"' in body
    assert "Acme GmbH" in body


def test_analytics_tags_link_to_a_keyword_search(client):
    body = client.get("/").get_data(as_text=True)

    assert 'href="/?q=Python"' in body


def test_remote_share_percentage_is_rendered(client):
    body = client.get("/").get_data(as_text=True)

    assert "40" in body
    assert "of 5 postings allow remote work" in body


def test_company_filter_works_server_side(client):
    body = client.get("/?company=acme").get_data(as_text=True)

    assert "Senior Python Engineer" in body
    assert "Data Engineer" in body
    assert "Product Designer" not in body


def test_active_filters_render_as_removable_chips(client):
    body = client.get("/?q=designer&location=Munich").get_data(as_text=True)

    assert "Remove keyword filter" in body
    assert "Remove location filter" in body
    # dropping the keyword keeps the location
    assert 'href="/?location=Munich"' in body


def test_no_chips_when_nothing_is_filtered(client):
    body = client.get("/").get_data(as_text=True)

    assert "Remove keyword filter" not in body


def test_empty_state_offers_a_way_back(client):
    body = client.get("/?q=cobol").get_data(as_text=True)

    assert "No postings matched these filters" in body
    assert "Clear filters" in body
    assert "Popular tags" in body


def test_analytics_strip_stays_out_of_an_empty_board(store):
    """A brand-new install has nothing to summarise, so it shows the empty state only."""
    empty_app = create_app(db_path=store.db_path, per_page=2)
    body = empty_app.test_client().get("/").get_data(as_text=True)

    assert "The board at a glance" not in body
    assert "Nothing here yet" in body


def test_page_has_a_skip_link_and_one_main_landmark(client):
    body = client.get("/").get_data(as_text=True)

    assert 'class="skip-link"' in body
    assert body.count("<main") == 1


def test_detail_page_lays_out_facts_and_the_original_ad(client):
    body = client.get("/jobs/python-engineer-berlin").get_data(as_text=True)

    assert "About the role" in body
    assert "Build APIs in Python." in body
    assert "Work mode" in body
    assert "Open the original posting" in body
    assert 'rel="noopener noreferrer"' in body
    assert 'data-read-progress' in body


def test_static_assets_are_served(app):
    client = app.test_client()

    css = client.get("/static/style.css")
    js = client.get("/static/app.js")

    assert css.status_code == 200
    assert js.status_code == 200
    assert b"prefers-reduced-motion" in css.data
    assert b"data-count-to" in js.data


def test_motion_is_disabled_for_reduced_motion(app):
    css = app.test_client().get("/static/style.css").get_data(as_text=True)

    assert "@media (prefers-reduced-motion: reduce)" in css
    assert "@view-transition" in css
