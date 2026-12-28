from decimal import Decimal, ROUND_HALF_UP

from django.db.models import Prefetch

from .models import (
    AttendanceRecord,
    DivisionRule,
    GradeRule,
    Student,
    StudentMark,
    SubjectCategory,
)

TWO_PLACES = Decimal("0.01")


def _percentage(obtained, maximum):
    if not maximum:
        return Decimal("0.00")
    return (obtained * Decimal("100") / maximum).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def _matching_rule(rules, percentage):
    return next((rule for rule in rules if percentage >= rule.minimum_percentage), None)


def calculate_exam_results(examination):
    subjects = list(examination.subjects.select_related("subject"))
    grade_rules = list(GradeRule.objects.all())
    division_rules = list(DivisionRule.objects.all())
    marks_query = StudentMark.objects.filter(
        examination_subject__examination=examination,
    ).select_related("examination_subject", "examination_subject__subject")
    students = list(
        Student.objects.filter(
            academic_session=examination.academic_session,
            school_section__school_class=examination.school_class,
            is_active=True,
        )
        .select_related("school_section", "academic_session")
        .prefetch_related(
            Prefetch("marks", queryset=marks_query, to_attr="examination_marks"),
            Prefetch(
                "attendance_records",
                queryset=AttendanceRecord.objects.filter(
                    academic_session=examination.academic_session,
                ),
                to_attr="session_attendance",
            ),
        )
    )

    results = []
    for student in students:
        marks_by_subject = {mark.examination_subject_id: mark for mark in student.examination_marks}
        rows = []
        for exam_subject in subjects:
            mark = marks_by_subject.get(exam_subject.pk)
            obtained = mark.marks_obtained if mark else None
            percentage = _percentage(obtained, exam_subject.maximum_marks) if obtained is not None else None
            grade_rule = _matching_rule(grade_rules, percentage) if percentage is not None else None
            rows.append(
                {
                    "examination_subject": exam_subject,
                    "mark": mark,
                    "obtained": obtained,
                    "percentage": percentage,
                    "grade": grade_rule.grade if grade_rule else ("Pending" if mark is None else "—"),
                    "passed": (
                        obtained is not None
                        and (exam_subject.category != SubjectCategory.SCHOLASTIC or obtained >= exam_subject.passing_marks)
                    ),
                }
            )

        scholastic_rows = [
            row for row in rows if row["examination_subject"].category == SubjectCategory.SCHOLASTIC
        ]
        complete = bool(rows) and all(row["mark"] is not None for row in rows)
        total_obtained = sum(
            (row["obtained"] or Decimal("0.00") for row in scholastic_rows),
            Decimal("0.00"),
        )
        total_maximum = sum(
            (row["examination_subject"].maximum_marks for row in scholastic_rows),
            Decimal("0.00"),
        )
        percentage = _percentage(total_obtained, total_maximum)
        grade_rule = _matching_rule(grade_rules, percentage) if complete and scholastic_rows else None
        passed = complete and bool(scholastic_rows) and all(row["passed"] for row in scholastic_rows)
        status = "Incomplete" if not complete or not scholastic_rows else ("Pass" if passed else "Fail")
        division_rule = _matching_rule(division_rules, percentage) if status == "Pass" else None
        attendance = student.session_attendance[0] if student.session_attendance else None

        if status == "Incomplete":
            remarks = "Marks entry is incomplete."
        elif not passed:
            failed_names = [
                row["examination_subject"].subject.name
                for row in scholastic_rows
                if not row["passed"]
            ]
            remarks = "Below passing marks in: " + ", ".join(failed_names)
        else:
            remarks = grade_rule.remark if grade_rule else "Successfully completed the examination."

        results.append(
            {
                "student": student,
                "rows": rows,
                "scholastic_rows": [row for row in rows if row["examination_subject"].category == SubjectCategory.SCHOLASTIC],
                "co_scholastic_rows": [row for row in rows if row["examination_subject"].category == SubjectCategory.CO_SCHOLASTIC],
                "complete": complete,
                "total_obtained": total_obtained,
                "total_maximum": total_maximum,
                "percentage": percentage,
                "grade": grade_rule.grade if grade_rule else "—",
                "status": status,
                "division": division_rule.name if division_rule else "—",
                "attendance": attendance.percentage if attendance else None,
                "remarks": remarks,
                "class_rank": None,
            }
        )

    ranked_results = sorted(
        (result for result in results if result["complete"] and result["total_maximum"]),
        key=lambda result: (-result["total_obtained"], result["student"].roll_number),
    )
    previous_total = None
    current_rank = 0
    for position, result in enumerate(ranked_results, start=1):
        if result["total_obtained"] != previous_total:
            current_rank = position
            previous_total = result["total_obtained"]
        result["class_rank"] = current_rank

    return results
