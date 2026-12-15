import os
from pathlib import Path

from flask import Flask, send_from_directory
from flask_cors import CORS
from dotenv import load_dotenv

load_dotenv()

from config import Config
from database import close_db, init_db
from routes import api_response
from routes.admin import admin_bp
from routes.auth import auth_bp
from routes.bookings import bookings_bp
from routes.contact import contact_bp
from routes.dashboard import dashboard_bp
from routes.facilities import facilities_bp

FRONTEND_DIRECTORY = Path(__file__).resolve().parent / "frontend"
FRONTEND_FILES = {
    "admin.html",
    "app.js",
    "contact.html",
    "facilities.html",
    "index.html",
    "login.html",
    "register.html",
    "styles.css",
}


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)
    app.secret_key = app.config["SECRET_KEY"]
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    app.config["SESSION_COOKIE_SECURE"] = os.environ.get(
        "SESSION_COOKIE_SECURE", ""
    ).lower() in {"1", "true", "yes"}
    cors_origins = os.environ.get(
        "FACILITYBOOK_CORS_ORIGINS",
        "http://127.0.0.1:8000,http://localhost:8000",
    ).split(",")
    CORS(
        app,
        resources={r"/api/*": {"origins": [origin.strip() for origin in cors_origins]}},
        supports_credentials=True,
    )

    app.register_blueprint(auth_bp)
    app.register_blueprint(facilities_bp)
    app.register_blueprint(bookings_bp)
    app.register_blueprint(contact_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(admin_bp)
    app.teardown_appcontext(close_db)

    @app.route("/", methods=["GET"])
    def index():
        return send_from_directory(FRONTEND_DIRECTORY, "index.html")

    @app.route("/<path:filename>", methods=["GET"])
    def frontend_file(filename):
        if filename == "api" or filename.startswith("api/"):
            return api_response("error", "Resource not found.", http_status=404)
        if filename not in FRONTEND_FILES:
            return api_response("error", "Resource not found.", http_status=404)
        return send_from_directory(FRONTEND_DIRECTORY, filename)

    @app.errorhandler(404)
    def not_found(_error):
        return api_response("error", "Resource not found.", http_status=404)

    @app.errorhandler(405)
    def method_not_allowed(_error):
        return api_response("error", "Method not allowed.", http_status=405)

    @app.errorhandler(Exception)
    def internal_error(error):
        app.logger.exception("Unhandled API error", exc_info=error)
        return api_response("error", "Internal server error.", http_status=500)

    with app.app_context():
        init_db()
    return app


app = create_app()


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000)
