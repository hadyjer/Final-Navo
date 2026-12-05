# NAVO Driver Management and Booking System

NAVO is a Django application for driver booking requests, staff-managed driver vetting and availability, and manual driver assignment. NAVO supplies a driver; the client supplies the vehicle.

## Local development

Python 3.12 or newer is required. From this directory in PowerShell:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Open `http://127.0.0.1:8000/` for the public website and `http://127.0.0.1:8000/staff/` for the NAVO staff dashboard. New client accounts can register from the Contact page. Local email is printed to the development console.

Run the application checks and test suite with:

```powershell
python manage.py check
python manage.py test
```

## Configuration

Settings read configuration from process environment variables and, when present, a local `.env` file in the project directory. SQLite and console email are the local defaults.

To send password reset emails locally, copy `.env.example` to `.env` and set the SMTP values for your provider. Use port `587` with `EMAIL_USE_TLS=1` and `EMAIL_USE_SSL=0`, or port `465` with `EMAIL_USE_TLS=0` and `EMAIL_USE_SSL=1`. Set `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, and `DEFAULT_FROM_EMAIL` to credentials and a sender address authorized by your provider. Restart Django after editing `.env`. Keep `.env` private and do not commit it.

| Variable | Purpose |
| --- | --- |
| `DJANGO_SECRET_KEY` | Secret key; set a unique secret outside development. |
| `DJANGO_DEBUG` | Set to `0` in production. |
| `DJANGO_ALLOWED_HOSTS` | Comma-separated hostnames. |
| `DJANGO_TIME_ZONE` | Defaults to `Africa/Kampala`. |
| `DB_ENGINE` | Optional Django database backend, e.g. `django.db.backends.postgresql`. |
| `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT` | Database connection settings. |
| `DJANGO_EMAIL_BACKEND` | Set to `django.core.mail.backends.smtp.EmailBackend` for SMTP. |
| `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS`, `EMAIL_USE_SSL`, `EMAIL_TIMEOUT` | SMTP credentials and transport. Select TLS for port 587 or SSL for port 465, not both. |
| `DEFAULT_FROM_EMAIL` | Sender address for NAVO notifications. |
| `DJANGO_SECURE_SSL_REDIRECT` | Set to `1` when HTTPS is configured. Defaults on when debug is off. |
| `DJANGO_SECURE_HSTS_SECONDS` | Enable HSTS only after the production domain is served over HTTPS. |

Install the packages in `requirements.txt` before selecting PostgreSQL. Production deployments should provide the secret, database credentials, allowed hosts, and SMTP credentials through the hosting platform’s environment configuration.

For local development, include `localhost` and `127.0.0.1` in `DJANGO_ALLOWED_HOSTS`. Debug mode also adds these two loopback hosts automatically; when `DJANGO_DEBUG=0`, explicitly configure only the production hostnames that should serve the application.

## Manual assignment workflow

1. A client registers as an individual or business and submits a booking.
2. Staff review the request and move it to **Under Review**, then **Confirmed**.
3. Staff choose an eligible driver from the booking review page. Eligibility is checked again when saved.
4. Staff can move the booking to **In Progress** and **Completed**, or cancel/reject it with a decision note.
5. Reassignment requires a reason and keeps the prior assignment in the history.

Driver approval is staff-entered after physical vetting. The system does not automatically match or assign drivers.
