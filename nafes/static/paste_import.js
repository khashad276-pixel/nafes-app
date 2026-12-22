document.addEventListener("DOMContentLoaded", () => {
  const pdfFileInput = document.getElementById("pdfFileInput");
  const fromPageInput = document.getElementById("fromPage");
  const toPageInput = document.getElementById("toPage");
  const loadPdfBtn = document.getElementById("loadPdfBtn");
  const pdfStatus = document.getElementById("pdfStatus");
  const pdfError = document.getElementById("pdfError");

  const prevPageBtn = document.getElementById("prevPageBtn");
  const nextPageBtn = document.getElementById("nextPageBtn");
  const currentPageLabel = document.getElementById("currentPageLabel");
  const questionPageContainer = document.getElementById("questionPageContainer");

  const addQuestionBtn = document.getElementById("addQuestionBtn");
  const answerSheetList = document.getElementById("answerSheetList");
  const qCount = document.getElementById("qCount");
  const reviewBtn = document.getElementById("reviewBtn");
  const clearAllBtn = document.getElementById("clearAllBtn");
  const reviewSummary = document.getElementById("reviewSummary");

  let pages = []; // [{ page_number, image }]
  let currentIndex = 0;
  let answerSheet = []; // [{ id, number, page_number, type, answer }]
  let nextId = 1;

  function setStatus(msg) {
    pdfStatus.textContent = msg || "";
  }

  function setError(msg) {
    pdfError.textContent = msg || "";
  }

  function currentPageNumber() {
    if (!pages.length) return Number(fromPageInput.value || 1);
    return pages[currentIndex].page_number;
  }

  function renderCurrentPage() {
    if (!pages.length) {
      currentPageLabel.textContent = "لا توجد صفحات";
      prevPageBtn.disabled = true;
      nextPageBtn.disabled = true;
      questionPageContainer.innerHTML =
        '<div class="empty-note">حمّل ملف PDF بالأعلى لعرض صفحات الأسئلة هنا بوضوح كامل.</div>';
      return;
    }

    const p = pages[currentIndex];
    currentPageLabel.textContent = `صفحة ${p.page_number} (${currentIndex + 1} من ${pages.length})`;
    prevPageBtn.disabled = currentIndex === 0;
    nextPageBtn.disabled = currentIndex === pages.length - 1;

    questionPageContainer.innerHTML = "";
    const img = document.createElement("img");
    img.className = "pdf-img";
    img.src = p.image;
    img.alt = `صفحة الأسئلة ${p.page_number}`;
    questionPageContainer.appendChild(img);
  }

  function renderAnswerControls(container, item) {
    container.innerHTML = "";
    if (item.type === "mcq") {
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
    } else if (item.type === "tf") {
      [
        { key: "صح", text: "✓ صح" },
        { key: "خطأ", text: "✗ خطأ" },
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
    } else if (item.type === "matching") {
      const input = document.createElement("input");
      input.type = "text";
      input.className = "text-ans";
      input.placeholder = "مفتاح المزاوجة (مثال: 1-ب، 2-أ، 3-د)";
      input.value = item.answer || "";
      input.addEventListener("input", () => {
        item.answer = input.value;
      });
      container.appendChild(input);
    } else {
      const input = document.createElement("input");
      input.type = "text";
      input.className = "text-ans";
      input.placeholder = "الإجابة النموذجية للمقالي (للمعلم)";
      input.value = item.answer || "";
      input.addEventListener("input", () => {
        item.answer = input.value;
      });
      container.appendChild(input);
    }
  }

  function renderAnswerSheet() {
    qCount.textContent = String(answerSheet.length);
    answerSheetList.innerHTML = "";

    if (!answerSheet.length) {
      answerSheetList.innerHTML =
        '<div class="empty-note">اضغط «+ إضافة سؤال» لإدراج أرقام الأسئلة وتحديد نوعها وإجابتها الصحيحة.</div>';
      return;
    }

    answerSheet.forEach((item, idx) => {
      const card = document.createElement("div");
      card.className = "answer-item";

      const top = document.createElement("div");
      top.className = "answer-item-top";

      const leftInfo = document.createElement("div");
      leftInfo.className = "choices-row";

      const badge = document.createElement("span");
      badge.className = "q-badge";
      badge.textContent = `س ${idx + 1}`;

      const pageTag = document.createElement("span");
      pageTag.className = "q-page-tag";
      pageTag.textContent = `ص ${item.page_number}`;

      const typeSelect = document.createElement("select");
      [
        { v: "mcq", t: "اختيار (أ/ب/ج/د)" },
        { v: "tf", t: "صح / خطأ" },
        { v: "matching", t: "مزاوجة" },
        { v: "essay", t: "مقالي" },
      ].forEach((o) => {
        const opt = document.createElement("option");
        opt.value = o.v;
        opt.textContent = o.t;
        if (item.type === o.v) opt.selected = true;
        typeSelect.appendChild(opt);
      });

      leftInfo.appendChild(badge);
      leftInfo.appendChild(pageTag);
      leftInfo.appendChild(typeSelect);

      const delBtn = document.createElement("button");
      delBtn.type = "button";
      delBtn.className = "btn btn-red";
      delBtn.textContent = "حذف";
      delBtn.addEventListener("click", () => {
        answerSheet = answerSheet.filter((q) => q.id !== item.id);
        renderAnswerSheet();
      });

      top.appendChild(leftInfo);
      top.appendChild(delBtn);

      const controls = document.createElement("div");
      controls.className = "choices-row";
      renderAnswerControls(controls, item);

      typeSelect.addEventListener("change", () => {
        item.type = typeSelect.value;
        item.answer = "";
        renderAnswerControls(controls, item);
      });

      card.appendChild(top);
      card.appendChild(controls);
      answerSheetList.appendChild(card);
    });
  }

  loadPdfBtn.addEventListener("click", async () => {
    setError("");
    reviewSummary.style.display = "none";

    const file = pdfFileInput.files && pdfFileInput.files[0];
    if (!file) {
      setError("يرجى اختيار ملف PDF أولاً.");
      return;
    }

    const fd = new FormData();
    fd.append("file", file);
    fd.append("from_page", fromPageInput.value || "1");
    fd.append("to_page", toPageInput.value || fromPageInput.value || "1");

    setStatus("جاري تحميل صفحات الأسئلة...");
    loadPdfBtn.disabled = true;

    try {
      const resp = await fetch("/api/paste-import/pdf-pages", {
        method: "POST",
        body: fd,
      });
      const data = await resp.json();
      if (!resp.ok || !data.ok) {
        setStatus("");
        setError(data.error || "تعذر تحميل ملف PDF.");
        return;
      }

      pages = data.pages || [];
      currentIndex = 0;
      setStatus(`تم تحميل ${pages.length} صفحة من أصل ${data.total_pages}.`);
      renderCurrentPage();
    } catch (err) {
      setStatus("");
      setError("حدث خطأ أثناء الاتصال بالخادم.");
    } finally {
      loadPdfBtn.disabled = false;
    }
  });

  prevPageBtn.addEventListener("click", () => {
    if (currentIndex > 0) {
      currentIndex -= 1;
      renderCurrentPage();
    }
  });

  nextPageBtn.addEventListener("click", () => {
    if (currentIndex < pages.length - 1) {
      currentIndex += 1;
      renderCurrentPage();
    }
  });

  addQuestionBtn.addEventListener("click", () => {
    answerSheet.push({
      id: nextId++,
      page_number: currentPageNumber(),
      type: "mcq",
      answer: "",
    });
    renderAnswerSheet();
  });

  reviewBtn.addEventListener("click", () => {
    if (!answerSheet.length) {
      reviewSummary.style.display = "block";
      reviewSummary.textContent = "لا توجد أسئلة في ورقة الإجابة بعد.";
      return;
    }

    const typeNames = {
      mcq: "اختيار من متعدد",
      tf: "صح/خطأ",
      matching: "مزاوجة",
      essay: "مقالي",
    };

    const lines = answerSheet.map((q, idx) => {
      const ans = q.answer ? q.answer : "لم تُحدد بعد";
      return `س ${idx + 1} (ص ${q.page_number}) — ${typeNames[q.type]} — الإجابة: ${ans}`;
    });

    reviewSummary.style.display = "block";
    reviewSummary.textContent = "ملخص مفتاح الإجابة للمراجعة:\n" + lines.join("\n");
  });

  clearAllBtn.addEventListener("click", () => {
    answerSheet = [];
    reviewSummary.style.display = "none";
    renderAnswerSheet();
  });
});
