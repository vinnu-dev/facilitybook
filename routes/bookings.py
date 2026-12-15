import sqlite3
from datetime import date

from flask import Blueprint, current_app, g, request

from database import get_db
from routes import api_response, create_notification, login_required

bookings_bp = Blueprint("bookings", __name__, url_prefix="/api/bookings")


def valid_date(value):
    try:
        return date.fromisoformat(value).isoformat() == value
    except (TypeError, ValueError):
        return False


def is_past_date(value):
    return valid_date(value) and date.fromisoformat(value) < date.today()


@bookings_bp.get("")
@login_required
def list_bookings():
    query = """
        SELECT b.id, b.user_id, u.name AS user_name, b.facility_id,
               f.name AS facility_name, b.booking_date, b.time_slot, b.price_cents,
               b.status, b.created_at
        FROM bookings b
        JOIN users u ON u.id = b.user_id
        JOIN facilities f ON f.id = b.facility_id
    """
    filters = []
    values = []
    user_id = request.args.get("user_id", type=int)
    booking_date = request.args.get("date")
    if g.current_user["role"] != "ADMIN":
        filters.append("b.user_id = ?")
        values.append(g.current_user["id"])
    elif user_id is not None:
        filters.append("b.user_id = ?")
        values.append(user_id)
    if booking_date is not None:
        if not valid_date(booking_date):
            return api_response("error", "date must use YYYY-MM-DD format.", http_status=400)
        filters.append("b.booking_date = ?")
        values.append(booking_date)
    if filters:
        query += " WHERE " + " AND ".join(filters)
    query += " ORDER BY b.booking_date, b.time_slot"
    rows = get_db().execute(query, values).fetchall()
    return api_response("success", "Bookings retrieved.", [dict(row) for row in rows])


@bookings_bp.post("")
@login_required
def create_booking():
    payload = request.get_json(silent=True) or {}
    user_id = payload.get("user_id")
    facility_id = payload.get("facility_id")
    booking_date = payload.get("date")
    time_slot = payload.get("time_slot")
    if not isinstance(user_id, int) or not isinstance(facility_id, int):
        return api_response("error", "user_id and facility_id must be integers.", http_status=400)
    if g.current_user["role"] != "ADMIN" and user_id != g.current_user["id"]:
        return api_response("error", "You can only book for your own account.", http_status=403)
    if not valid_date(booking_date):
        return api_response(
            "error", "A valid date in YYYY-MM-DD format is required.", http_status=400
        )
    if is_past_date(booking_date):
        return api_response(
            "error", "Bookings cannot be made for past dates.", http_status=400
        )
    if time_slot not in current_app.config["TIME_SLOTS"]:
        return api_response("error", "time_slot is not a valid booking slot.", http_status=400)

    connection = get_db()
    try:
        connection.execute("BEGIN IMMEDIATE")
        user = connection.execute("SELECT id FROM users WHERE id = ?", (user_id,)).fetchone()
        facility = connection.execute(
            "SELECT id, name, price_cents FROM facilities WHERE id = ?", (facility_id,)
        ).fetchone()
        if user is None:
            connection.rollback()
            return api_response("error", "User not found.", http_status=404)
        if facility is None:
            connection.rollback()
            return api_response("error", "Facility not found.", http_status=404)

        cursor = connection.execute(
            """
            INSERT INTO bookings (user_id, facility_id, booking_date, time_slot, price_cents)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                user_id,
                facility_id,
                booking_date,
                time_slot,
                facility["price_cents"],
            ),
        )
        booking_id = cursor.lastrowid
        create_notification(
            connection,
            f"Booking confirmed for {facility['name']} on {booking_date} at {time_slot}.",
            user_id,
        )
        connection.commit()
    except sqlite3.IntegrityError:
        connection.rollback()
        return api_response(
            "error", "That facility time slot is already booked.", http_status=409
        )

    return api_response(
        "success",
        "Booking confirmed.",
        {
            "booking_id": booking_id,
            "user_id": user_id,
            "facility_id": facility_id,
            "facility_name": facility["name"],
            "date": booking_date,
            "time_slot": time_slot,
            "price_cents": facility["price_cents"],
            "status": "CONFIRMED",
        },
        notification="Your facility booking is confirmed.",
        http_status=201,
    )


@bookings_bp.patch("/<int:booking_id>/cancel")
@login_required
def cancel_booking(booking_id):
    connection = get_db()
    booking = connection.execute(
        "SELECT id, user_id, status FROM bookings WHERE id = ?", (booking_id,)
    ).fetchone()
    if booking is None:
        return api_response("error", "Booking not found.", http_status=404)
    if g.current_user["role"] != "ADMIN" and booking["user_id"] != g.current_user["id"]:
        return api_response("error", "You can only cancel your own bookings.", http_status=403)
    if booking["status"] != "CONFIRMED":
        return api_response("error", "Booking is already cancelled.", http_status=409)

    connection.execute(
        "UPDATE bookings SET status = 'CANCELLED' WHERE id = ?", (booking_id,)
    )
    create_notification(connection, "Your booking was cancelled.", booking["user_id"])
    connection.commit()
    return api_response(
        "success",
        "Booking cancelled.",
        {"booking_id": booking_id, "status": "CANCELLED"},
        notification="The booking slot is available again.",
    )
