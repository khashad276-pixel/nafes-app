(function () {
  const qList = document.getElementById("questionsList");
  const total = parseInt(qList ? qList.dataset.total : "5", 10) || 5;
  const answers = {};
  const answeredEl = document.getElementById("answeredCount");
  const remainingEl = document.getElementById("remainingCount");

  function updateStats() {
    const count = Object.keys(answers).length;
    if (answeredEl) answeredEl.textContent = count;
    if (remainingEl) remainingEl.textContent = Math.max(0, total - count);
  }

  document.querySelectorAll(".bubble").forEach(function (btn) {
    btn.addEventListener("click", function () {
      const q = btn.dataset.q;
      const opt = btn.dataset.opt;
      document.querySelectorAll('.bubble[data-q="' + q + '"]').forEach(function (b) {
        b.classList.remove("selected");
      });
      btn.classList.add("selected");
      answers[q] = opt;
      updateStats();
    });
  });

  const clearBtn = document.getElementById("clearBtn");
  if (clearBtn) {
    clearBtn.addEventListener("click", function () {
      document.querySelectorAll(".bubble").forEach(function (b) {
        b.classList.remove("selected");
      });
      for (const k in answers) delete answers[k];
      updateStats();
    });
  }

  const submitBtn = document.getElementById("submitBtn");
  if (submitBtn) {
    submitBtn.addEventListener("click", function () {
      const count = Object.keys(answers).length;
      if (count < total) {
        const ok = confirm("لا يزال هناك " + (total - count) + " أسئلة بدون تظليل. هل تريد التسليم؟");
        if (!ok) return;
      }
      alert("تم حفظ إجاباتك (" + count + " من " + total + ") بنجاح.");
    });
  }

  const fileInput = document.getElementById("fileInput");
  const placeholderBox = document.getElementById("placeholderBox");
  const previewImage = document.getElementById("previewImage");
  const previewPdf = document.getElementById("previewPdf");
  const fileNameLabel = document.getElementById("fileNameLabel");
  let currentUrl = null;

  if (fileInput) {
    fileInput.addEventListener("change", function (e) {
      const file = e.target.files[0];
      if (!file) return;

      if (currentUrl) URL.revokeObjectURL(currentUrl);
      currentUrl = URL.createObjectURL(file);
      if (fileNameLabel) fileNameLabel.textContent = file.name;
      if (placeholderBox) placeholderBox.style.display = "none";

      if (file.type === "application/pdf" || file.name.toLowerCase().endsWith(".pdf")) {
        previewImage.style.display = "none";
        previewPdf.data = currentUrl;
        previewPdf.style.display = "block";
      } else if (file.type.startsWith("image/")) {
        previewPdf.style.display = "none";
        previewImage.src = currentUrl;
        previewImage.style.display = "block";
      } else {
        if (placeholderBox) placeholderBox.style.display = "block";
        alert("الرجاء اختيار ملف PDF أو صورة.");
      }
    });
  }
})();
