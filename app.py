from flask import Flask
from flask_cors import CORS

from config import Config
from database import close_db, init_db
from routes import api_response
from routes.admin import admin_bp
from routes.auth import auth_bp
from routes.bookings import bookings_bp
from routes.contact import contact_bp
from routes.dashboard import dashboard_bp
from routes.facilities import facilities_bp


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)
    CORS(app, resources={r"/api/*": {"origins": "*"}})

    app.register_blueprint(auth_bp)
    app.register_blueprint(facilities_bp)
    app.register_blueprint(bookings_bp)
    app.register_blueprint(contact_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(admin_bp)
    app.teardown_appcontext(close_db)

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
