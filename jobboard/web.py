"""A small Flask front end over the same SQLite database the CLI fills."""

from __future__ import annotations

from flask import (
    Blueprint,
    Flask,
    abort,
    current_app,
    g,
    jsonify,
    render_template,
    request,
    url_for,
)

from .analytics import board_analytics
from .cli import default_db_path
from .cvfiles import extract_cv_text
from .formatting import format_date, humanize_ago
from .matching import EXAMPLE_CV, MAX_UPLOAD_BYTES, CvError, rank_jobs
from .queries import DEFAULT_SORT, MAX_PER_PAGE, SORTS, JobFilter, search_jobs
from .storage import JobStore
from .text import shorten

bp = Blueprint("jobboard", __name__, template_folder="templates", static_folder="static")

#: How many postings the CV page ranks and shows.
TOP_MATCHES = 20


def _int_arg(name: str, default: int, *, low: int, high: int) -> int:
    raw = request.args.get(name, "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError:
        return default
    return max(low, min(high, value))


def _remote_arg() -> bool | None:
    raw = request.args.get("remote", "").strip()
    if raw in ("1", "true", "yes", "on"):
        return True
    if raw in ("0", "false", "no", "off"):
        return False
    return None


def create_app(db_path: str | None = None, *, per_page: int = 10) -> Flask:
    """Build the Flask application for one database file."""
    app = Flask(__name__, template_folder="templates", static_folder="static")
    app.config["JOBBOARD_DB"] = db_path or default_db_path()
    app.config["JOBBOARD_PER_PAGE"] = per_page
    # An uploaded CV is small; anything bigger than this is a mistake, not a CV.
    app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD_BYTES

    with JobStore(app.config["JOBBOARD_DB"]) as store:
        store.init_schema()

    app.jinja_env.filters["ago"] = humanize_ago
    app.jinja_env.filters["date"] = format_date
    app.jinja_env.filters["shorten"] = shorten
    app.jinja_env.filters["num"] = lambda value: f"{int(value):,}"
    app.register_blueprint(bp)

    @app.teardown_appcontext
    def _close_store(exception: BaseException | None = None) -> None:
        store = g.pop("_jobstore", None)
        if store is not None:
            store.close()

    return app


def _store() -> JobStore:
    """One store (and one SQLite connection) per request, closed on teardown."""
    store = getattr(g, "_jobstore", None)
    if store is None:
        store = JobStore(current_app.config["JOBBOARD_DB"])
        store.init_schema()
        g._jobstore = store
    return store


@bp.get("/")
def index():
    filters = JobFilter(
        keyword=request.args.get("q", ""),
        location=request.args.get("location", ""),
        company=request.args.get("company", ""),
        remote=_remote_arg(),
        sort=request.args.get("sort", DEFAULT_SORT),
        page=_int_arg("page", 1, low=1, high=10_000),
        per_page=_int_arg("per_page", _per_page_default(), low=1, high=MAX_PER_PAGE),
    )

    store = _store()
    result = search_jobs(store, filters)
    summary = store.summary()
    analytics = board_analytics(store)

    def page_url(page: int) -> str:
        args = request.args.to_dict()
        args["page"] = page
        return url_for("jobboard.index", **args)

    def chip_url(name: str) -> str:
        args = request.args.to_dict()
        args.pop(name, None)
        args.pop("page", None)
        return url_for("jobboard.index", **args)

    return render_template(
        "index.html",
        filters=filters,
        result=result,
        summary=summary,
        analytics=analytics,
        locations=store.top_locations(8),
        last_sync=store.last_sync(),
        sorts=SORTS,
        page_url=page_url,
        chip_url=chip_url,
    )


@bp.get("/jobs/<slug>")
def job_detail(slug: str):
    job = _store().get(slug)
    if job is None:
        abort(404)
    return render_template("detail.html", job=job)


@bp.route("/match", methods=["GET", "POST"])
def match():
    """Rank the stored postings against a pasted or uploaded CV."""
    error = ""
    cv_text = ""
    result = None
    source = ""

    if request.method == "POST":
        cv_text = request.form.get("cv_text", "")
        upload = request.files.get("cv_file")
        try:
            if upload is not None and upload.filename:
                cv_text = extract_cv_text(upload.filename, upload.read())
                source = upload.filename
            result = rank_jobs(_store(), cv_text, limit=TOP_MATCHES)
            if result.is_empty:
                error = (
                    "No stored posting shares a keyword with this CV. Try adding the "
                    "tools, languages and job titles you want to be matched on."
                )
        except CvError as exc:
            error = str(exc)
        status = 400 if error else 200
    else:
        if request.args.get("example"):
            cv_text = EXAMPLE_CV
        status = 200

    return (
        render_template(
            "match.html",
            cv_text=cv_text,
            error=error,
            result=result,
            source=source,
            top_score=result.matches[0].score if result and result.matches else 0.0,
            total_postings=_store().count(),
            max_mb=MAX_UPLOAD_BYTES // (1024 * 1024),
            top_matches=TOP_MATCHES,
        ),
        status,
    )


@bp.get("/healthz")
def healthz():
    store = _store()
    return jsonify(status="ok", postings=store.count(), database=str(store.db_path))


@bp.app_errorhandler(404)
def not_found(error):
    return render_template("404.html"), 404


@bp.app_errorhandler(413)
def too_large(error):
    """Flask raises this before the view runs when an upload passes the limit."""
    return (
        render_template(
            "match.html",
            cv_text="",
            error=f"That file is larger than {MAX_UPLOAD_BYTES // (1024 * 1024)} MB.",
            result=None,
            source="",
            top_score=0.0,
            total_postings=_store().count(),
            max_mb=MAX_UPLOAD_BYTES // (1024 * 1024),
            top_matches=TOP_MATCHES,
        ),
        413,
    )


def _per_page_default() -> int:
    return int(current_app.config.get("JOBBOARD_PER_PAGE", 10))
