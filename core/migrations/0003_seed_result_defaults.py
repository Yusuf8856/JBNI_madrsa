from django.db import migrations


def create_defaults(apps, schema_editor):
    SchoolProfile = apps.get_model("core", "SchoolProfile")
    GradeRule = apps.get_model("core", "GradeRule")
    DivisionRule = apps.get_model("core", "DivisionRule")

    SchoolProfile.objects.get_or_create(
        pk=1,
        defaults={
            "name": "Jamiatul-Banat Noorul Islam",
            "urdu_name": "جامعۃ البنات نور الاسلام",
            "address": "At Madarsa Road, Islamia Mohalla, Badi Bazar, Islam Manjhil, Gopalganj, Bihar",
            "phone": "7079971585",
            "marksheet_accent": "#245c48",
        },
    )
    for minimum, grade, remark in (
        ("90.00", "A+", "Outstanding performance."),
        ("80.00", "A", "Excellent performance."),
        ("70.00", "B+", "Very good performance."),
        ("60.00", "B", "Good performance."),
        ("50.00", "C", "Satisfactory performance."),
        ("33.00", "D", "Keep working hard."),
        ("0.00", "F", "Needs additional support."),
    ):
        GradeRule.objects.get_or_create(
            grade=grade,
            defaults={"minimum_percentage": minimum, "remark": remark},
        )
    for minimum, name in (
        ("60.00", "First Division"),
        ("45.00", "Second Division"),
        ("33.00", "Third Division"),
    ):
        DivisionRule.objects.get_or_create(
            name=name,
            defaults={"minimum_percentage": minimum},
        )


class Migration(migrations.Migration):
    dependencies = [("core", "0002_academicsession_divisionrule_graderule_schoolclass_and_more")]

    operations = [migrations.RunPython(create_defaults, migrations.RunPython.noop)]
