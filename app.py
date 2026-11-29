from pathlib import Path

from flask import Flask, render_template, send_from_directory, jsonify
from flask_wtf.csrf import CSRFProtect, CSRFError
from config import Config
from extensions import limiter
from database.db import init_db
from utils.logging_config import configure_logging
from routes.auth import auth_bp , oauth

FRONTEND_DIST = Path(__file__).resolve().parent / "frontend" / "dist"


csrf = CSRFProtect()


def create_app():
    app = Flask(
        __name__,
        static_folder=str(FRONTEND_DIST / "assets"),
        static_url_path="/assets",
        template_folder=str(FRONTEND_DIST),
    )
    app.config.from_object(Config)
    csrf.init_app(app)
    limiter.init_app(app)
    oauth.init_app(app)
    app.register_blueprint(auth_bp, url_prefix="/auth")
    configure_logging(app)

    @app.get("/")
    @app.get("/signup")
    @app.get("/verify-email")
    def index():
        return render_template("index.html")
    @app.get("/health")
    def health():
        return {
            "status": "ok",
            "service": "ascend"
        }

    @app.get("/favicon.ico")
    def favicon():
        return "", 204

    @app.get("/favicon.svg")
    def favicon_svg():
        return send_from_directory(FRONTEND_DIST, "favicon.svg")

    @app.get("/icons.svg")
    def icons_svg():
        return send_from_directory(FRONTEND_DIST, "icons.svg")


    @app.errorhandler(CSRFError)
    def handle_csrf_error(error):
        return jsonify({
            "error": "csrf_failed",
            "message": "Your security token is missing or invalid."
        }), 400


    @app.errorhandler(429)
    def handle_rate_limit(error):
        return jsonify({
            "error": "rate_limit_exceeded",
            "message": "Too many requests. Please try again later."
        }), 429

    @app.errorhandler(404)
    def not_found(error):
        return {"error": "not_found"}, 404

    @app.errorhandler(500)
    def internal_error(error):
        app.logger.exception("Unhandled application error")
        return {"error": "internal_server_error"}, 500

    if app.config["AUTO_INIT_DB"]:
        init_db()

    return app


app = create_app()


if __name__ == "__main__":
    app.run(
        host=app.config["HOST"],
        port=app.config["PORT"],
        debug=app.config["DEBUG"]
    )