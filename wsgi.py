"""WSGI entry point for production servers such as gunicorn.

The Flask app is built by a factory (``jobboard.web.create_app``), so there is no
module-level ``app`` object to import. This module creates one, reading the
database path from ``$JOBBOARD_DB`` (default: ``./jobs.db``) exactly like the CLI.

    gunicorn wsgi:app --bind 0.0.0.0:$PORT
"""

from jobboard.web import create_app

app = create_app()

if __name__ == "__main__":  # pragma: no cover - handy for a quick local check
    app.run(host="127.0.0.1", port=5000)
