import json
import io
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.exceptions import ValidationError
from django.test import TestCase, TransactionTestCase
from django.urls import reverse
from openpyxl import Workbook, load_workbook

from .models import (
    AcademicSession,
    AttendanceRecord,
    DivisionRule,
    Examination,
    ExaminationSubject,
    GradeRule,
    Program,
    SchoolClass,
    SchoolProfile,
    Section,
    Student,
    StudentMark,
    Subject,
    SubjectCategory,
)
from .result_services import calculate_exam_results


class ResultManagementTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.session = AcademicSession.objects.create(name="2026-2027")
        cls.school_class = SchoolClass.objects.create(name="Class 1", sort_order=1)
        cls.section = Section.objects.create(school_class=cls.school_class, name="A")
        cls.student = Student.objects.create(
            full_name="Amina Begum",
            admission_number="ADM-001",
            roll_number=1,
            father_name="Rahim Begum",
            mother_name="Salma Begum",
            date_of_birth="2015-04-12",
            school_section=cls.section,
            academic_session=cls.session,
        )
        cls.fail_student = Student.objects.create(
            full_name="Noor Ali",
            admission_number="ADM-002",
            roll_number=2,
            father_name="Karim Ali",
            date_of_birth="2015-06-08",
            school_section=cls.section,
            academic_session=cls.session,
        )
        cls.incomplete_student = Student.objects.create(
            full_name="Sana Khan",
            admission_number="ADM-003",
            roll_number=3,
            father_name="Imran Khan",
            date_of_birth="2015-02-20",
            school_section=cls.section,
            academic_session=cls.session,
        )
        cls.exam = Examination.objects.create(
            name="Term 1",
            school_class=cls.school_class,
            academic_session=cls.session,
            results_published=True,
        )
        cls.maths = Subject.objects.create(name="Mathematics", code="MATH")
        cls.urdu = Subject.objects.create(name="Urdu", code="URD")
        cls.art = Subject.objects.create(
            name="Art",
            code="ART",
            category=SubjectCategory.CO_SCHOLASTIC,
        )
        cls.maths_exam = ExaminationSubject.objects.create(
            examination=cls.exam,
            subject=cls.maths,
            maximum_marks=100,
            passing_marks=35,
        )
        cls.urdu_exam = ExaminationSubject.objects.create(
            examination=cls.exam,
            subject=cls.urdu,
            maximum_marks=100,
            passing_marks=35,
        )
        cls.art_exam = ExaminationSubject.objects.create(
            examination=cls.exam,
            subject=cls.art,
            maximum_marks=20,
            passing_marks=0,
        )
        StudentMark.objects.create(student=cls.student, examination_subject=cls.maths_exam, marks_obtained=90)
        StudentMark.objects.create(student=cls.student, examination_subject=cls.urdu_exam, marks_obtained=80)
        StudentMark.objects.create(student=cls.student, examination_subject=cls.art_exam, marks_obtained=18)
        StudentMark.objects.create(student=cls.fail_student, examination_subject=cls.maths_exam, marks_obtained=30)
        StudentMark.objects.create(student=cls.fail_student, examination_subject=cls.urdu_exam, marks_obtained=75)
        StudentMark.objects.create(student=cls.fail_student, examination_subject=cls.art_exam, marks_obtained=16)
        StudentMark.objects.create(student=cls.incomplete_student, examination_subject=cls.maths_exam, marks_obtained=50)
        AttendanceRecord.objects.create(
            student=cls.student,
            academic_session=cls.session,
            days_present=75,
            total_days=100,
        )

    def test_calculates_grades_division_pass_status_rank_and_attendance(self):
        results = {row["student"].pk: row for row in calculate_exam_results(self.exam)}

        passed = results[self.student.pk]
        self.assertEqual(passed["total_obtained"], Decimal("170"))
        self.assertEqual(passed["total_maximum"], Decimal("200"))
        self.assertEqual(passed["percentage"], Decimal("85.00"))
        self.assertEqual(passed["grade"], "A")
        self.assertEqual(passed["division"], "First Division")
        self.assertEqual(passed["status"], "Pass")
        self.assertEqual(passed["class_rank"], 1)
        self.assertEqual(passed["attendance"], Decimal("75.00"))
        self.assertEqual(len(passed["co_scholastic_rows"]), 1)

        failed = results[self.fail_student.pk]
        self.assertEqual(failed["status"], "Fail")
        self.assertEqual(failed["class_rank"], 2)
        self.assertIn("Mathematics", failed["remarks"])
        self.assertEqual(results[self.incomplete_student.pk]["status"], "Incomplete")
        self.assertIsNone(results[self.incomplete_student.pk]["class_rank"])

    def test_marks_are_rejected_when_they_exceed_subject_maximum(self):
        mark = StudentMark(
            student=self.student,
            examination_subject=self.maths_exam,
            marks_obtained=Decimal("100.01"),
        )

        with self.assertRaises(ValidationError):
            mark.full_clean()

    def test_non_staff_cannot_open_dashboard_or_staff_login(self):
        user_model = get_user_model()
        user_model.objects.create_user(username="family", password="safe-test-password")
        response = self.client.get(reverse("results_dashboard"))
        self.assertRedirects(response, f"{reverse('staff_login')}?next={reverse('results_dashboard')}")

        response = self.client.get(reverse("staff_manage", args=("students",)))
        self.assertRedirects(
            response,
            f"{reverse('staff_login')}?next={reverse('staff_manage', args=('students',))}",
        )

        response = self.client.post(
            reverse("staff_login"),
            {"username": "family", "password": "safe-test-password"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "does not have staff access")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_staff_can_save_class_wide_marks_and_preview_marksheet(self):
        staff = get_user_model().objects.create_user(
            username="examiner",
            password="safe-test-password",
            is_staff=True,
        )
        self.client.force_login(staff)
        post_data = {"examination": str(self.exam.pk)}
        for student in (self.student, self.fail_student, self.incomplete_student):
            for exam_subject in (self.maths_exam, self.urdu_exam, self.art_exam):
                post_data[f"mark_{student.pk}_{exam_subject.pk}"] = (
                    "18" if exam_subject.subject == self.art else "80"
                )

        response = self.client.post(reverse("class_marks_entry"), post_data)

        self.assertRedirects(
            response,
            f"{reverse('class_marks_entry')}?examination={self.exam.pk}",
        )
        self.assertEqual(
            StudentMark.objects.filter(examination_subject__examination=self.exam).count(),
            9,
        )
        response = self.client.get(
            reverse("student_marks_entry", args=(self.student.pk,)),
            {"examination": self.exam.pk},
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Live preview")
        self.assertContains(response, "marksheet-preview.js")
        self.assertContains(response, "data-preview-total")
        self.assertContains(response, "Preview · not saved")
        self.assertNotContains(response, "Scan to verify result")
        response = self.client.get(reverse("marksheet_preview", args=(self.exam.pk, self.student.pk)))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Scan to verify result")
        self.assertContains(response, "core/urdu-bilingual.js")
        self.assertContains(response, "data:image/png;base64,")

    def test_dashboard_shows_selected_exam_pass_and_fail_totals(self):
        staff = get_user_model().objects.create_user(
            username="dashboard",
            password="safe-test-password",
            is_staff=True,
        )
        self.client.force_login(staff)

        response = self.client.get(reverse("results_dashboard"), {"examination": self.exam.pk})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["passed_students"], 1)
        self.assertEqual(response.context["failed_students"], 1)
        self.assertEqual(response.context["incomplete_students"], 1)
        self.assertContains(response, "Create marksheet")
        self.assertContains(response, 'class="workspace-layout"')
        self.assertContains(response, "School database")
        self.assertNotContains(response, "core/urdu-bilingual.js")

    def test_student_marks_entry_includes_bilingual_transliteration(self):
        staff = get_user_model().objects.create_user(
            username="urdu-entry",
            password="safe-test-password",
            is_staff=True,
        )
        self.client.force_login(staff)

        response = self.client.get(
            reverse("student_marks_entry", args=(self.student.pk,)),
            {"examination": self.exam.pk},
        )

        self.assertNotContains(response, "core/urdu-bilingual.js")
        self.assertContains(response, "Student details")
        self.assertContains(response, "Mathematics")

    def test_staff_can_manage_public_course_catalog(self):
        staff = get_user_model().objects.create_user(
            username="course-manager",
            password="safe-test-password",
            is_staff=True,
        )
        self.client.force_login(staff)

        response = self.client.get(reverse("staff_manage", args=("programs",)))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Manage the courses shown on the public website.")

        response = self.client.post(
            reverse("staff_manage", args=("programs",)),
            {
                "name": "Quran Studies Updated",
                "description": "Current course information.",
                "duration": "",
                "sort_order": "20",
                "is_active": "on",
                "action": "save",
            },
        )

        self.assertRedirects(response, reverse("staff_manage", args=("programs",)))
        self.assertTrue(Program.objects.filter(name="Quran Studies Updated", is_active=True).exists())

    def test_staff_can_create_edit_and_delete_students_without_admin(self):
        staff = get_user_model().objects.create_user(
            username="registrar",
            password="safe-test-password",
            is_staff=True,
        )
        self.client.force_login(staff)

        response = self.client.get(reverse("staff_management_home"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "School settings")
        self.assertContains(response, "Programs and departments")

        response = self.client.get(reverse("staff_manage", args=("students",)))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Add students")
        self.assertNotContains(response, "admin:core_student")

        response = self.client.post(
            reverse("staff_manage", args=("students",)),
            {
                "full_name": "Hafsa Noor",
                "admission_number": "ADM-005",
                "roll_number": "4",
                "father_name": "Yusuf Noor",
                "mother_name": "Aisha Noor",
                "date_of_birth": "2016-03-10",
                "school_section": str(self.section.pk),
                "academic_session": str(self.session.pk),
                "is_active": "on",
                "action": "save",
            },
        )
        student = Student.objects.get(admission_number="ADM-005")
        self.assertRedirects(response, reverse("staff_manage", args=("students",)))

        response = self.client.post(
            reverse("staff_manage_edit", args=("students", student.pk)),
            {
                "full_name": "Hafsa Noor Updated",
                "admission_number": "ADM-005",
                "roll_number": "4",
                "father_name": "Yusuf Noor",
                "mother_name": "Aisha Noor",
                "date_of_birth": "2016-03-10",
                "school_section": str(self.section.pk),
                "academic_session": str(self.session.pk),
                "is_active": "on",
                "action": "save",
            },
        )
        self.assertRedirects(response, reverse("staff_manage", args=("students",)))
        student.refresh_from_db()
        self.assertEqual(student.full_name, "Hafsa Noor Updated")

        response = self.client.post(
            reverse("staff_manage_edit", args=("students", student.pk)),
            {"action": "delete"},
        )
        self.assertRedirects(response, reverse("staff_manage", args=("students",)))
        self.assertFalse(Student.objects.filter(pk=student.pk).exists())

    def test_staff_can_configure_academic_data_and_examination_subjects(self):
        staff = get_user_model().objects.create_user(
            username="school-manager",
            password="safe-test-password",
            is_staff=True,
        )
        self.client.force_login(staff)

        response = self.client.post(
            reverse("staff_manage", args=("sessions",)),
            {"name": "2027-2028", "start_date": "2027-04-01", "end_date": "2028-03-31", "is_active": "on"},
        )
        self.assertRedirects(response, reverse("staff_manage", args=("sessions",)))
        session = AcademicSession.objects.get(name="2027-2028")

        response = self.client.post(
            reverse("staff_manage", args=("classes",)),
            {"name": "Class 2", "sort_order": "2"},
        )
        self.assertRedirects(response, reverse("staff_manage", args=("classes",)))
        school_class = SchoolClass.objects.get(name="Class 2")

        response = self.client.post(
            reverse("staff_manage", args=("sections",)),
            {"school_class": str(school_class.pk), "name": "B"},
        )
        self.assertRedirects(response, reverse("staff_manage", args=("sections",)))

        response = self.client.post(
            reverse("staff_manage", args=("subjects",)),
            {"name": "Science", "code": "SCI", "category": SubjectCategory.SCHOLASTIC, "sort_order": "0", "is_active": "on"},
        )
        self.assertRedirects(response, reverse("staff_manage", args=("subjects",)))
        subject = Subject.objects.get(code="SCI")

        response = self.client.post(
            reverse("staff_manage", args=("examinations",)),
            {
                "name": "Midterm",
                "school_class": str(school_class.pk),
                "academic_session": str(session.pk),
                "examination_date": "",
                "subjects-TOTAL_FORMS": "1",
                "subjects-INITIAL_FORMS": "0",
                "subjects-MIN_NUM_FORMS": "0",
                "subjects-MAX_NUM_FORMS": "1000",
                "subjects-0-subject": str(subject.pk),
                "subjects-0-maximum_marks": "100",
                "subjects-0-passing_marks": "35",
                "subjects-0-sort_order": "0",
                "action": "save",
            },
        )
        self.assertRedirects(response, reverse("staff_manage", args=("examinations",)))
        examination = Examination.objects.get(name="Midterm")
        self.assertEqual(examination.subjects.get().maximum_marks, Decimal("100.00"))

    def test_staff_can_manage_attendance_grading_and_school_settings(self):
        staff = get_user_model().objects.create_user(
            username="office-manager",
            password="safe-test-password",
            is_staff=True,
        )
        self.client.force_login(staff)

        response = self.client.post(
            reverse("staff_manage", args=("attendance",)),
            {
                "student": str(self.fail_student.pk),
                "academic_session": str(self.session.pk),
                "days_present": "80",
                "total_days": "100",
                "action": "save",
            },
        )
        self.assertRedirects(response, reverse("staff_manage", args=("attendance",)))
        self.assertEqual(AttendanceRecord.objects.get(student=self.fail_student).percentage, Decimal("80.00"))

        response = self.client.post(
            reverse("staff_manage", args=("grades",)),
            {"minimum_percentage": "98.76", "grade": "Z+", "remark": "Excellent", "action": "save"},
        )
        self.assertRedirects(response, reverse("staff_manage", args=("grades",)))
        self.assertTrue(GradeRule.objects.filter(grade="Z+").exists())

        response = self.client.post(
            reverse("staff_manage", args=("divisions",)),
            {"minimum_percentage": "12.34", "name": "Special Division", "action": "save"},
        )
        self.assertRedirects(response, reverse("staff_manage", args=("divisions",)))
        self.assertTrue(DivisionRule.objects.filter(name="Special Division").exists())

        response = self.client.post(
            reverse("staff_manage", args=("school-settings",)),
            {
                "name": "Madarsa Test",
                "urdu_name": "مدرسہ",
                "address": "Main Road",
                "phone": "1234567890",
                "email": "school@example.test",
                "registration_number": "REG-1",
                "udise_code": "UDISE-1",
                "marksheet_accent": "#245c48",
                "action": "save",
            },
        )
        self.assertRedirects(response, reverse("staff_manage", args=("school-settings",)))
        self.assertEqual(SchoolProfile.objects.get(pk=1).name, "Madarsa Test")

    def test_staff_can_edit_one_students_marks(self):
        staff = get_user_model().objects.create_user(
            username="teacher",
            password="safe-test-password",
            is_staff=True,
        )
        self.client.force_login(staff)
        response = self.client.post(
            reverse("student_marks_entry", args=(self.student.pk,)),
            {
                "examination": self.exam.pk,
                f"mark_{self.student.pk}_{self.maths_exam.pk}": "88",
                f"mark_{self.student.pk}_{self.urdu_exam.pk}": "81",
                f"mark_{self.student.pk}_{self.art_exam.pk}": "17",
            },
        )

        self.assertRedirects(
            response,
            f"{reverse('student_marks_entry', args=(self.student.pk,))}?examination={self.exam.pk}",
        )
        self.assertEqual(
            StudentMark.objects.get(student=self.student, examination_subject=self.maths_exam).marks_obtained,
            Decimal("88"),
        )

    def test_public_result_search_requires_enrollment_and_date_of_birth(self):
        response = self.client.post(
            reverse("result_search"),
            {
                "admission_number": self.student.admission_number,
                "date_of_birth": "2015-04-12",
                "examination": self.exam.pk,
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.student.full_name)
        self.assertContains(response, "85.00%")

        response = self.client.post(
            reverse("result_search"),
            {
                "admission_number": self.student.admission_number,
                "date_of_birth": "2015-04-13",
                "examination": self.exam.pk,
            },
        )
        self.assertContains(response, "could not find a published result")
        self.assertNotContains(response, "85.00%")

    def test_published_result_can_be_verified_and_downloaded_as_pdf(self):
        staff = get_user_model().objects.create_user(
            username="controller",
            password="safe-test-password",
            is_staff=True,
        )
        self.client.force_login(staff)
        verify_url = reverse(
            "result_verify",
            args=(self.student.verification_token, self.exam.pk),
        )
        response = self.client.get(verify_url)
        self.assertContains(response, "Result verified")
        response = self.client.get(
            reverse("marksheet_pdf", args=(self.exam.pk, self.student.pk)),
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertTrue(response.content.startswith(b"%PDF"))

        for student in (self.fail_student, self.incomplete_student):
            response = self.client.get(reverse("marksheet_pdf", args=(self.exam.pk, student.pk)))
            self.assertEqual(response.status_code, 200)
            self.assertTrue(response.content.startswith(b"%PDF"))

        response = self.client.get(reverse("class_marksheets_pdf", args=(self.exam.pk,)))
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.content.startswith(b"%PDF"))

    def test_csv_roster_import_and_spreadsheet_export(self):
        staff = get_user_model().objects.create_user(
            username="registrar",
            password="safe-test-password",
            is_staff=True,
        )
        self.client.force_login(staff)
        csv_data = (
            b"full_name,admission_number,roll_number,father_name,mother_name,date_of_birth,class_name,section,academic_session\n"
            b"Zara Ali,ADM-004,4,Asif Ali,Noor Ali,2015-11-03,Class 1,A,2026-2027\n"
        )
        roster = SimpleUploadedFile("students.csv", csv_data, content_type="text/csv")

        response = self.client.post(reverse("student_data_tools"), {"file": roster})

        self.assertRedirects(response, reverse("student_data_tools"))
        self.assertTrue(Student.objects.filter(admission_number="ADM-004").exists())
        imported = Student.objects.get(admission_number="ADM-004")
        imported.full_name = "=HYPERLINK(\"https://example.invalid\")"
        imported.save(update_fields=["full_name"])

        response = self.client.get(reverse("student_export"), {"format": "csv"})
        self.assertIn(b"'=HYPERLINK", response.content)
        response = self.client.get(reverse("student_export"), {"format": "xlsx"})
        self.assertEqual(
            response["Content-Type"],
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        self.assertTrue(response.content.startswith(b"PK"))
        exported_workbook = load_workbook(io.BytesIO(response.content), read_only=True, data_only=True)
        self.assertIn(
            "'=HYPERLINK(\"https://example.invalid\")",
            [row[0].value for row in exported_workbook.active.iter_rows(min_row=2)],
        )
        exported_workbook.close()

    def test_excel_roster_import(self):
        staff = get_user_model().objects.create_user(
            username="excel-registrar",
            password="safe-test-password",
            is_staff=True,
        )
        self.client.force_login(staff)
        workbook = Workbook()
        sheet = workbook.active
        sheet.append(
            [
                "full_name",
                "admission_number",
                "roll_number",
                "father_name",
                "mother_name",
                "date_of_birth",
                "class_name",
                "section",
                "academic_session",
            ]
        )
        sheet.append(["Zara Ali", "ADM-005", 5, "Asif Ali", "Noor Ali", "2015-11-03", "Class 1", "A", "2026-2027"])
        output = io.BytesIO()
        workbook.save(output)
        roster = SimpleUploadedFile(
            "students.xlsx",
            output.getvalue(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )

        response = self.client.post(reverse("student_data_tools"), {"file": roster})

        self.assertRedirects(response, reverse("student_data_tools"))
        self.assertTrue(Student.objects.filter(admission_number="ADM-005").exists())

    def test_school_profile_defaults_are_available_for_marksheets(self):
        self.assertEqual(SchoolProfile.objects.get(pk=1).name, "Jamiatul-Banat Noorul Islam")


class DatabaseRestoreTests(TransactionTestCase):
    def test_only_superusers_can_download_database_backups(self):
        staff = get_user_model().objects.create_user(
            username="limited-staff",
            password="safe-test-password",
            is_staff=True,
        )
        self.client.force_login(staff)
        response = self.client.get(reverse("database_backup_download"))
        self.assertEqual(response.status_code, 403)

        admin = get_user_model().objects.create_superuser(
            username="backup-root",
            email="backup@example.com",
            password="safe-test-password",
        )
        self.client.force_login(admin)
        response = self.client.get(reverse("database_backup_download"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/json")
        self.assertTrue(json.loads(response.content))

    def test_superuser_can_restore_a_valid_database_fixture(self):
        admin = get_user_model().objects.create_superuser(
            username="root",
            email="root@example.com",
            password="safe-test-password",
        )
        self.client.force_login(admin)
        fixture = [
            {
                "model": "core.schoolprofile",
                "pk": 1,
                "fields": {
                    "name": "Restored Madarsa",
                    "urdu_name": "",
                    "logo": "",
                    "address": "Restore Road",
                    "phone": "7012345678",
                    "email": "",
                    "registration_number": "",
                    "udise_code": "",
                    "marksheet_accent": "#245c48",
                },
            }
        ]
        uploaded_backup = SimpleUploadedFile(
            "backup.json",
            json.dumps(fixture).encode("utf-8"),
            content_type="application/json",
        )

        response = self.client.post(
            reverse("database_backup_restore"),
            {"file": uploaded_backup, "confirmation": "RESTORE"},
        )

        self.assertContains(response, "Database restored")
        self.assertEqual(SchoolProfile.objects.get(pk=1).name, "Restored Madarsa")
        self.assertFalse(get_user_model().objects.exists())
