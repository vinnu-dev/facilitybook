import secrets
import sqlite3
import string
from pathlib import Path

from flask import current_app, g
from werkzeug.security import generate_password_hash


SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    is_logged_in INTEGER NOT NULL DEFAULT 0 CHECK (is_logged_in IN (0, 1)),
    role TEXT NOT NULL DEFAULT 'USER',
    auth_token_hash TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS facilities (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    description TEXT NOT NULL DEFAULT '',
    price_cents INTEGER NOT NULL DEFAULT 50000 CHECK (price_cents >= 0)
);

CREATE TABLE IF NOT EXISTS bookings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id),
    facility_id INTEGER NOT NULL REFERENCES facilities(id),
    booking_date TEXT NOT NULL,
    time_slot TEXT NOT NULL,
    price_cents INTEGER NOT NULL DEFAULT 50000 CHECK (price_cents >= 0),
    status TEXT NOT NULL DEFAULT 'CONFIRMED'
        CHECK (status IN ('CONFIRMED', 'CANCELLED')),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE UNIQUE INDEX IF NOT EXISTS unique_confirmed_facility_slot
ON bookings (facility_id, booking_date, time_slot)
WHERE status = 'CONFIRMED';

CREATE TABLE IF NOT EXISTS notifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER REFERENCES users(id),
    message TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    is_read INTEGER NOT NULL DEFAULT 0 CHECK (is_read IN (0, 1))
);

CREATE TABLE IF NOT EXISTS contact_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    email TEXT NOT NULL,
    subject TEXT NOT NULL,
    message TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
"""

FACILITIES = (
    ("Conference Room", "Shared meeting and conference space."),
    ("Sports Ground", "Outdoor sports and recreation area."),
    ("Auditorium", "Venue for presentations and large events."),
    ("Computer Lab", "Shared computer and study laboratory."),
    ("Library", "Quiet shared study space."),
    ("Seminar Hall", "Room for seminars and group sessions."),
)


def connect_db(database_path=None):
    path = database_path or current_app.config["DATABASE_PATH"]
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(str(path), timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 10000")
    return connection


def get_db():
    if "db" not in g:
        g.db = connect_db()
    return g.db


def close_db(_error=None):
    connection = g.pop("db", None)
    if connection is not None:
        connection.close()


def init_db():
    connection = connect_db()
    try:
        connection.executescript(SCHEMA)
        connection.execute("UPDATE users SET is_logged_in = 0")
        _ensure_column(connection, "users", "role", "TEXT NOT NULL DEFAULT 'USER'")
        _ensure_column(connection, "users", "auth_token_hash", "TEXT")
        _ensure_column(
            connection,
            "facilities",
            "price_cents",
            "INTEGER NOT NULL DEFAULT 50000",
        )
        _ensure_column(
            connection,
            "bookings",
            "price_cents",
            "INTEGER NOT NULL DEFAULT 50000",
        )
        connection.executemany(
            "INSERT OR IGNORE INTO facilities (name, description) VALUES (?, ?)",
            FACILITIES,
        )
        _seed_admin(connection)
        connection.commit()
    finally:
        connection.close()


def _ensure_column(connection, table, column, definition):
    columns = {
        row["name"] for row in connection.execute(f"PRAGMA table_info({table})")
    }
    if column not in columns:
        connection.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


def _seed_admin(connection):
    email = current_app.config["ADMIN_EMAIL"].strip().lower()
    password = current_app.config["ADMIN_PASSWORD"]
    generated = password is None
    admin = connection.execute(
        "SELECT id FROM users WHERE role = 'ADMIN' LIMIT 1"
    ).fetchone()

    if generated and admin is None:
        alphabet = string.ascii_letters + string.digits
        while True:
            password = "".join(secrets.choice(alphabet) for _ in range(24))
            if any(char.isalpha() for char in password) and any(char.isdigit() for char in password):
                break
    elif password is not None and (
        len(password) < 8
        or not any(char.isalpha() for char in password)
        or not any(char.isdigit() for char in password)
    ):
        raise ValueError(
            "FACILITYBOOK_ADMIN_PASSWORD must be at least 8 characters and include "
            "letters and numbers."
        )

    existing_email = connection.execute(
        "SELECT id, role FROM users WHERE email = ?",
        (email,),
    ).fetchone()
    if existing_email and existing_email["id"] != (admin["id"] if admin else None):
        raise ValueError(
            f"Cannot set administrator email: {email} already belongs to another account."
        )

    if admin and password is not None:
        connection.execute(
            """
            UPDATE users
            SET name = ?, email = ?, password_hash = ?, role = 'ADMIN'
            WHERE id = ?
            """,
            (
                "FacilityBook Administrator",
                email,
                generate_password_hash(password),
                admin["id"],
            ),
        )
    elif admin is None:
        connection.execute(
            """
            INSERT INTO users (name, email, password_hash, role)
            VALUES (?, ?, ?, 'ADMIN')
            """,
            ("FacilityBook Administrator", email, generate_password_hash(password)),
        )
    if generated and admin is None:
        current_app.logger.warning(
            "FacilityBook administrator created. Email: %s | Generated one-time password: %s | "
            "Save these credentials; the password is shown only once.",
            email,
            password,
        )
    elif password is not None:
        current_app.logger.info(
            "FacilityBook administrator created using FACILITYBOOK_ADMIN_PASSWORD "
            "for %s.",
            email,
        )
