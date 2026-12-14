import sqlite3

from flask import Blueprint, request

from database import get_db
from routes import admin_required, api_response, create_notification

admin_bp = Blueprint("admin", __name__, url_prefix="/api/admin")


def parse_facility_payload(payload, existing=None):
    existing = existing or {}
    name = payload.get("name", existing.get("name"))
    description = payload.get("description", existing.get("description", ""))
    price_cents = payload.get("price_cents", existing.get("price_cents"))
    if not isinstance(name, str) or not name.strip():
        return None, "Facility name is required."
    if not isinstance(description, str):
        return None, "Description must be text."
    if isinstance(price_cents, bool) or not isinstance(price_cents, int) or price_cents < 0:
        return None, "price_cents must be a non-negative integer."
    return {
        "name": name.strip(),
        "description": description.strip(),
        "price_cents": price_cents,
    }, None


@admin_bp.get("/facilities")
@admin_required
def list_facilities():
    rows = get_db().execute(
        "SELECT id, name, description, price_cents FROM facilities ORDER BY id"
    ).fetchall()
    return api_response("success", "Facilities retrieved.", [dict(row) for row in rows])


@admin_bp.post("/facilities")
@admin_required
def create_facility():
    payload, error = parse_facility_payload(request.get_json(silent=True) or {})
    if error:
        return api_response("error", error, http_status=400)

    connection = get_db()
    try:
        cursor = connection.execute(
            """
            INSERT INTO facilities (name, description, price_cents)
            VALUES (?, ?, ?)
            """,
            (payload["name"], payload["description"], payload["price_cents"]),
        )
    except sqlite3.IntegrityError:
        return api_response("error", "A facility with that name already exists.", http_status=409)

    facility = {
        "id": cursor.lastrowid,
        **payload,
    }
    create_notification(connection, f"Facility added: {payload['name']}.")
    connection.commit()
    return api_response(
        "success",
        "Facility created.",
        facility,
        notification=f"{payload['name']} was added.",
        http_status=201,
    )


@admin_bp.patch("/facilities/<int:facility_id>")
@admin_required
def update_facility(facility_id):
    connection = get_db()
    row = connection.execute(
        "SELECT id, name, description, price_cents FROM facilities WHERE id = ?",
        (facility_id,),
    ).fetchone()
    if row is None:
        return api_response("error", "Facility not found.", http_status=404)

    payload, error = parse_facility_payload(
        request.get_json(silent=True) or {}, dict(row)
    )
    if error:
        return api_response("error", error, http_status=400)
    try:
        connection.execute(
            """
            UPDATE facilities
            SET name = ?, description = ?, price_cents = ?
            WHERE id = ?
            """,
            (
                payload["name"],
                payload["description"],
                payload["price_cents"],
                facility_id,
            ),
        )
    except sqlite3.IntegrityError:
        return api_response("error", "A facility with that name already exists.", http_status=409)

    create_notification(connection, f"Facility updated: {payload['name']}.")
    connection.commit()
    return api_response(
        "success",
        "Facility updated.",
        {"id": facility_id, **payload},
        notification=f"{payload['name']} was updated.",
    )


@admin_bp.delete("/facilities/<int:facility_id>")
@admin_required
def delete_facility(facility_id):
    connection = get_db()
    facility = connection.execute(
        "SELECT id, name FROM facilities WHERE id = ?", (facility_id,)
    ).fetchone()
    if facility is None:
        return api_response("error", "Facility not found.", http_status=404)
    bookings = connection.execute(
        "SELECT 1 FROM bookings WHERE facility_id = ? LIMIT 1", (facility_id,)
    ).fetchone()
    if bookings is not None:
        return api_response(
            "error",
            "This facility has booking history and cannot be deleted.",
            http_status=409,
        )

    connection.execute("DELETE FROM facilities WHERE id = ?", (facility_id,))
    create_notification(connection, f"Facility removed: {facility['name']}.")
    connection.commit()
    return api_response(
        "success",
        "Facility deleted.",
        {"id": facility_id},
        notification=f"{facility['name']} was removed.",
    )
