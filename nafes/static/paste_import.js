const rawText = document.getElementById("pasteInput");
const parseBtn = document.getElementById("parseBtn");
const clearBtn = document.getElementById("clearBtn");
const stats = document.getElementById("textCounter");
const errorBox = document.getElementById("errorBox");
const resultBox = document.getElementById("resultBox");

function updateStats() {
  const text = rawText.value.trim();
  const lines = text ? text.split(/\r?\n/).filter((l) => l.trim()).length : 0;
  const words = text ? text.split(/\s+/).length : 0;
  stats.textContent = "الأسطر: " + lines + " | الكلمات: " + words;
}

rawText.addEventListener("input", updateStats);

clearBtn.addEventListener("click", () => {
  rawText.value = "";
  errorBox.textContent = "";
  resultBox.innerHTML = "";
  updateStats();
});

function isQuestionLine(line) {
  return /^[\d٠-٩]+\s*[\)\.\-\/]/.test(line.trim()) || /^س[\d٠-٩]/.test(line.trim());
}

function isOptionLine(line) {
  return /^[أإآابجدهـA-Da-d]\s*[\)\.\-\/]/.test(line.trim());
}

function cleanOptionText(line) {
  return line.trim().replace(/^[أإآابجدهـA-Da-d]\s*[\)\.\-\/]\s*/, "");
}

function isOutcomeLine(line) {
  return /(ناتج\s*التعلم|الناتج\s*التعليمي)/.test(line);
}

function isIndicatorLine(line) {
  return /^المؤشر/.test(line.trim());
}

parseBtn.addEventListener("click", () => {
  errorBox.textContent = "";
  resultBox.innerHTML = "";

  const text = rawText.value.trim();
  if (!text) {
    errorBox.textContent = "الرجاء لصق النص أولاً.";
    return;
  }

  const lines = text.split(/\r?\n/).map((l) => l.trim()).filter(Boolean);

  let outcomeTitle = "";
  const indicators = [];
  let currentIndicator = null;
  let currentQuestion = null;

  lines.forEach((line) => {
    if (isOutcomeLine(line)) {
      outcomeTitle = line;
    } else if (isIndicatorLine(line)) {
      currentIndicator = { title: line, questions: [] };
      indicators.push(currentIndicator);
      currentQuestion = null;
    } else if (isQuestionLine(line)) {
      if (!currentIndicator) {
        currentIndicator = { title: "المؤشر 1", questions: [] };
        indicators.push(currentIndicator);
      }
      currentQuestion = { text: line, options: [] };
      currentIndicator.questions.push(currentQuestion);
    } else if (isOptionLine(line) && currentQuestion) {
      currentQuestion.options.push(cleanOptionText(line));
    } else {
      if (currentIndicator && currentIndicator.questions.length === 0) {
        currentIndicator.title += " " + line;
      } else {
        currentIndicator = { title: line, questions: [] };
        indicators.push(currentIndicator);
        currentQuestion = null;
      }
    }
  });

  // 1. بطاقة (فراغ) الناتج التعليمي
  const outcomeBox = document.createElement("div");
  outcomeBox.style.cssText = "border: 2px solid #0f766e; border-radius: 10px; padding: 14px; background: #f0fdfa; margin-bottom: 16px;";

  const outcomeLabel = document.createElement("div");
  outcomeLabel.textContent = "الناتج التعليمي (رقم وعنوان الناتج):";
  outcomeLabel.style.cssText = "font-weight: bold; color: #0f766e; margin-bottom: 6px; font-size: 15px;";
  outcomeBox.appendChild(outcomeLabel);

  const outcomeInput = document.createElement("input");
  outcomeInput.type = "text";
  outcomeInput.value = outcomeTitle;
  outcomeInput.placeholder = "مثال: ناتج التعلم (١١) تمييز فئات النقود واستخدامها...";
  outcomeInput.style.cssText = "width: 100%; padding: 8px 10px; border: 1px solid #5eead4; border-radius: 6px; font-size: 15px; font-weight: bold; box-sizing: border-box; direction: rtl; background: #ffffff;";
  outcomeBox.appendChild(outcomeInput);

  resultBox.appendChild(outcomeBox);

  // 2. بطاقات المؤشرات والأمثلة (الأسئلة) التابعة لكل مؤشر
  const letters = ["أ", "ب", "ج", "د"];

  indicators.forEach((ind, iIdx) => {
    const indBox = document.createElement("div");
    indBox.style.cssText = "border: 1px solid #cbd5e1; border-radius: 10px; padding: 14px; background: #f8fafc; margin-bottom: 16px;";

    const indLabel = document.createElement("div");
    indLabel.textContent = "المؤشر " + (iIdx + 1) + ":";
    indLabel.style.cssText = "font-weight: bold; color: #1d4ed8; margin-bottom: 6px; font-size: 15px;";
    indBox.appendChild(indLabel);

    const indInput = document.createElement("input");
    indInput.type = "text";
    indInput.value = ind.title;
    indInput.placeholder = "اكتب نص المؤشر هنا...";
    indInput.style.cssText = "width: 100%; padding: 8px 10px; border: 1px solid #93c5fd; border-radius: 6px; font-size: 14px; font-weight: bold; margin-bottom: 12px; box-sizing: border-box; direction: rtl; background: #eff6ff;";
    indBox.appendChild(indInput);

    if (ind.questions.length > 0) {
      ind.questions.forEach((q, qIdx) => {
        const qCard = document.createElement("div");
        qCard.style.cssText = "background: #ffffff; border: 1px solid #e2e8f0; border-radius: 8px; padding: 12px; margin-bottom: 10px;";

        const qRow = document.createElement("div");
        qRow.style.cssText = "display: flex; align-items: center; gap: 8px; margin-bottom: 10px;";

        const num = document.createElement("span");
        num.textContent = (qIdx + 1) + ".";
        num.style.cssText = "font-weight: bold; color: #2563eb; min-width: 22px;";

        const qInput = document.createElement("input");
        qInput.type = "text";
        qInput.value = q.text;
        qInput.style.cssText = "flex: 1; padding: 8px 10px; border: 1px solid #cbd5e1; border-radius: 6px; font-size: 14px; font-weight: bold; direction: rtl;";

        qRow.appendChild(num);
        qRow.appendChild(qInput);
        qCard.appendChild(qRow);

        const optGrid = document.createElement("div");
        optGrid.style.cssText = "display: grid; grid-template-columns: 1fr 1fr; gap: 8px; padding-right: 30px;";
        const radioName = "correct_" + iIdx + "_" + qIdx;

        for (let i = 0; i < 4; i++) {
          const optRow = document.createElement("div");
          optRow.style.cssText = "display: flex; align-items: center; gap: 6px;";

          const radio = document.createElement("input");
          radio.type = "radio";
          radio.name = radioName;
          radio.title = "تحديد كإجابة صحيحة";

          const optLabel = document.createElement("span");
          optLabel.textContent = letters[i] + ")";
          optLabel.style.cssText = "font-size: 13px; font-weight: bold; color: #475569; min-width: 18px;";

          const optInput = document.createElement("input");
          optInput.type = "text";
          optInput.value = q.options[i] || "";
          optInput.placeholder = "الخيار " + letters[i];
          optInput.style.cssText = "flex: 1; padding: 6px 8px; border: 1px solid #d1d5db; border-radius: 6px; font-size: 13px; direction: rtl;";

          optRow.appendChild(radio);
          optRow.appendChild(optLabel);
          optRow.appendChild(optInput);
          optGrid.appendChild(optRow);
        }

        qCard.appendChild(optGrid);
        indBox.appendChild(qCard);
      });
    } else {
      const emptyNote = document.createElement("div");
      emptyNote.textContent = "لا توجد أسئلة/أمثلة مرقّمة تحت هذا المؤشر.";
      emptyNote.style.cssText = "font-size: 13px; color: #64748b;";
      indBox.appendChild(emptyNote);
    }

    resultBox.appendChild(indBox);
  });
});

