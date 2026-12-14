from functools import wraps

from flask import g, jsonify, request, session
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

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


def get_token_serializer():
    from flask import current_app

    return URLSafeTimedSerializer(
        current_app.secret_key,
        salt="facilitybook-auth",
    )


def create_access_token(user):
    return get_token_serializer().dumps({
        "user_id": user["id"],
        "email": user["email"],
        "role": user["role"],
    })


def current_user():
    authorization = request.headers.get("Authorization", "")
    scheme, separator, token = authorization.partition(" ")
    user_id = None
    if scheme.lower() == "bearer" and separator and token:
        try:
            payload = get_token_serializer().loads(token, max_age=12 * 60 * 60)
            user_id = payload.get("user_id")
        except (BadSignature, SignatureExpired):
            user_id = None

    if user_id is None:
        session_user_id = session.get("user_id")
        if isinstance(session_user_id, int):
            user_id = session_user_id

    if not isinstance(user_id, int):
        return None
    return get_db().execute(
        "SELECT id, name, email, role FROM users WHERE id = ?",
        (user_id,),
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
