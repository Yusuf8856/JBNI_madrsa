from django.db import migrations


SUGGESTED_PROGRAMS = (
    (
        "Qur'an Memorization (Hifz)",
        "A structured path in Qur'an reading, recitation, and memorization, with learning paced for each level.",
    ),
    (
        "Dars-e-Nizami",
        "Classical Islamic studies, including Arabic language, jurisprudence, belief, Hadith, and Tafsir.",
    ),
    (
        "Tajweed and Qira'at",
        "Guided learning in Qur'anic pronunciation, Tajweed rules, and recitation.",
    ),
    (
        "Advanced Qira'at",
        "Advanced study and practice of Qur'anic recitation traditions for eligible learners.",
    ),
    (
        "Fiqh and Ifta",
        "Further study of Islamic jurisprudence and related principles for advanced learners.",
    ),
    (
        "Modern Studies",
        "Foundational academic subjects taught alongside religious learning.",
    ),
    (
        "Computer Studies",
        "Computer basics and practical digital skills.",
    ),
    (
        "Calligraphy Arts",
        "An introduction to Arabic and Urdu calligraphy.",
    ),
)


def create_suggested_programs(apps, schema_editor):
    Program = apps.get_model("core", "Program")
    for sort_order, (name, description) in enumerate(SUGGESTED_PROGRAMS, start=1):
        if not Program.objects.filter(name=name).exists():
            Program.objects.create(
                name=name,
                description=description,
                sort_order=sort_order,
                is_active=True,
            )


class Migration(migrations.Migration):
    dependencies = [("core", "0004_divisionrule_unique_division_percentage_threshold_and_more")]

    operations = [
        migrations.RunPython(create_suggested_programs, migrations.RunPython.noop),
    ]
