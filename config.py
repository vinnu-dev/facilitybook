import os
from pathlib import Path


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY") or (
        "facilitybook-development-secret-change-in-production"
    )
    DATABASE_PATH = (
        Path("/tmp/facilitybook.db")
        if os.environ.get("VERCEL")
        else Path(__file__).resolve().parent / "facilitybook.db"
    )
    TIME_SLOTS = tuple(f"{hour:02d}:00" for hour in range(9, 17))
    ADMIN_EMAIL = os.environ.get(
        "FACILITYBOOK_ADMIN_EMAIL",
        "admin@facilitybook.local",
    )
    ADMIN_PASSWORD = os.environ.get("FACILITYBOOK_ADMIN_PASSWORD")
