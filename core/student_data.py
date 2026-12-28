import csv
import io
from datetime import date, datetime

from django.core.exceptions import ValidationError
from django.utils.dateparse import parse_date
from openpyxl import load_workbook

from .models import AcademicSession, SchoolClass, Section, Student

STUDENT_COLUMNS = (
    "full_name",
    "admission_number",
    "roll_number",
    "father_name",
    "mother_name",
    "date_of_birth",
    "class_name",
    "section",
    "academic_session",
)


class StudentImportError(Exception):
    pass


def _normalize_header(value):
    return str(value or "").strip().lower().replace(" ", "_")


def read_student_rows(uploaded_file):
    if uploaded_file.name.lower().endswith(".csv"):
        stream = io.TextIOWrapper(uploaded_file.file, encoding="utf-8-sig", newline="")
        reader = csv.DictReader(stream)
        headers = [_normalize_header(header) for header in reader.fieldnames or ()]
        missing = set(STUDENT_COLUMNS) - set(headers)
        if missing:
            raise StudentImportError("Missing required columns: " + ", ".join(sorted(missing)))
        for line_number, values in enumerate(reader, start=2):
            if not any(values.values()):
                continue
            yield line_number, {
                _normalize_header(header): value
                for header, value in values.items()
                if header is not None
            }
        return

    workbook = load_workbook(uploaded_file, read_only=True, data_only=True)
    try:
        sheet = workbook.active
        iterator = sheet.iter_rows(values_only=True)
        headers = [_normalize_header(value) for value in next(iterator, ())]
        missing = set(STUDENT_COLUMNS) - set(headers)
        if missing:
            raise StudentImportError("Missing required columns: " + ", ".join(sorted(missing)))
        for line_number, values in enumerate(iterator, start=2):
            if not any(values):
                continue
            yield line_number, {
                header: value
                for header, value in zip(headers, values)
            }
    finally:
        workbook.close()


def _clean_date(value):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return parse_date(str(value or "").strip())


def create_student_from_row(row, line_number):
    try:
        school_class = SchoolClass.objects.get(name=str(row.get("class_name", "")).strip())
        section = Section.objects.get(
            school_class=school_class,
            name=str(row.get("section", "")).strip(),
        )
        academic_session = AcademicSession.objects.get(name=str(row.get("academic_session", "")).strip())
        student = Student(
            full_name=str(row.get("full_name", "")).strip(),
            admission_number=str(row.get("admission_number", "")).strip(),
            roll_number=int(row.get("roll_number")),
            father_name=str(row.get("father_name", "")).strip(),
            mother_name=str(row.get("mother_name") or "").strip(),
            date_of_birth=_clean_date(row.get("date_of_birth")),
            school_section=section,
            academic_session=academic_session,
        )
        student.full_clean()
        student.save()
        return student
    except (SchoolClass.DoesNotExist, Section.DoesNotExist, AcademicSession.DoesNotExist) as exc:
        raise StudentImportError(f"Row {line_number}: class, section, or academic session does not exist.") from exc
    except (TypeError, ValueError) as exc:
        raise StudentImportError(f"Row {line_number}: roll number or date of birth is invalid.") from exc
    except ValidationError as exc:
        raise StudentImportError(f"Row {line_number}: {'; '.join(exc.messages)}") from exc


def student_export_values(student):
    return (
        student.full_name,
        student.admission_number,
        student.roll_number,
        student.father_name,
        student.mother_name,
        student.date_of_birth.isoformat(),
        student.school_section.school_class.name,
        student.school_section.name,
        student.academic_session.name,
    )


def safe_spreadsheet_values(values):
    safe_values = []
    for value in values:
        if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
            value = "'" + value
        safe_values.append(value)
    return tuple(safe_values)
