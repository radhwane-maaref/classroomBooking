# University Classroom & Gadget Booking System (`UniBook`)

A secure **Django MVT (Model–View–Template)** web application that organizes university classroom and equipment (video projectors, laboratory materials, scientific instruments, audio-visual kits) reservations.

---

## Key Features

- **Strict Authentication Gate**: Unauthenticated visitors cannot inspect or book any university resources; every protected page redirects to `/accounts/login/`.
- **Role-Based Access Control (RBAC)**:
  - **Professors**: Browse classrooms & university gadgets, filter availability by date and hour window (`08:00–20:00`), view visual 30-minute daily schedules, create bookings, and cancel their own upcoming reservations.
  - **University Administration**: Create, update, soft-delete (archive), and restore classrooms & gadgets; manage Professor/Admin accounts; oversee university-wide booking schedules.
- **Zero Double-Booking Engine**: Prevents overlapping reservations on both classrooms and gadgets via interval-overlap checks (`existing.start_time < new.end_time AND existing.end_time > new.start_time`) wrapped inside atomic database transactions (`transaction.atomic()`).
- **Anti-Nonsense Form Validation**: Rejects placeholder strings (`test`, `asdf`, `aaaa`, numeric-only names), enforces standardized room codes (`B1-102`, `AMPHI-A`) and asset tags (`PROJ-EPSON-01`, `LAB-OSC-01`), validates room-type capacity bounds, and requires safety instructions for lab/scientific items.
- **Soft Deletion Only**: Deleting a classroom or gadget sets `is_deleted=True` (with timestamp & actor), hiding it from active queries while preserving historical SQLite rows and cancelling upcoming conflicts cleanly.
- **Hardened Security**:
  - Zero hardcoded secrets, `.env` excluded via `.gitignore`
  - Strict `Content-Security-Policy` (self-hosted CSS/JS, no `'unsafe-inline'`), `Permissions-Policy`, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: same-origin`
  - Login brute-force rate limiting (temporary lockout after consecutive failed attempts)
  - POST-only state mutations (`logout`, `soft-delete`, `restore`, `cancel`) protected by CSRF tokens
  - Production HTTPS/HSTS & secure cookie enforcement when `DEBUG=False`

---

## Local Setup Instructions

1. **Create and activate virtual environment**:
   ```powershell
   py -3.14 -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```

2. **Configure local environment variables (never committed)**:
   Copy `.env.example` to `.env` and set a strong random `SECRET_KEY`.

3. **Run migrations & optional sample resource seeding**:
   ```powershell
   python manage.py migrate
   python manage.py seed_demo_data
   python manage.py createsuperuser
   ```

4. **Run tests & start development server**:
   ```powershell
   python manage.py test
   python manage.py runserver
   ```

---

## Hosting on GitHub & Deploying to Render

1. **Push to GitHub**:
   - Confirm `.env` and `db.sqlite3` are ignored (`git status` must never show them).
   - Create an empty GitHub repository and push:
     ```bash
     git add .
     git commit -m "Initial release: University Classroom & Gadget Booking MVT app"
     git remote add origin https://github.com/<your-username>/<your-repo>.git
     git push -u origin main
     ```

2. **Link to Render**:
   - In Render Dashboard, click **New +** -> **Blueprint** (or **Web Service**) and select your GitHub repository.
   - Render automatically detects `render.yaml` and runs `./build.sh` (`pip install`, `collectstatic`, `migrate`, `bootstrap_initial_admin`) and starts `gunicorn config.wsgi:application`.
   - In the Render Dashboard **Environment** tab (never in Git), optionally set `INITIAL_ADMIN_USERNAME`, `INITIAL_ADMIN_EMAIL`, and `INITIAL_ADMIN_PASSWORD` for first-boot admin creation, then clear `INITIAL_ADMIN_PASSWORD` after signing in.
   - *SQLite Persistence Note*: SQLite3 (`db.sqlite3`) is kept as the default database. On Render's free ephemeral filesystem, container redeploys reset local files unless a Render Persistent Disk is attached and pointed to via the `SQLITE_PATH` environment variable (e.g., `/var/data/db.sqlite3`).
