from datetime import date

from flask import Blueprint, current_app, request

from database import get_db
from routes import admin_required, api_response

dashboard_bp = Blueprint("dashboard", __name__, url_prefix="/api")


def valid_date(value):
    try:
        return date.fromisoformat(value).isoformat() == value
    except (TypeError, ValueError):
        return False


@dashboard_bp.get("/dashboard")
@admin_required
def dashboard():
    selected_date = request.args.get("date", date.today().isoformat())
    if not valid_date(selected_date):
        return api_response("error", "date must use YYYY-MM-DD format.", http_status=400)

    connection = get_db()
    total_facilities = connection.execute(
        "SELECT COUNT(*) AS count FROM facilities"
    ).fetchone()["count"]
    total_bookings = connection.execute(
        """
        SELECT COUNT(*) AS count FROM bookings
        WHERE booking_date = ? AND status = 'CONFIRMED'
        """,
        (selected_date,),
    ).fetchone()["count"]
    return api_response(
        "success",
        "Dashboard statistics retrieved.",
        {
            "total_registered_users": connection.execute(
                "SELECT COUNT(*) AS count FROM users"
            ).fetchone()["count"],
            "total_active_users": connection.execute(
                "SELECT COUNT(*) AS count FROM users WHERE is_logged_in = 1"
            ).fetchone()["count"],
            "total_bookings": total_bookings,
            "available_slots": max(
                total_facilities * len(current_app.config["TIME_SLOTS"]) - total_bookings,
                0,
            ),
            "booked_slots": total_bookings,
            "total_facilities": total_facilities,
            "date": selected_date,
        },
    )


@dashboard_bp.get("/notifications")
@admin_required
def notifications():
    user_id = request.args.get("user_id", type=int)
    query = "SELECT id, user_id, message, created_at, is_read FROM notifications"
    values = []
    if user_id is not None:
        query += " WHERE user_id = ? OR user_id IS NULL"
        values.append(user_id)
    query += " ORDER BY created_at DESC, id DESC"
    rows = get_db().execute(query, values).fetchall()
    return api_response("success", "Notifications retrieved.", [dict(row) for row in rows])
