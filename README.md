# Jamiatul-Banat Noorul Islam

A Django website and result-management system for student records, examinations, marks entry, result publication, and printable marksheets.

## Requirements

- Python 3.11 or newer
- SQLite (included with Python)

## Install and run locally

From the project directory in PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Open:

- Public website: `http://127.0.0.1:8000/`
- Staff results dashboard: `http://127.0.0.1:8000/staff/login/`
- Django administration: `http://127.0.0.1:8000/admin/`
- Student result search: `http://127.0.0.1:8000/results/`

The database uses SQLite at `db.sqlite3`. Uploaded student photographs and school logos are stored in `media/`.
Create staff accounts in Django administration and grant only the model permissions each role needs. Superusers can access all administration and database restore tools.

## First-time school setup

1. Sign in to the staff dashboard with the superuser created above.
2. Open **School management** to add programs, academic sessions, classes, sections, students, and subjects. Programs and departments appear on the public homepage and programs page.
   The initial program catalog contains editable suggestions based on the supplied reference; confirm or update these under **Programs and departments** before publishing final course details.
3. Create an examination and configure its subjects, maximum marks, and passing marks on the same staff management page.
4. Enter marks from the dashboard either for the whole class or for an individual student. An absent mark is recorded as zero; blank cells remain unentered.
   Individual mark entry includes a live marksheet preview; class-wide entry remains available for faster registers.
5. Use the staff forms to record attendance and manage grade/division bands and school branding.
6. Review the calculated totals, grades, pass/fail results, class ranks, attendance, and remarks. Publish the examination in its staff form when results are ready.
7. Preview or download an individual or whole-class A4 marksheet. The print view includes a verification QR code and teacher/controller signature spaces.
   Marksheet previews show English alongside a local Urdu-script transliteration. Transliteration is approximate, not a translation, and student data is not sent to an external service.

School records can be managed from the staff dashboard without using Django administration. Use Django administration for creating staff accounts and other superuser-level maintenance.

Default grade and division bands are created by the initial migration and can be changed in Django administration. School name, Urdu name, logo, address, contact details, registration number, U-DISE code, and marksheet accent color are managed under **School settings**.

## Student roster spreadsheet

The dashboard's **Student data tools** accepts `.csv` and `.xlsx` files. The first row must contain these column headings:

```text
full_name, admission_number, roll_number, father_name, mother_name, date_of_birth, class_name, section, academic_session
```

Use ISO dates (`YYYY-MM-DD`) in CSV files. Referenced classes, sections, and academic sessions must already exist. Imports are validated as a batch: if a row is invalid, no students from that upload are added. Student records can be exported as CSV or Excel.

## Backups

Superusers can download a JSON database backup and restore it from the **Database backup** dashboard page. Restoring requires typing `RESTORE` and replaces the database contents, including staff accounts and sessions; sign in again with an account in the backup afterward. The database backup contains file paths, not uploaded image files, so back up the `media/` directory separately.

## Tests

```powershell
python manage.py test
```

## Render test deployment

The root `render.yaml` Blueprint creates a new Render PostgreSQL database with no school records, plus a free web service. Database migrations add the built-in grade, division, and reference-program defaults. To deploy:

1. Push the project to GitHub.
2. In Render, choose **New → Blueprint**, connect the repository, and apply the Blueprint.
3. Wait for the build and deploy to finish, then open the generated `onrender.com` address.
4. Sign in at `/staff/login/` with username `schooladmin` and the generated `DJANGO_BOOTSTRAP_ADMIN_PASSWORD` from the web service's Environment page.
5. Change the generated password after signing in, then add the school's records.

This free configuration is for testing only. Render's free PostgreSQL database expires 30 days after creation, and the free web service spins down when idle. Uploaded photos and logos are not served by this production setup and would not persist across restarts or redeploys. Do not upload images or enter real student data until switching to durable database and media storage. The new database is separate from the local `db.sqlite3`; local data is not changed or uploaded.

Render sets `DJANGO_SECRET_KEY` and the generated hostname through the Blueprint. `DJANGO_DEBUG=false` is set for deployment, and static assets are collected and served by WhiteNoise. For a production deployment, use persistent PostgreSQL, durable media storage, and regular backups.

The startup bootstrap command creates the `schooladmin` superuser only when it does not already exist, and never resets an existing account's password. Its password is generated by Render and is not stored in this repository.

Never commit `db.sqlite3`, uploaded media, or production secrets. Do not reuse sample credentials.
