document.addEventListener("DOMContentLoaded", () => {
  const pdfFileInput = document.getElementById("pdfFileInput");
  const fromPageInput = document.getElementById("fromPage");
  const toPageInput = document.getElementById("toPage");
  const extractPdfBtn = document.getElementById("extractPdfBtn");
  const extractQuestionsBtn = document.getElementById("extractQuestionsBtn");
  const pdfStatus = document.getElementById("pdfStatus");
  const pdfError = document.getElementById("pdfError");
  const pdfPages = document.getElementById("pdfPages");
  const questionsList = document.getElementById("questionsList");

  const pasteInput = document.getElementById("pasteInput");
  const textCounter = document.getElementById("textCounter");
  const parseBtn = document.getElementById("parseBtn");
  const clearBtn = document.getElementById("clearBtn");
  const resultBox = document.getElementById("resultBox");

  function setStatus(msg) {
    pdfStatus.textContent = msg || "";
  }

  function setError(msg) {
    pdfError.textContent = msg || "";
  }

  function buildFormData() {
    const file = pdfFileInput.files && pdfFileInput.files[0];
    if (!file) {
      setError("يرجى اختيار ملف PDF أولاً.");
      return null;
    }
    const fd = new FormData();
    fd.append("file", file);
    fd.append("from_page", fromPageInput.value || "1");
    fd.append("to_page", toPageInput.value || fromPageInput.value || "1");
    return fd;
  }

  // رسم أيقونات الإجابة حسب نوع السؤال
  function renderAnswerControls(container, item) {
    container.innerHTML = "";
    const type = item.question_type || "mcq";

    if (type === "mcq") {
      const label = document.createElement("span");
      label.textContent = "الإجابة الصحيحة:";
      label.style.fontSize = "13px";
      label.style.color = "#4b5563";
      container.appendChild(label);

      ["أ", "ب", "ج", "د"].forEach((letter) => {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "choice-btn" + (item.answer === letter ? " active" : "");
        btn.textContent = letter;
        btn.addEventListener("click", () => {
          item.answer = letter;
          renderAnswerControls(container, item);
        });
        container.appendChild(btn);
      });
    } else if (type === "tf") {
      const label = document.createElement("span");
      label.textContent = "الإجابة الصحيحة:";
      label.style.fontSize = "13px";
      label.style.color = "#4b5563";
      container.appendChild(label);

      [
        { key: "true", text: "✓ صح" },
        { key: "false", text: "✗ خطأ" },
      ].forEach((opt) => {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "tf-btn" + (item.answer === opt.key ? " active" : "");
        btn.textContent = opt.text;
        btn.addEventListener("click", () => {
          item.answer = opt.key;
          renderAnswerControls(container, item);
        });
        container.appendChild(btn);
      });
    } else if (type === "matching") {
      const wrap = document.createElement("div");
      wrap.className = "matching-box";
      const input = document.createElement("input");
      input.type = "text";
      input.placeholder = "مفتاح المزاوجة (مثال: 1-ب، 2-أ، 3-د، 4-ج)";
      input.value = item.answer || "";
      input.addEventListener("input", () => {
        item.answer = input.value;
      });
      wrap.appendChild(input);
      container.appendChild(wrap);
    } else if (type === "essay") {
      const wrap = document.createElement("div");
      wrap.className = "essay-box";
      const input = document.createElement("input");
      input.type = "text";
      input.placeholder = "الإجابة النموذجية المختصرة (للمعلم)";
      input.value = item.answer || "";
      input.addEventListener("input", () => {
        item.answer = input.value;
      });
      wrap.appendChild(input);
      container.appendChild(wrap);
    }
  }

  // زر فرز الأسئلة وقص الصور تلقائياً
  extractQuestionsBtn.addEventListener("click", async () => {
    setError("");
    setStatus("جاري فرز الصفحات وقص الأسئلة بدقة عالية...");
    questionsList.innerHTML = "";
    pdfPages.innerHTML = "";

    const fd = buildFormData();
    if (!fd) {
      setStatus("");
      return;
    }

    extractQuestionsBtn.disabled = true;
    try {
      const resp = await fetch("/api/paste-import/extract-questions", {
        method: "POST",
        body: fd,
      });
      const data = await resp.json();
      if (!resp.ok || !data.ok) {
        setStatus("");
        setError(data.error || "تعذر فرز الأسئلة.");
        return;
      }

      setStatus(`تم فرز وقص ${data.count} سؤال من إجمالي ${data.total_pages} صفحة.`);

      (data.questions || []).forEach((item, idx) => {
        const card = document.createElement("div");
        card.className = "q-card";

        const header = document.createElement("div");
        header.className = "q-header";

        const title = document.createElement("div");
        title.className = "q-title";
        title.textContent = `${idx + 1}) ${item.label || "سؤال"} — صفحة ${item.page_number}`;

        const typeSelect = document.createElement("select");
        [
          { v: "mcq", t: "اختيار من متعدد (أ/ب/ج/د)" },
          { v: "tf", t: "صح وخطأ" },
          { v: "matching", t: "مزاوجة" },
          { v: "essay", t: "مقالي" },
        ].forEach((o) => {
          const opt = document.createElement("option");
          opt.value = o.v;
          opt.textContent = o.t;
          if ((item.question_type || "mcq") === o.v) opt.selected = true;
          typeSelect.appendChild(opt);
        });

        header.appendChild(title);
        header.appendChild(typeSelect);

        const img = document.createElement("img");
        img.className = "q-img";
        img.src = item.image;
        img.alt = item.label || `سؤال ${idx + 1}`;

        const answerBar = document.createElement("div");
        answerBar.className = "answer-bar";
        renderAnswerControls(answerBar, item);

        typeSelect.addEventListener("change", () => {
          item.question_type = typeSelect.value;
          item.answer = "";
          renderAnswerControls(answerBar, item);
        });

        card.appendChild(header);
        card.appendChild(img);
        card.appendChild(answerBar);
        questionsList.appendChild(card);
      });
    } catch (err) {
      setStatus("");
      setError("حدث خطأ أثناء الاتصال بالخادم.");
    } finally {
      extractQuestionsBtn.disabled = false;
    }
  });

  // زر عرض الصفحات كاملة (موجود مسبقاً)
  extractPdfBtn.addEventListener("click", async () => {
    setError("");
    setStatus("جاري تحميل الصفحات...");
    pdfPages.innerHTML = "";
    questionsList.innerHTML = "";

    const fd = buildFormData();
    if (!fd) {
      setStatus("");
      return;
    }

    extractPdfBtn.disabled = true;
    try {
      const resp = await fetch("/api/paste-import/pdf-pages", {
        method: "POST",
        body: fd,
      });
      const data = await resp.json();
      if (!resp.ok || !data.ok) {
        setStatus("");
        setError(data.error || "تعذر عرض الصفحات.");
        return;
      }

      setStatus(`تم عرض ${data.pages.length} صفحة من أصل ${data.total_pages}.`);
      data.pages.forEach((p) => {
        const label = document.createElement("div");
        label.className = "meta";
        label.textContent = `صفحة ${p.page_number}`;
        const img = document.createElement("img");
        img.src = p.image;
        img.alt = `صفحة ${p.page_number}`;
        pdfPages.appendChild(label);
        pdfPages.appendChild(img);
      });
    } catch (err) {
      setStatus("");
      setError("حدث خطأ أثناء الاتصال بالخادم.");
    } finally {
      extractPdfBtn.disabled = false;
    }
  });

  // عداد الأسطر والكلمات للصق النصي
  function updateCounter() {
    const text = pasteInput.value.trim();
    const lines = text ? text.split(/\r?\n/).filter((l) => l.trim()).length : 0;
    const words = text ? text.split(/\s+/).filter(Boolean).length : 0;
    textCounter.textContent = `الأسطر: ${lines} | الكلمات: ${words}`;
  }

  pasteInput.addEventListener("input", updateCounter);

  parseBtn.addEventListener("click", async () => {
    resultBox.innerHTML = "";
    const text = pasteInput.value.trim();
    if (!text) {
      resultBox.innerHTML = '<div class="error">يرجى لصق النص أولاً.</div>';
      return;
    }
    try {
      const resp = await fetch("/api/paste-import/parse", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text }),
      });
      const data = await resp.json();
      if (!resp.ok || !data.ok) {
        resultBox.innerHTML = `<div class="error">${data.error || "تعذر تحليل النص."}</div>`;
        return;
      }
      resultBox.innerHTML = `<div class="status">تم تحليل النص: ${data.lines_count} سطر، ${data.words_count} كلمة.</div>`;
    } catch (err) {
      resultBox.innerHTML = '<div class="error">حدث خطأ أثناء تحليل النص.</div>';
    }
  });

  clearBtn.addEventListener("click", () => {
    pasteInput.value = "";
    resultBox.innerHTML = "";
    updateCounter();
  });
});
