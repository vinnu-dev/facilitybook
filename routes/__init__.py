from flask import jsonify

import hashlib
from functools import wraps

from flask import g, jsonify, request

from database import get_db


def api_response(status, message, data=None, notification=None, http_status=200):
    return (
        jsonify(
            {
                "status": status,
                "message": message,
                "notification": notification,
                "data": data,
            }
        ),
        http_status,
    )


def create_notification(connection, message, user_id=None):
    connection.execute(
        "INSERT INTO notifications (user_id, message) VALUES (?, ?)",
        (user_id, message),
    )


def current_user():
    authorization = request.headers.get("Authorization", "")
    scheme, separator, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not separator or not token:
        return None
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    return get_db().execute(
        """
        SELECT id, name, email, role FROM users
        WHERE auth_token_hash = ?
        """,
        (token_hash,),
    ).fetchone()


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        user = current_user()
        if user is None:
            return api_response("error", "Please sign in to continue.", http_status=401)
        g.current_user = user
        return view(*args, **kwargs)

    return wrapped


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        user = current_user()
        if user is None:
            return api_response("error", "Administrator sign-in is required.", http_status=401)
        if user["role"] != "ADMIN":
            return api_response("error", "Administrator access is required.", http_status=403)
        g.current_user = user
        return view(*args, **kwargs)

    return wrapped
