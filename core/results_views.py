import base64
import csv
import io
import json
import tempfile
from pathlib import Path
from zipfile import BadZipFile

import qrcode
from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.auth.decorators import user_passes_test
from django.contrib.auth.views import LoginView
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.db.models.deletion import ProtectedError
from django.http import Http404, HttpResponse, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.html import escape
from django.utils.text import slugify
from django.views.decorators.http import require_http_methods
from openpyxl import Workbook
from openpyxl.utils.exceptions import InvalidFileException
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Image as PDFImage
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .forms import (
    AcademicSessionForm,
    AttendanceRecordForm,
    ClassMarksForm,
    DatabaseRestoreForm,
    DivisionRuleForm,
    ExaminationForm,
    ExaminationSubjectFormSet,
    GradeRuleForm,
    ProgramForm,
    SchoolClassForm,
    SchoolProfileForm,
    SectionForm,
    StaffAuthenticationForm,
    StudentImportForm,
    StudentForm,
    StudentResultSearchForm,
    SubjectForm,
)
from .models import (
    AcademicSession,
    AttendanceRecord,
    DivisionRule,
    Examination,
    GradeRule,
    Program,
    SchoolClass,
    SchoolProfile,
    Section,
    Student,
    StudentMark,
    Subject,
)
from .result_services import calculate_exam_results
from .student_data import (
    STUDENT_COLUMNS,
    StudentImportError,
    create_student_from_row,
    read_student_rows,
    safe_spreadsheet_values,
    student_export_values,
)


class StaffLoginView(LoginView):
    template_name = "core/login.html"
    form_class = StaffAuthenticationForm
    redirect_authenticated_user = True

    def get_success_url(self):
        return self.get_redirect_url() or reverse("results_dashboard")


def _staff_required(user):
    return user.is_authenticated and user.is_staff


STAFF_MANAGEMENT_CONFIGS = {
    "programs": {
        "title": "Programs and departments",
        "description": "Manage the courses shown on the public website.",
        "model": Program,
        "form": ProgramForm,
        "queryset": lambda: Program.objects.all(),
        "columns": (("Program", "name"), ("Duration", "duration"), ("Order", "sort_order"), ("Active", "is_active")),
        "deletable": True,
    },
    "students": {
        "title": "Students",
        "description": "Add, search, update, or remove student records.",
        "model": Student,
        "form": StudentForm,
        "queryset": lambda: Student.objects.select_related(
            "school_section__school_class", "academic_session"
        ),
        "columns": (
            ("Enrollment", "admission_number"),
            ("Student", "full_name"),
            ("Class / section", "school_section"),
            ("Session", "academic_session"),
            ("Status", "is_active"),
        ),
        "search": True,
        "deletable": True,
    },
    "sessions": {
        "title": "Academic sessions",
        "description": "Set up school years and their active dates.",
        "model": AcademicSession,
        "form": AcademicSessionForm,
        "queryset": lambda: AcademicSession.objects.all(),
        "columns": (("Session", "name"), ("Start", "start_date"), ("End", "end_date"), ("Active", "is_active")),
        "deletable": True,
    },
    "classes": {
        "title": "Classes",
        "description": "Create class levels and set their display order.",
        "model": SchoolClass,
        "form": SchoolClassForm,
        "queryset": lambda: SchoolClass.objects.all(),
        "columns": (("Class", "name"), ("Display order", "sort_order")),
        "deletable": True,
    },
    "sections": {
        "title": "Sections",
        "description": "Create sections within each class.",
        "model": Section,
        "form": SectionForm,
        "queryset": lambda: Section.objects.select_related("school_class"),
        "columns": (("Class", "school_class"), ("Section", "name")),
        "deletable": True,
    },
    "subjects": {
        "title": "Subjects",
        "description": "Configure scholastic and co-scholastic subjects.",
        "model": Subject,
        "form": SubjectForm,
        "queryset": lambda: Subject.objects.all(),
        "columns": (("Code", "code"), ("Subject", "name"), ("Category", "category"), ("Active", "is_active")),
        "deletable": True,
    },
    "examinations": {
        "title": "Examinations",
        "description": "Set up exams and configure each subject's maximum and passing marks.",
        "model": Examination,
        "form": ExaminationForm,
        "formset": ExaminationSubjectFormSet,
        "queryset": lambda: Examination.objects.select_related("school_class", "academic_session"),
        "columns": (
            ("Examination", "name"),
            ("Class", "school_class"),
            ("Session", "academic_session"),
            ("Published", "results_published"),
        ),
        "deletable": True,
    },
    "attendance": {
        "title": "Attendance",
        "description": "Record each student's attendance for their academic session.",
        "model": AttendanceRecord,
        "form": AttendanceRecordForm,
        "queryset": lambda: AttendanceRecord.objects.select_related("student", "academic_session"),
        "columns": (
            ("Student", "student"),
            ("Session", "academic_session"),
            ("Present", "days_present"),
            ("Total days", "total_days"),
        ),
        "deletable": True,
    },
    "grades": {
        "title": "Grade bands",
        "description": "Set the minimum percentage, grade, and remark for each result band.",
        "model": GradeRule,
        "form": GradeRuleForm,
        "queryset": lambda: GradeRule.objects.all(),
        "columns": (("Minimum %", "minimum_percentage"), ("Grade", "grade"), ("Remark", "remark")),
        "deletable": True,
    },
    "divisions": {
        "title": "Division bands",
        "description": "Configure the percentage thresholds for result divisions.",
        "model": DivisionRule,
        "form": DivisionRuleForm,
        "queryset": lambda: DivisionRule.objects.all(),
        "columns": (("Minimum %", "minimum_percentage"), ("Division", "name")),
        "deletable": True,
    },
    "school-settings": {
        "title": "School settings",
        "description": "Update school branding, contact details, registration codes, and marksheet color.",
        "model": SchoolProfile,
        "form": SchoolProfileForm,
        "queryset": lambda: SchoolProfile.objects.all(),
        "columns": (("School", "name"), ("Phone", "phone"), ("Address", "address")),
        "singleton": True,
        "deletable": False,
    },
}


