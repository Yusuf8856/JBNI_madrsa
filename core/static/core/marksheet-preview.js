(() => {
    const marks = Array.from(document.querySelectorAll("[data-preview-mark]"));
    if (!marks.length) return;

    const gradeRules = Array.from(document.querySelectorAll("[data-grade-minimum]"));
    const divisionRules = Array.from(document.querySelectorAll("[data-division-minimum]"));
    const round2 = value => Math.round((value + Number.EPSILON) * 100) / 100;
    const format = value => value.toFixed(2);
    const gradeFor = (rules, percentage) => {
        const match = rules.find(rule => percentage >= Number(rule.dataset.gradeMinimum || rule.dataset.divisionMinimum));
        return match ? match.dataset.gradeValue || match.dataset.divisionValue : "—";
    };

    function updatePreview() {
        let total = 0;
        let maximum = 0;
        let complete = true;
        let passed = true;
        let scholasticCount = 0;

        marks.forEach(previewMark => {
            const key = previewMark.dataset.previewMark;
            const input = document.querySelector(`[name="mark_${key}"]`);
            const absent = document.querySelector(`[name="absent_${key}"]`);
            if (!input || !absent) return;

            const hasScore = input.value.trim() !== "";
            const entered = hasScore || absent.checked;
            const score = round2(absent.checked ? 0 : (hasScore ? Number(input.value) : 0));
            const category = previewMark.dataset.previewCategory;
            previewMark.textContent = absent.checked ? "Absent" : (hasScore ? format(score) : "—");
            if (!entered) complete = false;
            const markPercentage = Number(previewMark.dataset.previewMaximum) ?
                round2(score * 100 / Number(previewMark.dataset.previewMaximum)) : 0;
            const subjectGrade = document.querySelector(`[data-preview-subject-grade="${key}"]`);
            if (subjectGrade) subjectGrade.textContent = entered ? gradeFor(gradeRules, markPercentage) : "Pending";
            const subjectStatus = document.querySelector(`[data-preview-subject-status="${key}"]`);
            if (subjectStatus) {
                subjectStatus.textContent = !entered ? "Pending" :
                    (score >= Number(previewMark.dataset.previewPassing) ? "Pass" : "Fail");
            }
            if (category !== "scholastic") return;

            scholasticCount += 1;
            maximum += Number(previewMark.dataset.previewMaximum);
            total += score;
            if ((hasScore || absent.checked) && score < Number(previewMark.dataset.previewPassing)) passed = false;
        });

        const percentage = maximum ? round2(total * 100 / maximum) : 0;
        const status = scholasticCount && complete ? (passed ? "Pass" : "Fail") : "Incomplete";
        const totalField = document.querySelector("[data-preview-total]");
        const percentageField = document.querySelector("[data-preview-percentage]");
        const gradeField = document.querySelector("[data-preview-grade]");
        const statusField = document.querySelector("[data-preview-status]");
        const divisionField = document.querySelector("[data-preview-division]");

        if (totalField) totalField.textContent = `${format(total)} / ${format(maximum)}`;
        if (percentageField) percentageField.textContent = `${format(percentage)}%`;
        if (gradeField) gradeField.textContent = complete && scholasticCount ? gradeFor(gradeRules, percentage) : "—";
        if (statusField) statusField.textContent = status;
        if (divisionField) divisionField.textContent = status === "Pass" ? gradeFor(divisionRules, percentage) : "—";
    }

    document.querySelectorAll('.student-marks-form input[name^="mark_"], .student-marks-form input[name^="absent_"]').forEach(input => {
        input.addEventListener("input", updatePreview);
        input.addEventListener("change", updatePreview);
    });
    updatePreview();
})();
