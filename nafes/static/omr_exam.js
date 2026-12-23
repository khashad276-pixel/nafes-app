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
  const viewerBody = document.getElementById("viewerBody");
  const fileNameLabel = document.getElementById("fileNameLabel");
  const progressBox = document.getElementById("progressBox");
  const progressBar = document.getElementById("progressBar");
  const progressText = document.getElementById("progressText");

  let pdfPagesBox = document.getElementById("pdfPagesBox");
  if (!pdfPagesBox && viewerBody) {
    pdfPagesBox = document.createElement("div");
    pdfPagesBox.id = "pdfPagesBox";
    pdfPagesBox.style.width = "100%";
    pdfPagesBox.style.display = "none";
    viewerBody.appendChild(pdfPagesBox);
  }

  if (fileInput) {
    fileInput.addEventListener("change", function (e) {
      const file = e.target.files[0];
      if (!file) return;

      if (progressBox) progressBox.style.display = "block";
      if (progressBar) progressBar.style.width = "10%";
      if (progressText) progressText.textContent = "جاري تجهيز الملف...";
      if (fileNameLabel) fileNameLabel.textContent = file.name;
      if (placeholderBox) placeholderBox.style.display = "none";
      if (previewImage) previewImage.style.display = "none";
      if (previewPdf) previewPdf.style.display = "none";
      if (pdfPagesBox) {
        pdfPagesBox.innerHTML = "";
        pdfPagesBox.style.display = "none";
      }

      const isPdf = file.type === "application/pdf" || file.name.toLowerCase().endsWith(".pdf");
      const isImg = file.type.startsWith("image/");

      if (isImg) {
        const reader = new FileReader();
        reader.onload = function (ev) {
          previewImage.src = ev.target.result;
          previewImage.style.display = "block";
          if (progressBar) progressBar.style.width = "100%";
          if (progressText) progressText.textContent = "تم عرض الصورة بنجاح";
          setTimeout(function () {
            if (progressBox) progressBox.style.display = "none";
          }, 1200);
        };
        reader.readAsDataURL(file);
        return;
      }

      if (isPdf) {
        if (typeof pdfjsLib === "undefined") {
          if (progressText) progressText.textContent = "مكتبة PDF.js لم تُحمّل (تحقق من CSP).";
          if (placeholderBox) placeholderBox.style.display = "block";
          return;
        }

        pdfjsLib.GlobalWorkerOptions.workerSrc =
          "https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/pdf.worker.min.js";

        const reader = new FileReader();
        reader.onload = function (ev) {
          const typedArray = new Uint8Array(ev.target.result);
          pdfjsLib.getDocument(typedArray).promise.then(function (pdf) {
            pdfPagesBox.style.display = "block";
            viewerBody.style.display = "block";
            const totalPages = pdf.numPages;

            let rendered = 0;
            function renderPage(num) {
              pdf.getPage(num).then(function (page) {
                const viewport = page.getViewport({ scale: 1.5 });
                const canvas = document.createElement("canvas");
                const ctx = canvas.getContext("2d");
                canvas.width = viewport.width;
                canvas.height = viewport.height;
                canvas.style.width = "100%";
                canvas.style.height = "auto";
                canvas.style.borderRadius = "8px";
                canvas.style.marginBottom = "10px";
                canvas.style.background = "#fff";
                canvas.style.boxShadow = "0 2px 6px rgba(0,0,0,0.1)";

                pdfPagesBox.appendChild(canvas);

                page.render({ canvasContext: ctx, viewport: viewport }).promise.then(function () {
                  rendered++;
                  const pct = Math.round((rendered / totalPages) * 100);
                  if (progressBar) progressBar.style.width = pct + "%";
                  if (progressText) {
                    progressText.textContent = "تم عرض صفحة " + rendered + " من " + totalPages;
                  }
                  if (rendered < totalPages) {
                    renderPage(num + 1);
                  } else {
                    setTimeout(function () {
                      if (progressBox) progressBox.style.display = "none";
                    }, 1500);
                  }
                });
              });
            }
            renderPage(1);
          }).catch(function () {
            if (progressText) progressText.textContent = "تعذرت قراءة ملف PDF.";
            if (placeholderBox) placeholderBox.style.display = "block";
          });
        };
        reader.readAsArrayBuffer(file);
        return;
      }

      if (progressText) progressText.textContent = "الرجاء اختيار ملف PDF أو صورة.";
      if (placeholderBox) placeholderBox.style.display = "block";
    });
  }
})();
