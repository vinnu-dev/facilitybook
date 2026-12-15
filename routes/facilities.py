from datetime import date

from flask import Blueprint, current_app, request

from database import get_db
from routes import api_response

facilities_bp = Blueprint("facilities", __name__, url_prefix="/api/facilities")


def valid_date(value):
    try:
        return date.fromisoformat(value).isoformat() == value
    except (TypeError, ValueError):
        return False


@facilities_bp.get("")
def list_facilities():
    rows = get_db().execute(
        "SELECT id, name, description, price_cents FROM facilities ORDER BY id"
    ).fetchall()
    return api_response("success", "Facilities retrieved.", [dict(row) for row in rows])


@facilities_bp.get("/<int:facility_id>")
def get_facility(facility_id):
    row = get_db().execute(
        """
        SELECT id, name, description, price_cents FROM facilities WHERE id = ?
        """,
        (facility_id,),
    ).fetchone()
    if row is None:
        return api_response("error", "Facility not found.", http_status=404)
    return api_response("success", "Facility retrieved.", dict(row))


@facilities_bp.get("/<int:facility_id>/availability")
def facility_availability(facility_id):
    booking_date = request.args.get("date")
    if not valid_date(booking_date):
        return api_response(
            "error", "A valid date in YYYY-MM-DD format is required.", http_status=400
        )
    if date.fromisoformat(booking_date) < date.today():
        return api_response(
            "error", "Availability cannot be checked for past dates.", http_status=400
        )

    connection = get_db()
    facility = connection.execute(
        """
        SELECT id, name, price_cents FROM facilities WHERE id = ?
        """,
        (facility_id,),
    ).fetchone()
    if facility is None:
        return api_response("error", "Facility not found.", http_status=404)

    booked = {
        row["time_slot"]
        for row in connection.execute(
            """
            SELECT time_slot FROM bookings
            WHERE facility_id = ? AND booking_date = ? AND status = 'CONFIRMED'
            """,
            (facility_id, booking_date),
        ).fetchall()
    }
    slots = [
        {"time_slot": slot, "available": slot not in booked}
        for slot in current_app.config["TIME_SLOTS"]
    ]
    return api_response(
        "success",
        "Facility availability retrieved.",
        {"facility": dict(facility), "date": booking_date, "slots": slots},
    )
