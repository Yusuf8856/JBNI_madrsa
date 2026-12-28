import uuid
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models
from django.db.models import F, Q
from django.utils import timezone


class Program(models.Model):
    name = models.CharField(max_length=120)
    description = models.TextField()
    duration = models.CharField(max_length=80, blank=True)
    sort_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["sort_order", "name"]

    def __str__(self):
        return self.name


class Notice(models.Model):
    title = models.CharField(max_length=160)
    body = models.TextField()
    published_at = models.DateTimeField(default=timezone.now)
    is_published = models.BooleanField(default=True)

    class Meta:
        ordering = ["-published_at"]

    def __str__(self):
        return self.title


class Inquiry(models.Model):
    name = models.CharField(max_length=120)
    email = models.EmailField()
    phone = models.CharField(max_length=30, blank=True)
    message = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.name} - {self.created_at:%Y-%m-%d}"


class AcademicSession(models.Model):
    name = models.CharField(max_length=30, unique=True)
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["-name"]

    def clean(self):
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValidationError({"end_date": "The end date must be on or after the start date."})

    def __str__(self):
        return self.name


class SchoolClass(models.Model):
    name = models.CharField(max_length=80, unique=True)
    sort_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "name"]
        verbose_name = "class"
        verbose_name_plural = "classes"

    def __str__(self):
        return self.name


class Section(models.Model):
    school_class = models.ForeignKey(SchoolClass, on_delete=models.CASCADE, related_name="sections")
    name = models.CharField(max_length=40)

    class Meta:
        ordering = ["school_class__sort_order", "school_class__name", "name"]
        constraints = [
            models.UniqueConstraint(fields=["school_class", "name"], name="unique_section_per_class"),
        ]

    def __str__(self):
        return f"{self.school_class} - {self.name}"


class Student(models.Model):
    full_name = models.CharField(max_length=160)
    photo = models.ImageField(upload_to="students/", blank=True)
    admission_number = models.CharField(max_length=40, unique=True)
    roll_number = models.PositiveSmallIntegerField()
    father_name = models.CharField(max_length=160)
    mother_name = models.CharField(max_length=160, blank=True)
    date_of_birth = models.DateField()
    school_section = models.ForeignKey(Section, on_delete=models.PROTECT, related_name="students")
    academic_session = models.ForeignKey(AcademicSession, on_delete=models.PROTECT, related_name="students")
    verification_token = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["school_section__school_class__sort_order", "school_section__name", "roll_number", "full_name"]
        constraints = [
            models.UniqueConstraint(
                fields=["academic_session", "school_section", "roll_number"],
                name="unique_roll_per_section_session",
            ),
        ]
        indexes = [
            models.Index(fields=["academic_session", "school_section", "is_active"]),
            models.Index(fields=["full_name"]),
        ]

    def clean(self):
        if self.date_of_birth and self.date_of_birth > timezone.localdate():
            raise ValidationError({"date_of_birth": "Date of birth cannot be in the future."})

    def __str__(self):
        return f"{self.full_name} ({self.admission_number})"


class SubjectCategory(models.TextChoices):
    SCHOLASTIC = "scholastic", "Scholastic"
    CO_SCHOLASTIC = "co_scholastic", "Co-scholastic"


class Subject(models.Model):
    name = models.CharField(max_length=120)
    code = models.CharField(max_length=24, unique=True)
    category = models.CharField(max_length=20, choices=SubjectCategory.choices, default=SubjectCategory.SCHOLASTIC)
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "name"]

    def __str__(self):
        return f"{self.name} ({self.code})"


class Examination(models.Model):
    name = models.CharField(max_length=120)
    school_class = models.ForeignKey(SchoolClass, on_delete=models.PROTECT, related_name="examinations")
    academic_session = models.ForeignKey(AcademicSession, on_delete=models.PROTECT, related_name="examinations")
    examination_date = models.DateField(null=True, blank=True)
    results_published = models.BooleanField(default=False)

    class Meta:
        ordering = ["-academic_session__name", "-examination_date", "name"]
        constraints = [
            models.UniqueConstraint(
                fields=["name", "school_class", "academic_session"],
                name="unique_exam_per_class_session",
            ),
        ]

    def __str__(self):
        return f"{self.name} - {self.school_class} ({self.academic_session})"


class ExaminationSubject(models.Model):
    examination = models.ForeignKey(Examination, on_delete=models.CASCADE, related_name="subjects")
    subject = models.ForeignKey(Subject, on_delete=models.PROTECT, related_name="examination_entries")
    maximum_marks = models.DecimalField(
        max_digits=7,
        decimal_places=2,
        default=100,
        validators=[MinValueValidator(1)],
    )
    passing_marks = models.DecimalField(
        max_digits=7,
        decimal_places=2,
        default=33,
        validators=[MinValueValidator(0)],
    )
    sort_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "subject__name"]
        constraints = [
            models.UniqueConstraint(fields=["examination", "subject"], name="unique_subject_per_exam"),
            models.CheckConstraint(condition=Q(maximum_marks__gte=F("passing_marks")), name="exam_pass_below_max"),
        ]

    def clean(self):
        if self.maximum_marks is not None and self.passing_marks is not None:
            if self.passing_marks > self.maximum_marks:
                raise ValidationError({"passing_marks": "Passing marks cannot exceed maximum marks."})

    @property
    def category(self):
        return self.subject.category

    def __str__(self):
        return f"{self.subject.name} - {self.examination}"