STAFF_MANAGEMENT_SECTIONS = (
    "programs",
    "students",
    "sessions",
    "classes",
    "sections",
    "subjects",
    "examinations",
    "attendance",
    "grades",
    "divisions",
    "school-settings",
)


def _profile():
    profile, _ = SchoolProfile.objects.get_or_create(pk=1)
    return profile


def _save_marks_form(form, existing_marks):
    with transaction.atomic():
        for student, exam_subject, mark_key, absent_key in form.mark_keys:
            marks = form.cleaned_data[mark_key]
            absent = form.cleaned_data[absent_key]
            existing = existing_marks.get((student.pk, exam_subject.pk))
            if marks is None and not absent:
                if existing:
                    existing.delete()
                continue
            record = existing or StudentMark(student=student, examination_subject=exam_subject)
            record.marks_obtained = 0 if absent else marks
            record.is_absent = absent
            record.save()


def _exam_result(examination, student_id):
    return next(
        (result for result in calculate_exam_results(examination) if result["student"].pk == student_id),
        None,
    )


def _verification_url(request, result, examination):
    return request.build_absolute_uri(
        reverse(
            "result_verify",
            kwargs={
                "token": result["student"].verification_token,
                "examination_id": examination.pk,
            },
        )
    )


def _qr_data_uri(value):
    qr_image = qrcode.make(value)
    buffer = io.BytesIO()
    qr_image.save(buffer, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode("ascii")


def _marksheet_context(request, examination, result, school=None):
    verification_url = _verification_url(request, result, examination)
    result["verification_url"] = verification_url
    result["qr_data_uri"] = _qr_data_uri(verification_url)
    return {
        "examination": examination,
        "result": result,
        "school": school or _profile(),
    }


@require_http_methods(["GET", "POST"])
def staff_login(request):
    if request.user.is_authenticated and request.user.is_staff:
        return redirect("results_dashboard")
    return StaffLoginView.as_view()(request)


@require_http_methods(["POST"])
def staff_logout(request):
    if not request.user.is_authenticated or not request.user.is_staff:
        return HttpResponseForbidden()
    logout(request)
    return redirect("staff_login")


@user_passes_test(_staff_required, login_url="staff_login")
def results_dashboard(request):
    examinations = Examination.objects.select_related("school_class", "academic_session")
    exam_id = request.GET.get("examination", "")
    selected_exam = examinations.filter(pk=int(exam_id)).first() if exam_id.isdigit() else None
    if selected_exam is None:
        selected_exam = examinations.first()
    results = calculate_exam_results(selected_exam) if selected_exam else []
    context = {
        "total_students": Student.objects.filter(is_active=True).count(),
        "total_classes": SchoolClass.objects.count(),
        "total_examinations": Examination.objects.count(),
        "passed_students": sum(result["status"] == "Pass" for result in results),
        "failed_students": sum(result["status"] == "Fail" for result in results),
        "incomplete_students": sum(result["status"] == "Incomplete" for result in results),
        "examinations": examinations,
        "selected_exam": selected_exam,
        "results": results,
    }
    return render(request, "core/results_dashboard.html", context)


@user_passes_test(_staff_required, login_url="staff_login")
def staff_management_home(request):
    sections = [
        {"slug": slug, **STAFF_MANAGEMENT_CONFIGS[slug]}
        for slug in STAFF_MANAGEMENT_SECTIONS
    ]
    return render(request, "core/staff_management_home.html", {"sections": sections})


@user_passes_test(_staff_required, login_url="staff_login")
@require_http_methods(["GET", "POST"])
def staff_manage(request, section, record_id=None):
    config = STAFF_MANAGEMENT_CONFIGS.get(section)
    if config is None:
        raise Http404("Unknown management section.")

    if config.get("singleton"):
        record = _profile()
        if record_id not in (None, record.pk):
            raise Http404("School settings were not found.")
    elif record_id is not None:
        record = get_object_or_404(config["model"], pk=record_id)
    elif section == "examinations":
        record = Examination()
    else:
        record = None

    form = config["form"](request.POST or None, request.FILES or None, instance=record)
    formset_class = config.get("formset")
    formset = None
    if formset_class:
        formset = formset_class(
            request.POST or None,
            instance=record,
            prefix="subjects",
        )

    if request.method == "POST":
        if request.POST.get("action") == "delete":
            if not record or not record.pk or not config.get("deletable"):
                return HttpResponseForbidden()
            try:
                record.delete()
            except ProtectedError:
                messages.error(request, "This record is in use and cannot be deleted.")
            else:
                messages.success(request, f"{config['title']} record deleted.")
                return redirect("staff_manage", section=section)
        elif form.is_valid() and (formset is None or formset.is_valid()):
            try:
                with transaction.atomic():
                    saved_record = form.save()
                    if formset is not None:
                        formset.instance = saved_record
                        formset.save()
            except IntegrityError:
                messages.error(request, "That record conflicts with an existing record. Check the values and try again.")
            else:
                messages.success(request, f"{config['title']} saved.")
                return redirect("staff_manage", section=section)

    queryset = config["queryset"]()
    search_query = request.GET.get("q", "").strip() if config.get("search") else ""
    if search_query:
        queryset = queryset.filter(
            Q(full_name__icontains=search_query)
            | Q(admission_number__icontains=search_query)
            | Q(father_name__icontains=search_query)
            | Q(mother_name__icontains=search_query)
        )
    records = list(queryset[:200])
    rows = []
    for item in records:
        cells = []
        for label, attr in config["columns"]:
            value = getattr(item, attr)
            if isinstance(value, bool):
                value = ("Active" if value else "Inactive") if label in {"Status", "Active"} else ("Yes" if value else "No")
            cells.append({"label": label, "value": str(value) if value is not None else "—"})
        rows.append({"record": item, "cells": cells})
    return render(
        request,
        "core/staff_manage.html",
        {
            "section": section,
            "config": config,
            "form": form,
            "formset": formset,
            "record": record,
            "rows": rows,
            "search_query": search_query,
        },
    )


@user_passes_test(_staff_required, login_url="staff_login")
@require_http_methods(["GET", "POST"])
def class_marks_entry(request):
    examinations = Examination.objects.select_related("school_class", "academic_session")
    exam_id = request.POST.get("examination") or request.GET.get("examination")
    examination = examinations.filter(pk=int(exam_id)).first() if str(exam_id or "").isdigit() else None
    form = None
    students = []
    examination_subjects = []

    if examination:
        examination_subjects = list(examination.subjects.select_related("subject"))
        students = list(
            Student.objects.filter(
                academic_session=examination.academic_session,
                school_section__school_class=examination.school_class,
                is_active=True,
            )
            .select_related("school_section")
            .order_by("school_section__name", "roll_number", "full_name")
        )
        existing_marks = {
            (mark.student_id, mark.examination_subject_id): mark
            for mark in StudentMark.objects.filter(
                examination_subject__examination=examination,
                student__in=students,
            )
        }
        form = ClassMarksForm(
            examination_subjects=examination_subjects,
            students=students,
            existing_marks=existing_marks,
            data=request.POST if request.method == "POST" else None,
        )

        if request.method == "POST" and form.is_valid():
            _save_marks_form(form, existing_marks)
            messages.success(request, "Marks were saved and validated for the selected class.")
            return redirect(f"{reverse('class_marks_entry')}?examination={examination.pk}")

    return render(
        request,
        "core/class_marks_entry.html",
        {
            "examinations": examinations,
            "selected_exam": examination,
            "examination_subjects": examination_subjects,
            "students": students,
            "form": form,
        },
    )


@user_passes_test(_staff_required, login_url="staff_login")
@require_http_methods(["GET", "POST"])
def student_marks_entry(request, student_id):
    student = get_object_or_404(
        Student.objects.select_related("school_section__school_class", "academic_session"),
        pk=student_id,
        is_active=True,
    )
    examinations = Examination.objects.filter(
        school_class=student.school_section.school_class,
        academic_session=student.academic_session,
    ).select_related("school_class", "academic_session")
    exam_id = request.POST.get("examination") or request.GET.get("examination")
    examination = examinations.filter(pk=int(exam_id)).first() if str(exam_id or "").isdigit() else None
    if examination is None and not exam_id:
        examination = examinations.first()

    form = None
    examination_subjects = []
    preview = None
    if examination:
        examination_subjects = sorted(
            examination.subjects.select_related("subject"),
            key=lambda item: (item.category != "scholastic", item.sort_order, item.subject.name),
        )
        existing_marks = {
            (mark.student_id, mark.examination_subject_id): mark
            for mark in StudentMark.objects.filter(
                student=student,
                examination_subject__examination=examination,
            )
        }
        form = ClassMarksForm(
            examination_subjects=examination_subjects,
            students=[student],
            existing_marks=existing_marks,
            data=request.POST if request.method == "POST" else None,
        )
        if request.method == "POST" and form.is_valid():
            _save_marks_form(form, existing_marks)
            messages.success(request, f"Marks saved for {student.full_name}.")
            return redirect(f"{reverse('student_marks_entry', args=[student.pk])}?examination={examination.pk}")
        result = _exam_result(examination, student.pk)
        if result:
            preview = {
                "examination": examination,
                "result": result,
                "school": _profile(),
            }

    return render(
        request,
        "core/student_marks_entry.html",
        {
            "student": student,
            "examinations": examinations,
            "selected_exam": examination,
            "examination_subjects": examination_subjects,
            "form": form,
            "preview": preview,
            "grade_rules": GradeRule.objects.all(),
            "division_rules": DivisionRule.objects.all(),
        },
    )


@user_passes_test(_staff_required, login_url="staff_login")
def marksheet_preview(request, examination_id, student_id):
    examination = get_object_or_404(
        Examination.objects.select_related("school_class", "academic_session"),
        pk=examination_id,
    )
    result = _exam_result(examination, student_id)
    if result is None:
        raise Http404("Student is not enrolled in this examination.")
    return render(request, "core/marksheet.html", _marksheet_context(request, examination, result))


@user_passes_test(_staff_required, login_url="staff_login")
def class_marksheets_preview(request, examination_id):
    examination = get_object_or_404(
        Examination.objects.select_related("school_class", "academic_session"),
        pk=examination_id,
    )
    results = calculate_exam_results(examination)
    school = _profile()
    contexts = [_marksheet_context(request, examination, result, school) for result in results]
    return render(
        request,
        "core/marksheet_bundle.html",
        {"examination": examination, "school": _profile(), "mark_sheets": contexts},
    )


def _pdf_image(path, width, height):
    image = PDFImage(str(path), width=width, height=height, kind="proportional")
    image.drawHeight = height
    image.drawWidth = width
    return image


def _pdf_marksheet_response(examination, results, filename):
    from django.conf import settings

    profile = _profile()
    accent = colors.HexColor(profile.marksheet_accent)
    output = io.BytesIO()

    def draw_marksheet_frame(canvas, _document):
        canvas.saveState()
        page_width, page_height = A4
        canvas.setStrokeColor(colors.HexColor("#c7a86a"))
        canvas.setLineWidth(0.6)
        canvas.rect(7 * mm, 7 * mm, page_width - 14 * mm, page_height - 14 * mm)
        canvas.setStrokeColor(accent)
        canvas.setLineWidth(2.2)
        canvas.line(15 * mm, page_height - 12 * mm, page_width - 15 * mm, page_height - 12 * mm)
        canvas.restoreState()

    document = SimpleDocTemplate(
        output,
        pagesize=A4,
        leftMargin=15 * mm,
        rightMargin=15 * mm,
        topMargin=12 * mm,
        bottomMargin=12 * mm,
        title=f"{profile.name} - {examination.name}",
    )
    base_styles = getSampleStyleSheet()
    school_style = ParagraphStyle(
        "SchoolName",
        parent=base_styles["Title"],
        fontName="Helvetica-Bold",
        fontSize=17,
        leading=21,
        textColor=accent,
        alignment=TA_CENTER,
        spaceAfter=3,
    )
    small_center = ParagraphStyle(
        "SmallCenter",
        parent=base_styles["Normal"],
        fontSize=8,
        leading=11,
        alignment=TA_CENTER,
    )
    section_style = ParagraphStyle(
        "SectionTitle",
        parent=base_styles["Heading3"],
        fontSize=11,
        leading=14,
        textColor=accent,
        spaceBefore=7,
        spaceAfter=4,
    )
    story = []
    default_logo = settings.BASE_DIR / "core" / "static" / "core" / "madarsa-logo.png"

    for result_index, result in enumerate(results):
        student = result["student"]
        logo_path = profile.logo.path if profile.logo and profile.logo.storage.exists(profile.logo.name) else default_logo
        school_contact = (
            f"{escape(profile.address)}<br/>Phone: {escape(profile.phone)}"
            + (f" | {escape(profile.email)}" if profile.email else "")
            + (f"<br/>Registration: {escape(profile.registration_number)}" if profile.registration_number else "")
            + (f" | U-DISE: {escape(profile.udise_code)}" if profile.udise_code else "")
        )
        school_block = Table(
            [
                [Paragraph(escape(profile.name), school_style)],
                [Paragraph(school_contact, small_center)],
            ]
        )
        heading = Table([[_pdf_image(logo_path, 22 * mm, 22 * mm), school_block]], colWidths=[27 * mm, 153 * mm])
        heading.setStyle(
            TableStyle(
                [
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("LINEBELOW", (0, 0), (-1, -1), 2, accent),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                ]
            )
        )
        story.extend([heading, Spacer(1, 5)])
        exam_heading = Table(
            [[Paragraph(
                f"{escape(examination.name)}  |  {escape(examination.school_class.name)}  |  "
                f"{escape(examination.academic_session.name)}",
                small_center,
            )]],
            colWidths=[180 * mm],
        )
        exam_heading.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), accent),
                    ("LINEBEFORE", (0, 0), (0, -1), 3, colors.HexColor("#c7a86a")),
                    ("TEXTCOLOR", (0, 0), (-1, -1), colors.white),
                    ("FONTNAME", (0, 0), (-1, -1), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 10),
                    ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                    ("TOPPADDING", (0, 0), (-1, -1), 9),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 9),
                ]
            )
        )
        story.extend([exam_heading, Spacer(1, 7)])

        student_details = [
            f"<b>Student:</b> {escape(student.full_name)}",
            f"<b>Enrollment no.:</b> {escape(student.admission_number)}",
            f"<b>Roll no.:</b> {student.roll_number}",
            f"<b>Father:</b> {escape(student.father_name)}",
            f"<b>Mother:</b> {escape(student.mother_name or '—')}",
            f"<b>Date of birth:</b> {student.date_of_birth:%d %b %Y}",
            f"<b>Section:</b> {escape(student.school_section.name)}",
        ]
        photo = ""
        if student.photo and student.photo.storage.exists(student.photo.name):
            photo = _pdf_image(student.photo.path, 24 * mm, 29 * mm)
        student_panel = Table(
            [[photo, Paragraph("<br/>".join(student_details), base_styles["Normal"])]],
            colWidths=[29 * mm, 151 * mm],
        )
        student_panel.setStyle(
            TableStyle(
                [
                    ("BOX", (0, 0), (-1, -1), 0.6, colors.HexColor("#dce4dc")),
                    ("LINEBEFORE", (0, 0), (0, -1), 2, accent),
                    ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f3f6f0")),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 7),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 7),
                    ("TOPPADDING", (0, 0), (-1, -1), 7),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
                ]
            )
        )
        story.extend([
            Paragraph("Student information", section_style),
            student_panel,
            Paragraph("Scholastic assessment", section_style),
        ])

        def subject_table(rows):
            data = [["Subject", "Maximum", "Pass mark", "Obtained", "Grade", "Status"]]
            for row in rows:
                mark = row["mark"]
                data.append(
                    [
                        row["examination_subject"].subject.name,
                        f'{row["examination_subject"].maximum_marks:g}',
                        f'{row["examination_subject"].passing_marks:g}',
                        "Absent" if mark and mark.is_absent else (f'{row["obtained"]:g}' if mark else "—"),
                        row["grade"],
                        "Pass" if row["passed"] else ("Fail" if mark else "Pending"),
                    ]
                )
            table = Table(data, colWidths=[75 * mm, 20 * mm, 20 * mm, 20 * mm, 17 * mm, 28 * mm], repeatRows=1)
            table.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), accent),
                        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                        ("FONTSIZE", (0, 0), (-1, -1), 8),
                        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f7f8f4")]),
                        ("GRID", (0, 0), (-1, -1), 0.4, colors.lightgrey),
                        ("FONTNAME", (3, 1), (3, -1), "Helvetica-Bold"),
                        ("TEXTCOLOR", (3, 1), (3, -1), accent),
                        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                        ("LEFTPADDING", (0, 0), (-1, -1), 5),
                        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                        ("TOPPADDING", (0, 0), (-1, -1), 5),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                    ]
                )
            )
            return table

        if result["scholastic_rows"]:
            story.append(subject_table(result["scholastic_rows"]))
        if result["co_scholastic_rows"]:
            story.append(Paragraph("Co-scholastic assessment", section_style))
            story.append(subject_table(result["co_scholastic_rows"]))

        summary = [
            ["Marks obtained", "Maximum marks", "Percentage", "Grade"],
            [
                f'{result["total_obtained"]:g}',
                f'{result["total_maximum"]:g}',
                f'{result["percentage"]:g}%',
                result["grade"],
            ],
            ["Result", "Division", "Class rank", "Attendance"],
            [
                result["status"],
                result["division"],
                str(result["class_rank"] or "—"),
                f'{result["attendance"]:g}%' if result["attendance"] is not None else "—",
            ],
        ]
        summary_table = Table(summary, colWidths=[45 * mm] * 4)
        summary_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eaf0e9")),
                    ("BACKGROUND", (0, 2), (-1, 2), colors.HexColor("#eaf0e9")),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTNAME", (0, 2), (-1, 2), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 8),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.lightgrey),
                    ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                    ("TEXTCOLOR", (0, 1), (-1, 1), accent),
                    ("FONTNAME", (0, 1), (-1, 1), "Helvetica-Bold"),
                    ("TOPPADDING", (0, 0), (-1, -1), 6),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ]
            )
        )
        story.extend([Spacer(1, 7), summary_table, Spacer(1, 6)])
        story.append(Paragraph(f'<b>Remarks:</b> {escape(result["remarks"])}', base_styles["Normal"]))

        qr = qrcode.make(result["verification_url"])
        qr_buffer = io.BytesIO()
        qr.save(qr_buffer, format="PNG")
        qr_buffer.seek(0)
        qr_flowable = PDFImage(qr_buffer, width=22 * mm, height=22 * mm)
        verification = Table(
            [[qr_flowable, Paragraph("Scan to verify this result.<br/>This marksheet is linked to a unique student verification code.", small_center)]],
            colWidths=[28 * mm, 55 * mm],
        )
        verification.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
        signatures = Table(
            [["Class teacher", "Examination controller"], ["", ""]],
            colWidths=[90 * mm, 90 * mm],
            rowHeights=[8 * mm, 10 * mm],
        )
        signatures.setStyle(
            TableStyle(
                [
                    ("LINEABOVE", (0, 1), (0, 1), 0.7, colors.black),
                    ("LINEABOVE", (1, 1), (1, 1), 0.7, colors.black),
                    ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                    ("FONTSIZE", (0, 0), (-1, -1), 8),
                ]
            )
        )
        closing = Table([[verification, signatures]], colWidths=[85 * mm, 95 * mm])
        closing.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "BOTTOM")]))
        story.extend([Spacer(1, 8), closing])
        if result_index < len(results) - 1:
            story.append(PageBreak())

    document.build(story, onFirstPage=draw_marksheet_frame, onLaterPages=draw_marksheet_frame)
    response = HttpResponse(output.getvalue(), content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response


@user_passes_test(_staff_required, login_url="staff_login")
def marksheet_pdf(request, examination_id, student_id):
    examination = get_object_or_404(
        Examination.objects.select_related("school_class", "academic_session"),
        pk=examination_id,
    )
    result = _exam_result(examination, student_id)
    if result is None:
        raise Http404("Student is not enrolled in this examination.")
    result["verification_url"] = _verification_url(request, result, examination)
    filename = f"{slugify(examination.name)}-{slugify(result['student'].admission_number)}.pdf"
    return _pdf_marksheet_response(examination, [result], filename)


@user_passes_test(_staff_required, login_url="staff_login")
def class_marksheets_pdf(request, examination_id):
    examination = get_object_or_404(
        Examination.objects.select_related("school_class", "academic_session"),
        pk=examination_id,
    )
    results = calculate_exam_results(examination)
    if not results:
        messages.error(request, "No active students were found for this examination.")
        return redirect("results_dashboard")
    for result in results:
        result["verification_url"] = _verification_url(request, result, examination)
    filename = f"{slugify(examination.name)}-{slugify(examination.school_class.name)}-marksheets.pdf"
    return _pdf_marksheet_response(examination, results, filename)


@require_http_methods(["GET", "POST"])
def result_search(request):
    published_examinations = Examination.objects.filter(results_published=True).select_related(
        "school_class",
        "academic_session",
    )
    form = StudentResultSearchForm(
        request.POST or None,
        examinations=published_examinations,
    )
    result = None
    examination = None
    search_error = None
    if request.method == "POST" and form.is_valid():
        examination = form.cleaned_data["examination"]
        student = Student.objects.filter(
            admission_number=form.cleaned_data["admission_number"].strip(),
            date_of_birth=form.cleaned_data["date_of_birth"],
            academic_session=examination.academic_session,
            school_section__school_class=examination.school_class,
            is_active=True,
        ).first()
        if student:
            result = _exam_result(examination, student.pk)
        if not result or not result["complete"]:
            search_error = "We could not find a published result matching those details."
        else:
            result = _marksheet_context(request, examination, result)
    return render(
        request,
        "core/result_search.html",
        {"form": form, "result_context": result, "search_error": search_error, "examination": examination},
    )


def result_verify(request, token, examination_id):
    student = get_object_or_404(Student, verification_token=token, is_active=True)
    examination = get_object_or_404(
        Examination.objects.filter(
            results_published=True,
            academic_session=student.academic_session,
            school_class=student.school_section.school_class,
        ).select_related("school_class", "academic_session"),
        pk=examination_id,
    )
    result = _exam_result(examination, student.pk)
    if not result or not result["complete"]:
        raise Http404("No published result is available for this student.")
    return render(
        request,
        "core/result_verification.html",
        {"examination": examination, "student": student, "result": result, "school": _profile()},
    )


@user_passes_test(_staff_required, login_url="staff_login")
@require_http_methods(["GET", "POST"])
def student_data_tools(request):
    form = StudentImportForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        try:
            imported_count = 0
            with transaction.atomic():
                for line_number, row in read_student_rows(form.cleaned_data["file"]):
                    create_student_from_row(row, line_number)
                    imported_count += 1
                    if imported_count > 5000:
                        raise StudentImportError("A single import may contain at most 5,000 students.")
                if not imported_count:
                    raise StudentImportError("The roster contains no student rows.")
            messages.success(request, f"Imported {imported_count} students successfully.")
            return redirect("student_data_tools")
        except (BadZipFile, InvalidFileException, StudentImportError, UnicodeDecodeError, ValueError, csv.Error) as exc:
            messages.error(request, str(exc))
    return render(request, "core/student_data_tools.html", {"form": form, "student_columns": STUDENT_COLUMNS})


@user_passes_test(_staff_required, login_url="staff_login")
def student_export(request):
    students = Student.objects.filter(is_active=True).select_related(
        "school_section__school_class",
        "academic_session",
    )
    export_format = request.GET.get("format", "csv").lower()
    if export_format == "xlsx":
        workbook = Workbook(write_only=True)
        sheet = workbook.create_sheet("Students")
        sheet.append(STUDENT_COLUMNS)
        for student in students:
            sheet.append(safe_spreadsheet_values(student_export_values(student)))
        output = io.BytesIO()
        workbook.save(output)
        response = HttpResponse(
            output.getvalue(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        response["Content-Disposition"] = 'attachment; filename="students.xlsx"'
        return response
    if export_format != "csv":
        return HttpResponse("Choose csv or xlsx.", status=400)
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="students.csv"'
    response.write("\ufeff")
    writer = csv.writer(response)
    writer.writerow(STUDENT_COLUMNS)
    for student in students:
        writer.writerow(safe_spreadsheet_values(student_export_values(student)))
    return response


@user_passes_test(_staff_required, login_url="staff_login")
@require_http_methods(["GET", "POST"])
def database_backup_restore(request):
    if not request.user.is_superuser:
        return HttpResponseForbidden("Only a superuser may restore a database backup.")
    form = DatabaseRestoreForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        temporary_path = None
        try:
            fixture = json.loads(form.cleaned_data["file"].read().decode("utf-8"))
            if not isinstance(fixture, list) or not fixture:
                raise ValueError("The backup must contain a non-empty JSON fixture.")
            allowed_app_labels = {"admin", "auth", "contenttypes", "core", "sessions"}
            for record in fixture:
                if (
                    not isinstance(record, dict)
                    or not isinstance(record.get("model"), str)
                    or not isinstance(record.get("fields"), dict)
                ):
                    raise ValueError("The file is not a valid Django database fixture.")
                if record["model"].split(".", 1)[0] not in allowed_app_labels:
                    raise ValueError("The backup contains an unsupported application model.")
            with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as temporary_file:
                temporary_file.write(json.dumps(fixture).encode("utf-8"))
                temporary_path = temporary_file.name
            with transaction.atomic():
                call_command("flush", interactive=False, verbosity=0)
                call_command("loaddata", temporary_path, verbosity=0)
        except (CommandError, IntegrityError, OSError, UnicodeDecodeError, ValueError) as exc:
            messages.error(request, f"Restore failed; existing data was kept. {exc}")
        else:
            return render(request, "core/restore_complete.html")
        finally:
            if temporary_path:
                Path(temporary_path).unlink(missing_ok=True)
    return render(request, "core/database_backup_restore.html", {"form": form})


@user_passes_test(_staff_required, login_url="staff_login")
def database_backup_download(request):
    if not request.user.is_superuser:
        return HttpResponseForbidden("Only a superuser may download a complete database backup.")
    output = io.StringIO()
    call_command("dumpdata", indent=2, stdout=output)
    response = HttpResponse(output.getvalue(), content_type="application/json")
    response["Content-Disposition"] = 'attachment; filename="madarsa-database-backup.json"'
    return response
