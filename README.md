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

admin
User@123I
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
   Staff result pages, result searches, and verification pages show English alongside a local Urdu-script transliteration. Transliteration is approximate, not a translation, and student data is not sent to an external service.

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

## Deployment notes

Before exposing the application publicly, set a private `DJANGO_SECRET_KEY`, set `DJANGO_DEBUG=false`, and set `DJANGO_ALLOWED_HOSTS` to the deployment hostnames. Configure HTTPS, production static/media serving, and secure backups. Do not commit `db.sqlite3`, uploaded media, or production secrets.
