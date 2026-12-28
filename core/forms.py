from django import forms
from django.contrib.auth.forms import AuthenticationForm
from django.core.exceptions import ValidationError
from django.forms import inlineformset_factory

from .models import (
    AcademicSession,
    AttendanceRecord,
    DivisionRule,
    Examination,
    ExaminationSubject,
    GradeRule,
    Inquiry,
    Program,
    SchoolClass,
    SchoolProfile,
    Section,
    Student,
    Subject,
)


class InquiryForm(forms.ModelForm):
    class Meta:
        model = Inquiry
        fields = ("name", "email", "phone", "message")
        widgets = {
            "name": forms.TextInput(attrs={"autocomplete": "name"}),
            "email": forms.EmailInput(attrs={"autocomplete": "email"}),
            "phone": forms.TextInput(attrs={"autocomplete": "tel"}),
            "message": forms.Textarea(attrs={"rows": 5}),
        }


class StaffAuthenticationForm(AuthenticationForm):
    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if not user.is_staff:
            raise ValidationError("This account does not have staff access.", code="staff_required")


class StudentForm(forms.ModelForm):
    class Meta:
        model = Student
        fields = (
            "full_name",
            "photo",
            "admission_number",
            "roll_number",
            "father_name",
            "mother_name",
            "date_of_birth",
            "school_section",
            "academic_session",
            "is_active",
        )
        widgets = {"date_of_birth": forms.DateInput(attrs={"type": "date"})}

    def clean_photo(self):
        photo = self.cleaned_data.get("photo")
        if photo and photo.size > 5 * 1024 * 1024:
            raise forms.ValidationError("Student photos must be smaller than 5 MB.")
        return photo


class AcademicSessionForm(forms.ModelForm):
    class Meta:
        model = AcademicSession
        fields = ("name", "start_date", "end_date", "is_active")
        widgets = {
            "start_date": forms.DateInput(attrs={"type": "date"}),
            "end_date": forms.DateInput(attrs={"type": "date"}),
        }


class SchoolClassForm(forms.ModelForm):
    class Meta:
        model = SchoolClass
        fields = ("name", "sort_order")


class SectionForm(forms.ModelForm):
    class Meta:
        model = Section
        fields = ("school_class", "name")


class ProgramForm(forms.ModelForm):
    class Meta:
        model = Program
        fields = ("name", "description", "duration", "sort_order", "is_active")


class SubjectForm(forms.ModelForm):
    class Meta:
        model = Subject
        fields = ("name", "code", "category", "sort_order", "is_active")


class ExaminationForm(forms.ModelForm):
    class Meta:
        model = Examination
        fields = ("name", "school_class", "academic_session", "examination_date", "results_published")
        widgets = {"examination_date": forms.DateInput(attrs={"type": "date"})}


class AttendanceRecordForm(forms.ModelForm):
    class Meta:
        model = AttendanceRecord
        fields = ("student", "academic_session", "days_present", "total_days")


class GradeRuleForm(forms.ModelForm):
    class Meta:
        model = GradeRule
        fields = ("minimum_percentage", "grade", "remark")


class DivisionRuleForm(forms.ModelForm):
    class Meta:
        model = DivisionRule
        fields = ("minimum_percentage", "name")


class SchoolProfileForm(forms.ModelForm):
    class Meta:
        model = SchoolProfile
        fields = (
            "name",
            "urdu_name",
            "logo",
            "address",
            "phone",
            "email",
            "registration_number",
            "udise_code",
            "marksheet_accent",
        )

    def clean_logo(self):
        logo = self.cleaned_data.get("logo")
        if logo and logo.size > 5 * 1024 * 1024:
            raise forms.ValidationError("School logos must be smaller than 5 MB.")
        return logo


ExaminationSubjectFormSet = inlineformset_factory(
    Examination,
    ExaminationSubject,
    fields=("subject", "maximum_marks", "passing_marks", "sort_order"),
    extra=1,
    can_delete=True,
)


class ClassMarksForm(forms.Form):
    def __init__(self, *, examination_subjects, students, existing_marks=None, data=None):
        super().__init__(data=data)
        existing_marks = existing_marks or {}
        self.mark_keys = []
        self.grid_rows = []

        for student in students:
            cells = []
            for exam_subject in examination_subjects:
                key = f"mark_{student.pk}_{exam_subject.pk}"
                absent_key = f"absent_{student.pk}_{exam_subject.pk}"
                existing = existing_marks.get((student.pk, exam_subject.pk))
                self.fields[key] = forms.DecimalField(
                    required=False,
                    min_value=0,
                    max_value=exam_subject.maximum_marks,
                    decimal_places=2,
                    max_digits=7,
                    label="",
                    widget=forms.NumberInput(
                        attrs={
                            "class": "mark-input",
                            "step": "0.01",
                            "min": "0",
                            "max": str(exam_subject.maximum_marks),
                            "aria-label": f"{student.full_name} {exam_subject.subject.name} marks",
                        }
                    ),
                    initial=existing.marks_obtained if existing and not existing.is_absent else None,
                )
                self.fields[absent_key] = forms.BooleanField(
                    required=False,
                    label="Absent",
                    initial=existing.is_absent if existing else False,
                )
                self.mark_keys.append((student, exam_subject, key, absent_key))
                cells.append(
                    {
                        "examination_subject": exam_subject,
                        "mark": self[key],
                        "absent": self[absent_key],
                    }
                )
            self.grid_rows.append({"student": student, "cells": cells})

    def clean(self):
        cleaned_data = super().clean()
        for student, exam_subject, mark_key, absent_key in self.mark_keys:
            marks = cleaned_data.get(mark_key)
            absent = cleaned_data.get(absent_key, False)
            if absent and marks not in (None, 0):
                self.add_error(mark_key, "Enter zero marks or leave blank when absent.")
            if marks is not None and marks > exam_subject.maximum_marks:
                self.add_error(mark_key, "Marks cannot exceed the subject maximum.")
        return cleaned_data


class StudentResultSearchForm(forms.Form):
    admission_number = forms.CharField(max_length=40, label="Enrollment number")
    date_of_birth = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}))
    examination = forms.ModelChoiceField(queryset=Examination.objects.none())

    def __init__(self, *args, examinations=None, **kwargs):
        super().__init__(*args, **kwargs)
        if examinations is not None:
            self.fields["examination"].queryset = examinations


class StudentImportForm(forms.Form):
    file = forms.FileField(help_text="Upload a CSV or .xlsx student roster.")

    def clean_file(self):
        file = self.cleaned_data["file"]
        if not file.name.lower().endswith((".csv", ".xlsx")):
            raise forms.ValidationError("Upload a .csv or .xlsx file.")
        if file.size > 5 * 1024 * 1024:
            raise forms.ValidationError("The roster file must be smaller than 5 MB.")
        return file


class DatabaseRestoreForm(forms.Form):
    file = forms.FileField(help_text="Choose a JSON backup created from this system.")
    confirmation = forms.CharField(
        label='Type "RESTORE" to confirm',
        max_length=20,
        widget=forms.TextInput(attrs={"autocomplete": "off"}),
    )

    def clean_confirmation(self):
        confirmation = self.cleaned_data["confirmation"]
        if confirmation != "RESTORE":
            raise forms.ValidationError('Type "RESTORE" to confirm replacing the database contents.')
        return confirmation

    def clean_file(self):
        file = self.cleaned_data["file"]
        if not file.name.lower().endswith(".json"):
            raise forms.ValidationError("Upload a JSON backup file.")
        if file.size > 50 * 1024 * 1024:
            raise forms.ValidationError("The backup file must be smaller than 50 MB.")
        return file
