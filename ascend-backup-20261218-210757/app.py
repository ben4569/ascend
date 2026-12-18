from pathlib import Path

from flask import Flask, render_template, send_from_directory, jsonify
from flask_wtf.csrf import CSRFProtect, CSRFError
from werkzeug.middleware.proxy_fix import ProxyFix

from config import Config
from extensions import limiter
from database.db import init_db
from utils.logging_config import configure_logging
from routes.auth import auth_bp, oauth
from routes.onboarding import onboarding_bp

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

    # Trust forwarded IP and HTTPS headers only from the
    # explicitly configured number of trusted proxies.
    proxy_hops = app.config["TRUSTED_PROXY_HOPS"]

    if proxy_hops > 0:
        app.wsgi_app = ProxyFix(
            app.wsgi_app,
            x_for=proxy_hops,
            x_proto=proxy_hops,
            x_host=0,
            x_port=0,
            x_prefix=0,
        )

    csrf.init_app(app)
    limiter.init_app(app)
    oauth.init_app(app)

    app.register_blueprint(auth_bp, url_prefix="/auth")
    app.register_blueprint(onboarding_bp, url_prefix="/onboarding")

    configure_logging(app)

    @app.after_request
    def add_security_headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Permissions-Policy"] = (
            "camera=(), microphone=(), geolocation=()"
        )
        response.headers["X-Permitted-Cross-Domain-Policies"] = "none"
        response.headers["X-XSS-Protection"] = "0"

        response.headers["Cross-Origin-Opener-Policy"] = "same-origin"

        if app.config["IS_PRODUCTION"]:
            response.headers["Strict-Transport-Security"] = (
                "max-age=31536000"
            )

            # Report-only initially. We will inspect frontend
            # compatibility before enforcing this policy.
            response.headers["Content-Security-Policy-Report-Only"] = (
                "default-src 'self'; "
                "base-uri 'self'; "
                "object-src 'none'; "
                "frame-ancestors 'none'; "
                "form-action 'self'; "
                "script-src 'self'; "
                "style-src 'self' 'unsafe-inline'; "
                "img-src 'self' data: blob: https:; "
                "font-src 'self' data: https:; "
                "connect-src 'self' https: wss:;"
            )

        return response

    @app.get("/")
    @app.get("/signup")
    @app.get("/login")
    @app.get("/dashboard")
    @app.get("/onboarding")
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
