(() => {
    const UrduNastaliqLetterMap = {
        a: "ا", b: "ب", c: "ک", d: "د", e: "ے", f: "ف", g: "گ", h: "ہ",
        i: "ی", j: "ج", k: "ک", l: "ل", m: "م", n: "ن", o: "و", p: "پ",
        q: "ق", r: "ر", s: "س", t: "ت", u: "و", v: "و", w: "و", x: "کس",
        y: "ی", z: "ز"
    };
    const UrduDigraphs = {
        tion: "شن", sh: "ش", ch: "چ", kh: "خ", gh: "غ", ph: "ف",
        th: "تھ", dh: "دھ", zh: "ژ", ee: "ی", oo: "و", aa: "ا",
        ai: "ے", ay: "ے", ei: "ے", ie: "ی", ow: "او", ou: "اؤ"
    };
    const UrduWordTranslations = {
        absent: "غیر حاضر", about: "تعارف", academic: "تعلیمی",
        activity: "سرگرمی", admission: "داخلہ", assessment: "امتحان",
        attendance: "حاضری", back: "واپس", class: "جماعت",
        co: "غیر", computer: "کمپیوٹر", create: "بنائیں",
        date: "تاریخ", division: "ڈویژن", download: "ڈاؤن لوڈ",
        english: "انگریزی", examination: "امتحان", failed: "ناکام",
        father: "والد", general: "عمومی", grade: "درجہ",
        history: "تاریخ", islamic: "اسلامی", marks: "نمبر",
        mathematics: "ریاضی", maximum: "زیادہ سے زیادہ",
        mother: "والدہ", name: "نام", overall: "مجموعی",
        passing: "کامیابی کے", percentage: "فیصد", preview: "پیش نظارہ",
        print: "پرنٹ", quran: "قرآن", records: "ریکارڈ",
        religious: "دینی", report: "رپورٹ", result: "نتیجہ",
        roll: "رول نمبر", scholastic: "نصابی", school: "اسکول",
        science: "سائنس", score: "حاصل کردہ نمبر", search: "تلاش",
        section: "سیکشن", select: "منتخب کریں", session: "تعلیمی سال",
        social: "سماجی", studies: "مطالعہ", student: "طالب علم",
        subject: "مضمون", settings: "ترتیبات", save: "محفوظ کریں",
        passed: "کامیاب", pending: "زیر التوا", verified: "تصدیق شدہ"
    };
    const UrduCommonNameSpellings = {
        ali: "علی", amina: "امینہ", hafsa: "حفصہ", islam: "اسلام",
        khan: "خان", noor: "نور", rahim: "رحیم", salma: "سلمہ",
        sana: "ثنا", yusuf: "یوسف"
    };
    const UrduPhraseTranslations = {
        "academic session": "تعلیمی سال",
        "co-scholastic marks": "غیر نصابی نمبر",
        "create marksheet": "مارک شیٹ بنائیں",
        "date of birth": "تاریخ پیدائش",
        "english language": "انگریزی زبان",
        "enrollment no.": "داخلہ نمبر",
        "enrollment number": "داخلہ نمبر",
        "father's name": "والد کا نام",
        "marks obtained": "حاصل کردہ نمبر",
        "mother's name": "والدہ کا نام",
        "overall grade": "مجموعی درجہ",
        "result dashboard": "نتائج کا ڈیش بورڈ",
        "search result": "نتیجہ تلاش کریں",
        "scholastic marks": "نصابی نمبر",
        "student details": "طالب علم کی تفصیلات",
        "student name": "طالب علم کا نام"
    };
    const UrduDigraphList = Object.keys(UrduDigraphs).sort((left, right) => right.length - left.length);

    function transliterateWord(word) {
        const lower = word.toLowerCase();
        if (UrduWordTranslations[lower]) return UrduWordTranslations[lower];
        if (UrduCommonNameSpellings[lower]) return UrduCommonNameSpellings[lower];

        let output = "";
        for (let index = 0; index < lower.length;) {
            const digraph = UrduDigraphList.find(candidate => lower.startsWith(candidate, index));
            if (digraph) {
                output += UrduDigraphs[digraph];
                index += digraph.length;
            } else {
                output += UrduNastaliqLetterMap[lower[index]] || lower[index];
                index += 1;
            }
        }
        return output;
    }

    function transliterate(value) {
        const phrase = UrduPhraseTranslations[value.trim().toLowerCase()];
        if (phrase) return phrase;
        return value.replace(/[A-Za-z]+/g, transliterateWord);
    }

    function shouldSkip(element) {
        return !element ||
            ["SCRIPT", "STYLE", "NOSCRIPT", "TEXTAREA", "OPTION"].includes(element.tagName) ||
            element.classList.contains("bilingual-urdu") ||
            element.closest(".marksheet-school-name h1") ||
            element.hidden;
    }

    const textNodes = [];
    document.querySelectorAll(".marksheet-page").forEach(marksheet => {
        const walker = document.createTreeWalker(marksheet, NodeFilter.SHOW_TEXT);
        while (walker.nextNode()) {
            if (walker.currentNode.nodeValue.trim() && /[A-Za-z]/.test(walker.currentNode.nodeValue)) {
                textNodes.push(walker.currentNode);
            }
        }
    });

    textNodes.forEach(textNode => {
        const parent = textNode.parentElement;
        const translation = transliterate(textNode.nodeValue);
        if (shouldSkip(parent) || !translation.trim() || translation === textNode.nodeValue) return;
        let ancestor = parent;
        while (ancestor && ancestor !== document.body) {
            if (shouldSkip(ancestor)) return;
            ancestor = ancestor.parentElement;
        }

        const pair = document.createElement("span");
        pair.className = "bilingual-pair";
        pair.dir = "rtl";

        const urdu = document.createElement("span");
        urdu.className = "bilingual-urdu";
        urdu.lang = "ur";
        urdu.dir = "rtl";
        urdu.textContent = translation;

        const english = document.createElement("span");
        english.className = "bilingual-english";
        english.lang = "en";
        english.dir = "ltr";
        english.textContent = textNode.nodeValue;

        const parentNode = textNode.parentNode;
        parentNode.insertBefore(pair, textNode);
        pair.appendChild(urdu);
        pair.appendChild(english);
        parentNode.removeChild(textNode);
    });

    document.querySelectorAll(".marksheet-page select option").forEach(option => {
        if (option.dataset.urduBilingual || !/[A-Za-z]/.test(option.textContent)) return;
        const english = option.textContent;
        const urdu = transliterate(english);
        if (urdu === english) return;
        option.textContent = `${urdu} · ${english}`;
        option.dataset.urduBilingual = "true";
    });
})();
