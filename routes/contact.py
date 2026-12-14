import re

from flask import Blueprint, request

from database import get_db
from routes import api_response

contact_bp = Blueprint("contact", __name__, url_prefix="/api/contact")
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


@contact_bp.post("")
def submit_contact_message():
    payload = request.get_json(silent=True) or {}
    name = payload.get("name")
    email = payload.get("email")
    subject = payload.get("subject")
    message = payload.get("message")
    values = (name, email, subject, message)
    if not all(isinstance(value, str) and value.strip() for value in values):
        return api_response(
            "error", "Name, email, subject, and message are required.", http_status=400
        )
    if not EMAIL_PATTERN.fullmatch(email.strip()):
        return api_response("error", "Enter a valid email address.", http_status=400)
    if len(message.strip()) < 10:
        return api_response(
            "error", "Message must be at least 10 characters long.", http_status=400
        )

    connection = get_db()
    cursor = connection.execute(
        """
        INSERT INTO contact_messages (name, email, subject, message)
        VALUES (?, ?, ?, ?)
        """,
        (name.strip(), email.strip().lower(), subject.strip(), message.strip()),
    )
    connection.commit()
    return api_response(
        "success",
        "Your message has been sent to the FacilityBook team.",
        {"message_id": cursor.lastrowid},
        notification="Thanks for reaching out. Your message has been received.",
        http_status=201,
    )