class StudentMark(models.Model):
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="marks")
    examination_subject = models.ForeignKey(
        ExaminationSubject,
        on_delete=models.CASCADE,
        related_name="student_marks",
    )
    marks_obtained = models.DecimalField(max_digits=7, decimal_places=2, default=0)
    is_absent = models.BooleanField(default=False)
    remarks = models.CharField(max_length=160, blank=True)

    class Meta:
        ordering = ["examination_subject__sort_order", "student__roll_number"]
        constraints = [
            models.UniqueConstraint(
                fields=["student", "examination_subject"],
                name="unique_student_mark_per_subject",
            ),
            models.CheckConstraint(condition=Q(marks_obtained__gte=0), name="student_marks_nonnegative"),
        ]

    def clean(self):
        if self.examination_subject_id and self.marks_obtained is not None:
            if self.marks_obtained > self.examination_subject.maximum_marks:
                raise ValidationError({"marks_obtained": "Marks cannot exceed the subject maximum."})
            if self.is_absent and self.marks_obtained != 0:
                raise ValidationError({"marks_obtained": "Absent students must have zero marks."})
        if self.student_id and self.examination_subject_id:
            exam = self.examination_subject.examination
            if self.student.academic_session_id != exam.academic_session_id:
                raise ValidationError("The student and examination must use the same academic session.")
            if self.student.school_section.school_class_id != exam.school_class_id:
                raise ValidationError("The student must belong to the examination class.")

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.student} - {self.examination_subject.subject}: {self.marks_obtained}"


class AttendanceRecord(models.Model):
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="attendance_records")
    academic_session = models.ForeignKey(AcademicSession, on_delete=models.CASCADE, related_name="attendance_records")
    days_present = models.PositiveSmallIntegerField(default=0)
    total_days = models.PositiveSmallIntegerField(default=0)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["student", "academic_session"],
                name="unique_student_attendance_per_session",
            ),
            models.CheckConstraint(condition=Q(days_present__lte=F("total_days")), name="attendance_not_over_total"),
        ]

    def clean(self):
        if self.student_id and self.academic_session_id:
            if self.student.academic_session_id != self.academic_session_id:
                raise ValidationError("Attendance session must match the student's academic session.")

    @property
    def percentage(self):
        if not self.total_days:
            return None
        return (
            Decimal(self.days_present * 100) / Decimal(self.total_days)
        ).quantize(Decimal("0.01"))

    def __str__(self):
        return f"{self.student} - {self.academic_session} attendance"


class GradeRule(models.Model):
    minimum_percentage = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
    )
    grade = models.CharField(max_length=8, unique=True)
    remark = models.CharField(max_length=120)

    class Meta:
        ordering = ["-minimum_percentage"]
        constraints = [
            models.UniqueConstraint(fields=["minimum_percentage"], name="unique_grade_percentage_threshold"),
        ]

    def __str__(self):
        return f"{self.grade} (from {self.minimum_percentage}%)"


class DivisionRule(models.Model):
    minimum_percentage = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
    )
    name = models.CharField(max_length=40, unique=True)

    class Meta:
        ordering = ["-minimum_percentage"]
        constraints = [
            models.UniqueConstraint(fields=["minimum_percentage"], name="unique_division_percentage_threshold"),
        ]

    def __str__(self):
        return f"{self.name} (from {self.minimum_percentage}%)"


class SchoolProfile(models.Model):
    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    name = models.CharField(max_length=180, default="Jamiatul-Banat Noorul Islam")
    urdu_name = models.CharField(max_length=180, blank=True, default="جامعۃ البنات نور الاسلام")
    logo = models.ImageField(upload_to="school/", blank=True)
    address = models.CharField(max_length=240, default="At Madarsa Road, Islamia Mohalla, Badi Bazar, Islam Manjhil, Gopalganj, Bihar")
    phone = models.CharField(max_length=30, default="7079971585")
    email = models.EmailField(blank=True)
    registration_number = models.CharField(max_length=80, blank=True)
    udise_code = models.CharField(max_length=30, blank=True)
    marksheet_accent = models.CharField(
        max_length=7,
        default="#245c48",
        validators=[RegexValidator(r"^#[0-9A-Fa-f]{6}$", "Enter a six-digit hex color, e.g. #245c48.")],
    )

    class Meta:
        verbose_name = "school settings"
        verbose_name_plural = "school settings"

    def __str__(self):
        return self.name
