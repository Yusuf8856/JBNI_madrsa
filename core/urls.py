from django.urls import path

from . import results_views, views

urlpatterns = [
    path("", views.home, name="home"),
    path("about/", views.about, name="about"),
    path("programs/", views.programs, name="programs"),
    path("admissions/", views.admissions, name="admissions"),
    path("contact/", views.contact, name="contact"),
    path("staff/login/", results_views.staff_login, name="staff_login"),
    path("staff/logout/", results_views.staff_logout, name="staff_logout"),
    path("staff/dashboard/", results_views.results_dashboard, name="results_dashboard"),
    path("staff/management/", results_views.staff_management_home, name="staff_management_home"),
    path("staff/management/<slug:section>/", results_views.staff_manage, name="staff_manage"),
    path(
        "staff/management/<slug:section>/<int:record_id>/",
        results_views.staff_manage,
        name="staff_manage_edit",
    ),
    path("staff/marks/", results_views.class_marks_entry, name="class_marks_entry"),
    path("staff/marks/student/<int:student_id>/", results_views.student_marks_entry, name="student_marks_entry"),
    path("staff/students/data/", results_views.student_data_tools, name="student_data_tools"),
    path("staff/students/export/", results_views.student_export, name="student_export"),
    path("staff/database/", results_views.database_backup_restore, name="database_backup_restore"),
    path("staff/database/backup/", results_views.database_backup_download, name="database_backup_download"),
    path("staff/exams/<int:examination_id>/marksheets/", results_views.class_marksheets_preview, name="class_marksheets_preview"),
    path("staff/exams/<int:examination_id>/marksheets.pdf", results_views.class_marksheets_pdf, name="class_marksheets_pdf"),
    path(
        "staff/exams/<int:examination_id>/students/<int:student_id>/marksheet/",
        results_views.marksheet_preview,
        name="marksheet_preview",
    ),
    path(
        "staff/exams/<int:examination_id>/students/<int:student_id>/marksheet.pdf",
        results_views.marksheet_pdf,
        name="marksheet_pdf",
    ),
    path("results/", results_views.result_search, name="result_search"),
    path("results/verify/<uuid:token>/<int:examination_id>/", results_views.result_verify, name="result_verify"),
]
