document.addEventListener("DOMContentLoaded", () => {
  const wrapper = document.getElementById("omrApp");
  if (!wrapper) return;

  const pdfUrl = wrapper.dataset.pdfUrl;
  const totalQuestions = parseInt(wrapper.dataset.totalQuestions || "10", 10);
  const examId = wrapper.dataset.examId || "demo";
  const submitUrl = wrapper.dataset.submitUrl || "/api/omr-exam/submit";

  const bubbleGrid = document.getElementById("bubbleGrid");
  const answeredCountEl = document.getElementById("answeredCount");
  const remainingCountEl = document.getElementById("remainingCount");
  const submitBtn = document.getElementById("submitExamBtn");
  const resetBtn = document.getElementById("resetExamBtn");
  const resultBox = document.getElementById("resultBox");

  const options = ["أ", "ب", "ج", "د"];

  function buildBubbleSheet() {
    bubbleGrid.innerHTML = "";
    for (let i = 1; i <= totalQuestions; i++) {
      const row = document.createElement("div");
      row.className = "question-row";
      row.dataset.question = i;

      const qNum = document.createElement("span");
      qNum.className = "q-number";
      qNum.textContent = `${i}.`;

      const group = document.createElement("div");
      group.className = "bubbles-group";

      options.forEach((opt) => {
        const label = document.createElement("label");
        label.className = "bubble-label";

        const input = document.createElement("input");
        input.type = "radio";
        input.name = `q_${i}`;
        input.value = opt;
        input.addEventListener("change", () => {
          row.classList.add("answered");
          updateProgress();
        });

        const circle = document.createElement("span");
        circle.className = "bubble-circle";
        circle.textContent = opt;

        label.appendChild(input);
        label.appendChild(circle);
        group.appendChild(label);
      });

      row.appendChild(qNum);
      row.appendChild(group);
      bubbleGrid.appendChild(row);
    }
    updateProgress();
  }

  function updateProgress() {
    let answered = 0;
    for (let i = 1; i <= totalQuestions; i++) {
      if (document.querySelector(`input[name="q_${i}"]:checked`)) {
        answered++;
      }
    }
    answeredCountEl.textContent = answered;
    remainingCountEl.textContent = totalQuestions - answered;
  }

  const pdfContainer = document.getElementById("pdfContainer");
  let currentScale = 1.2;

  async function renderPdf() {
    if (!pdfUrl) {
      pdfContainer.innerHTML = "<p style='color:#fff;'>لا يوجد ملف PDF مرفق لهذا الاختبار.</p>";
      return;
    }

    if (typeof window.pdfjsLib !== "undefined") {
      try {
        pdfContainer.innerHTML = "<p style='color:#fff;'>جاري تحميل ورقة الأسئلة...</p>";
        const pdf = await window.pdfjsLib.getDocument(pdfUrl).promise;
        pdfContainer.innerHTML = "";

        for (let pageNum = 1; pageNum <= pdf.numPages; pageNum++) {
          const page = await pdf.getPage(pageNum);
          const viewport = page.getViewport({ scale: currentScale });
          const canvas = document.createElement("canvas");
          const ctx = canvas.getContext("2d");
          canvas.className = "pdf-canvas";
          canvas.height = viewport.height;
          canvas.width = viewport.width;
          pdfContainer.appendChild(canvas);
          await page.render({ canvasContext: ctx, viewport }).promise;
        }
      } catch (err) {
        console.error("PDF.js error:", err);
        pdfContainer.innerHTML = `<iframe src="${pdfUrl}" width="100%" height="100%" style="border:none;"></iframe>`;
      }
    } else {
      pdfContainer.innerHTML = `<iframe src="${pdfUrl}" width="100%" height="100%" style="border:none;"></iframe>`;
    }
  }

  document.getElementById("zoomInBtn")?.addEventListener("click", () => {
    currentScale = Math.min(currentScale + 0.2, 2.4);
    renderPdf();
  });

  document.getElementById("zoomOutBtn")?.addEventListener("click", () => {
    currentScale = Math.max(currentScale - 0.2, 0.8);
    renderPdf();
  });

  resetBtn.addEventListener("click", () => {
    if (!confirm("هل أنت متأكد من مسح جميع الإجابات المظللة؟")) return;
    document.querySelectorAll('input[type="radio"]:checked').forEach((el) => {
      el.checked = false;
    });
    document.querySelectorAll(".question-row").forEach((row) => {
      row.classList.remove("answered");
    });
    resultBox.className = "result-box";
    resultBox.textContent = "";
    updateProgress();
  });

  submitBtn.addEventListener("click", async () => {
    const answers = {};
    for (let i = 1; i <= totalQuestions; i++) {
      const checked = document.querySelector(`input[name="q_${i}"]:checked`);
      answers[String(i)] = checked ? checked.value : null;
    }

    const unanswered = Object.values(answers).filter((v) => v === null).length;
    if (unanswered > 0) {
      const proceed = confirm(`يوجد ${unanswered} سؤال لم يتم تظليله. هل تريد التسليم على أي حال؟`);
      if (!proceed) return;
    }

    submitBtn.disabled = true;
    submitBtn.textContent = "جاري الإرسال...";

    try {
      const response = await fetch(submitUrl, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ exam_id: examId, answers }),
      });

      const data = await response.json();
      if (!response.ok) throw new Error(data.error || "حدث خطأ أثناء التسليم");

      resultBox.className = "result-box success";
      if (typeof data.score !== "undefined") {
        resultBox.textContent = `تم تسليم إجاباتك بنجاح! الدرجة: ${data.score} من ${data.total}`;
      } else {
        resultBox.textContent = "تم حفظ ورقة التظليل وتسليم إجاباتك بنجاح.";
      }
    } catch (err) {
      resultBox.className = "result-box error";
      resultBox.textContent = err.message;
    } finally {
      submitBtn.disabled = false;
      submitBtn.textContent = "تسليم ورقة الإجابة";
    }
  });

  buildBubbleSheet();
  renderPdf();
});
