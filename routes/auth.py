import sqlite3
import re

from flask import Blueprint, g, request, session
from werkzeug.security import check_password_hash, generate_password_hash

from database import get_db
from routes import (
    api_response,
    create_access_token,
    create_notification,
    login_required,
)

auth_bp = Blueprint("auth", __name__, url_prefix="/api/auth")
PASSWORD_PATTERN = re.compile(r"^(?=.*[A-Za-z])(?=.*\d).{8,}$")


@auth_bp.post("/register")
def register():
    payload = request.get_json(silent=True) or {}
    name = payload.get("name")
    email = payload.get("email")
    password = payload.get("password")
    if not all(isinstance(value, str) and value.strip() for value in (name, email, password)):
        return api_response("error", "Name, email, and password are required.", http_status=400)
    if not PASSWORD_PATTERN.fullmatch(password):
        return api_response(
            "error",
            "Password must be at least 8 characters and contain letters and numbers.",
            http_status=400,
        )

    connection = get_db()
    try:
        cursor = connection.execute(
            "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
            (name.strip(), email.strip().lower(), generate_password_hash(password)),
        )
        user_id = cursor.lastrowid
    except sqlite3.IntegrityError as error:
        if "UNIQUE constraint failed: users.email" in str(error):
            return api_response("error", "An account with this email already exists.", http_status=409)
        raise
    create_notification(connection, "Your FacilityBook account was created.", user_id)
    connection.commit()
    user = connection.execute(
        "SELECT id, name, email, role FROM users WHERE id = ?",
        (user_id,),
    ).fetchone()
    access_token = create_access_token(user)
    session["user_id"] = user_id
    return api_response(
        "success",
        "Registration successful.",
        {
            "user_id": user_id,
            "name": name.strip(),
            "email": email.strip().lower(),
            "role": "USER",
            "token": access_token,
            "access_token": access_token,
            "user": {
                "id": user_id,
                "user_id": user_id,
                "name": name.strip(),
                "email": email.strip().lower(),
                "role": "USER",
            },
        },
        notification="Welcome to FacilityBook.",
        http_status=201,
    )


@auth_bp.post("/login")
def login():
    payload = request.get_json(silent=True) or {}
    email = payload.get("email")
    password = payload.get("password")
    if not isinstance(email, str) or not isinstance(password, str):
        return api_response("error", "Email and password are required.", http_status=400)

    connection = get_db()
    user = connection.execute(
        "SELECT id, name, email, password_hash, role FROM users WHERE email = ?",
        (email.strip().lower(),),
    ).fetchone()
    if user is None or not check_password_hash(user["password_hash"], password):
        return api_response("error", "Invalid email or password.", http_status=401)

    access_token = create_access_token(user)
    connection.execute(
        "UPDATE users SET is_logged_in = 1 WHERE id = ?",
        (user["id"],),
    )
    create_notification(connection, "You signed in to FacilityBook.", user["id"])
    connection.commit()
    session["user_id"] = user["id"]
    user_data = {
        "id": user["id"],
        "user_id": user["id"],
        "name": user["name"],
        "email": user["email"],
        "role": user["role"],
    }
    return api_response(
        "success",
        "Login successful.",
        {
            **user_data,
            "token": access_token,
            "access_token": access_token,
            "user": user_data,
        },
    )


@auth_bp.post("/logout")
@login_required
def logout():
    user_id = g.current_user["id"]
    connection = get_db()
    connection.execute("UPDATE users SET is_logged_in = 0 WHERE id = ?", (user_id,))
    create_notification(connection, "You signed out of FacilityBook.", user_id)
    connection.commit()
    session.pop("user_id", None)
    return api_response("success", "Logout successful.", {"user_id": user_id})
