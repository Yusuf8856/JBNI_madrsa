from django.contrib import admin
from .models import (
    AcademicSession,
    AttendanceRecord,
    DivisionRule,
    Examination,
    ExaminationSubject,
    GradeRule,
    Inquiry,
    Notice,
    Program,
    SchoolClass,
    SchoolProfile,
    Section,
    Student,
    StudentMark,
    Subject,
)
from .forms import StudentForm

admin.site.site_header = "Madarsa Result Management"
admin.site.site_title = "Madarsa administration"
admin.site.index_title = "Manage school and examination data"


@admin.register(Program)
class ProgramAdmin(admin.ModelAdmin):
    list_display = ("name", "duration", "is_active", "sort_order")
    list_filter = ("is_active",)
    search_fields = ("name", "description")
    ordering = ("sort_order", "name")


@admin.register(Notice)
class NoticeAdmin(admin.ModelAdmin):
    list_display = ("title", "published_at", "is_published")
    list_filter = ("is_published",)
    search_fields = ("title", "body")
    ordering = ("-published_at",)


@admin.register(Inquiry)
class InquiryAdmin(admin.ModelAdmin):
    list_display = ("name", "email", "phone", "created_at")
    search_fields = ("name", "email", "phone", "message")
    readonly_fields = ("created_at",)


@admin.register(AcademicSession)
class AcademicSessionAdmin(admin.ModelAdmin):
    list_display = ("name", "start_date", "end_date", "is_active")
    list_filter = ("is_active",)
    search_fields = ("name",)


@admin.register(SchoolClass)
class SchoolClassAdmin(admin.ModelAdmin):
    list_display = ("name", "sort_order")
    search_fields = ("name",)


@admin.register(Section)
class SectionAdmin(admin.ModelAdmin):
    list_display = ("name", "school_class")
    list_filter = ("school_class",)
    search_fields = ("name", "school_class__name")


@admin.register(Student)
class StudentAdmin(admin.ModelAdmin):
    form = StudentForm
    list_display = ("admission_number", "full_name", "roll_number", "school_section", "academic_session", "is_active")
    list_filter = ("academic_session", "school_section__school_class", "school_section", "is_active")
    search_fields = ("admission_number", "full_name", "father_name", "mother_name")
    list_select_related = ("academic_session", "school_section", "school_section__school_class")
    ordering = ("school_section__school_class__sort_order", "school_section__name", "roll_number")
    readonly_fields = ("verification_token", "created_at")


@admin.register(Subject)
class SubjectAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "category", "is_active", "sort_order")
    list_filter = ("category", "is_active")
    search_fields = ("name", "code")


class ExaminationSubjectInline(admin.TabularInline):
    model = ExaminationSubject
    extra = 1
    autocomplete_fields = ("subject",)
    fields = ("subject", "maximum_marks", "passing_marks", "sort_order")


@admin.register(Examination)
class ExaminationAdmin(admin.ModelAdmin):
    list_display = ("name", "school_class", "academic_session", "examination_date", "results_published")
    list_filter = ("academic_session", "school_class", "results_published")
    search_fields = ("name", "school_class__name", "academic_session__name")
    inlines = (ExaminationSubjectInline,)


@admin.register(ExaminationSubject)
class ExaminationSubjectAdmin(admin.ModelAdmin):
    list_display = ("examination", "subject", "maximum_marks", "passing_marks", "sort_order")
    list_filter = ("examination__academic_session", "examination__school_class", "subject__category")
    search_fields = ("examination__name", "subject__name", "subject__code")
    autocomplete_fields = ("examination", "subject")


@admin.register(StudentMark)
class StudentMarkAdmin(admin.ModelAdmin):
    list_display = ("student", "examination_subject", "marks_obtained", "is_absent")
    list_filter = ("examination_subject__examination", "is_absent")
    search_fields = ("student__admission_number", "student__full_name", "examination_subject__subject__name")
    autocomplete_fields = ("student", "examination_subject")
    list_select_related = ("student", "examination_subject", "examination_subject__subject")


@admin.register(AttendanceRecord)
class AttendanceRecordAdmin(admin.ModelAdmin):
    list_display = ("student", "academic_session", "days_present", "total_days")
    list_filter = ("academic_session",)
    search_fields = ("student__admission_number", "student__full_name")
    autocomplete_fields = ("student",)


@admin.register(GradeRule)
class GradeRuleAdmin(admin.ModelAdmin):
    list_display = ("minimum_percentage", "grade", "remark")
    ordering = ("-minimum_percentage",)


@admin.register(DivisionRule)
class DivisionRuleAdmin(admin.ModelAdmin):
    list_display = ("minimum_percentage", "name")
    ordering = ("-minimum_percentage",)


@admin.register(SchoolProfile)
class SchoolProfileAdmin(admin.ModelAdmin):
    fieldsets = (
        ("School identity", {"fields": ("name", "urdu_name", "logo", "address", "phone", "email")}),
        ("Registration", {"fields": ("registration_number", "udise_code")}),
        ("Marksheet appearance", {"fields": ("marksheet_accent",)}),
    )

    def has_add_permission(self, request):
        return not SchoolProfile.objects.exists() and super().has_add_permission(request)

    def has_delete_permission(self, request, obj=None):
        return False
