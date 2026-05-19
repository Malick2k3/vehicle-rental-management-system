import os
from pathlib import Path

from flask import Flask

from .auth import auth_bp
from .db import close_db, ensure_database
from .web import web_bp


def create_app() -> Flask:
    app = Flask(__name__, instance_relative_config=True)
    is_vercel = bool(os.getenv("VERCEL") or os.getenv("VERCEL_ENV"))
    database_path = Path("/tmp/vrms.sqlite3") if is_vercel else Path(app.instance_path) / "vrms.sqlite3"
    app.config.from_mapping(
        SECRET_KEY="dev-secret-key",
        DATABASE=database_path,
    )

    if not is_vercel:
        Path(app.instance_path).mkdir(parents=True, exist_ok=True)
    ensure_database(app.config["DATABASE"])

    app.register_blueprint(auth_bp)
    app.register_blueprint(web_bp)
    app.teardown_appcontext(close_db)

    return app
