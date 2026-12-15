# FacilityBook

## Run the backend

From the project directory, install dependencies and start Flask:

```powershell
python -m pip install -r requirements.txt
python app.py
```

For production, set a long, fixed `SECRET_KEY` shared by all deployment instances,
along with administrator credentials. Copy `.env.example` to `.env` or set the
variables in the deployment environment. `.env` is ignored by Git; the built-in
secret fallback is for local development only. Set `SESSION_COOKIE_SECURE=true`
whenever the app is served over HTTPS.

The API is available at `http://127.0.0.1:5000/api`. The SQLite database and seeded facilities are initialized on startup.
Flask also serves the frontend at `http://127.0.0.1:5000/`; the standalone frontend server below remains available for local development.

## Administrator access

On the first startup of a database without an administrator, FacilityBook creates `admin@facilitybook.local` and prints a one-time generated password in the backend terminal. Save it before closing that terminal. You can set `FACILITYBOOK_ADMIN_EMAIL` and `FACILITYBOOK_ADMIN_PASSWORD` before first startup to choose your own credentials; the password must be at least 8 characters and include letters and numbers.

Sign in through `frontend/login.html`. Administrators are taken to the dashboard, where they can add, edit, and remove facilities and change each facility's price. Facilities with booking history cannot be deleted. Admin-only API operations require an authenticated administrator.

## Serve the frontend

Open a second PowerShell window in the project directory:

```powershell
python -m http.server 8000 --directory frontend
```

Visit `http://127.0.0.1:8000`. The frontend calls the Flask API directly; keep the backend running.

## Production

Run the app with a production server:

```powershell
gunicorn app:app --bind 0.0.0.0:8000
```

## Test with Postman

Set the base URL to `http://127.0.0.1:5000/api`. Try:

| Method | Path | Body or query |
| --- | --- | --- |
| GET | `/facilities` | — |
| GET | `/facilities/1/availability?date=2026-12-15` | — |
| POST | `/auth/register` | JSON: `{"name":"Alex Morgan","email":"alex@example.com","password":"Secure123"}` |
| POST | `/auth/login` | JSON: `{"email":"alex@example.com","password":"Secure123"}` |
| GET | `/bookings` | Bearer token required; admins can view all |
| POST | `/bookings` | Bearer token; JSON: `{"user_id":1,"facility_id":1,"date":"2026-12-15","time_slot":"09:00"}` |
| PATCH | `/bookings/1/cancel` | Bearer token required |
| GET | `/dashboard?date=2026-12-15` | Admin bearer token required |
| GET | `/notifications` | Admin bearer token required |
| GET | `/admin/facilities` | Admin bearer token required |
| POST | `/admin/facilities` | Admin bearer token; JSON includes `name`, `description`, `price_cents` |
| PATCH | `/admin/facilities/1` | Admin bearer token; JSON fields to update |
| DELETE | `/admin/facilities/1` | Admin bearer token; only if no booking history |
| POST | `/contact` | JSON: `{"name":"Alex Morgan","email":"alex@example.com","subject":"Booking help","message":"I have a question about a reservation."}` |

Use `Content-Type: application/json` for requests with a JSON body. Sign in to receive an `access_token`, then pass it as `Authorization: Bearer <access_token>` for authenticated endpoints. Booking slots are hourly from 09:00 through 16:00.

The frontend checkout offers simulated payment choices and downloads a text receipt using the facility price captured when the booking is made. No real payment is processed, and the QR preview is not scannable.