// --- عرض صور صفحات PDF تلقائياً ---
(function () {
  const pdfFileInput = document.getElementById("pdfFileInput");
  const fromPageInput = document.getElementById("fromPage");
  const toPageInput = document.getElementById("toPage");
  const extractPdfBtn = document.getElementById("extractPdfBtn");
  const pdfStatus = document.getElementById("pdfStatus");
  const pdfError = document.getElementById("pdfError");
  const pdfPages = document.getElementById("pdfPages");

  if (!extractPdfBtn) return;

  extractPdfBtn.addEventListener("click", async () => {
    pdfError.textContent = "";
    pdfStatus.textContent = "";
    pdfPages.innerHTML = "";

    const file = pdfFileInput.files[0];
    if (!file) {
      pdfError.textContent = "يرجى اختيار ملف PDF أولاً.";
      return;
    }

    const fromPage = parseInt(fromPageInput.value, 10) || 1;
    const toPage = parseInt(toPageInput.value, 10) || fromPage;

    const formData = new FormData();
    formData.append("file", file);
    formData.append("from_page", fromPage);
    formData.append("to_page", toPage);

    pdfStatus.textContent = "جاري استخراج وعرض الصفحات...";
    extractPdfBtn.disabled = true;

    try {
      const response = await fetch("/api/paste-import/render-pdf", {
        method: "POST",
        body: formData,
      });

      const data = await response.json();

      if (!response.ok || data.error) {
        pdfStatus.textContent = "";
        pdfError.textContent = data.error || "تعذر عرض الصفحات من الملف.";
        return;
      }

      const pages = data.pages || [];
      if (pages.length === 0) {
        pdfStatus.textContent = "";
        pdfError.textContent = "لم يتم العثور على صور في النطاق المحدد.";
        return;
      }

     pdfStatus.textContent = "تم عرض " + pages.length + " صفحة بنجاح.";
      pages.forEach((p) => {
        const wrapper = document.createElement("div");
        wrapper.style.marginTop = "14px";

        const title = document.createElement("div");
     title.textContent = "صفحة " + (p.page_number || p.page || "");
        title.style.fontWeight = "bold";
        title.style.marginBottom = "6px";

        const img = document.createElement("img");
     img.src = p.image || ("data:image/png;base64," + (p.image_base64 || p.data));
        img.alt = title.textContent;
        img.style.maxWidth = "100%";
        img.style.border = "1px solid #e5e7eb";
        img.style.borderRadius = "8px";

        wrapper.appendChild(title);
        wrapper.appendChild(img);
        pdfPages.appendChild(wrapper);
      });
    } catch (err) {
      pdfStatus.textContent = "";
      pdfError.textContent = "حدث خطأ أثناء الاتصال بالسيرفر.";
    } finally {
      extractPdfBtn.disabled = false;
    }
  });
})();
