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
    submitBtn.addEventListener("click", async function () {
      const count = Object.keys(answers).length;
      if (count < total) {
        const ok = confirm("لا يزال هناك " + (total - count) + " أسئلة بدون تظليل. هل تريد التسليم؟");
        if (!ok) return;
      }

      const gate = document.getElementById("pinGate");
      const examId = (gate && gate.getAttribute("data-exam-id")) || "test1";
      const student = window.NAFES_STUDENT || {};

      submitBtn.disabled = true;
      submitBtn.textContent = "جاري التسليم...";

      try {
        const res = await fetch("/api/omr-exam/submit", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            exam_id: examId,
            student_id: student.student_id || "",
            student_name: student.student_name || "طالب",
            grade_name: student.grade_name || "",
            class_name: student.class_name || "",
            answers: answers,
          }),
        });
        const data = await res.json();
        if (!res.ok) {
          alert(data.error || "حدث خطأ أثناء تسليم الورقة.");
          submitBtn.disabled = false;
          submitBtn.textContent = "تسليم ورقة الإجابة";
          return;
        }

        const scoreMsg =
          typeof data.score !== "undefined" && typeof data.total !== "undefined"
            ? "\nالدرجة: " + data.score + " من " + data.total
            : "";
        alert("تم تسليم ورقة الإجابة وحفظها بنجاح ✓" + scoreMsg);
        submitBtn.textContent = "تم التسليم ✓";
      } catch {
        alert("تعذر الاتصال بالخادم، حاول مرة أخرى.");
        submitBtn.disabled = false;
        submitBtn.textContent = "تسليم ورقة الإجابة";
      }
    });
  }

  const fileInput = document.getElementById("fileInput");
  const placeholderBox = document.getElementById("placeholderBox");
  const previewImage = document.getElementById("previewImage");
  const previewPdf = document.getElementById("previewPdf");
  const viewerBody = document.getElementById("viewerBody");
  const fileNameLabel = document.getElementById("fileNameLabel");

  let currentUrls = [];
  let zoomLevel = 100;

  // شريط أزرار الزوم
  let zoomBar = document.getElementById("zoomBar");
  if (!zoomBar && viewerBody) {
    zoomBar = document.createElement("div");
    zoomBar.id = "zoomBar";
    zoomBar.style.display = "none";
    zoomBar.style.gap = "8px";
    zoomBar.style.justifyContent = "center";
    zoomBar.style.alignItems = "center";
    zoomBar.style.padding = "8px";
    zoomBar.style.background = "#f8fafc";
    zoomBar.style.borderRadius = "8px";
    zoomBar.style.marginBottom = "10px";
    zoomBar.style.position = "sticky";
    zoomBar.style.top = "0";
    zoomBar.style.zIndex = "10";
    zoomBar.style.border = "1px solid #e2e8f0";

    const btnStyle =
      "padding:6px 14px; border:1px solid #cbd5e1; border-radius:6px; background:#fff; font-weight:700; cursor:pointer; font-size:0.95rem;";

    const btnOut = document.createElement("button");
    btnOut.type = "button";
    btnOut.textContent = "تصغير −";
    btnOut.style.cssText = btnStyle;

    const zoomText = document.createElement("span");
    zoomText.id = "zoomText";
    zoomText.textContent = "100%";
    zoomText.style.fontWeight = "700";
    zoomText.style.minWidth = "48px";
    zoomText.style.textAlign = "center";

    const btnIn = document.createElement("button");
    btnIn.type = "button";
    btnIn.textContent = "تكبير +";
    btnIn.style.cssText = btnStyle;

    const btnReset = document.createElement("button");
    btnReset.type = "button";
    btnReset.textContent = "الأصلي";
    btnReset.style.cssText = btnStyle;

    zoomBar.appendChild(btnOut);
    zoomBar.appendChild(zoomText);
    zoomBar.appendChild(btnIn);
    zoomBar.appendChild(btnReset);
    viewerBody.appendChild(zoomBar);

    function applyZoom() {
      zoomText.textContent = zoomLevel + "%";
      document.querySelectorAll("#pagesBox img").forEach(function (img) {
        img.style.width = zoomLevel + "%";
        img.style.maxWidth = "none";
      });
    }

    btnIn.addEventListener("click", function () {
      if (zoomLevel < 300) {
        zoomLevel += 25;
        applyZoom();
      }
    });
    btnOut.addEventListener("click", function () {
      if (zoomLevel > 50) {
        zoomLevel -= 25;
        applyZoom();
      }
    });
    btnReset.addEventListener("click", function () {
      zoomLevel = 100;
      applyZoom();
    });
  }

  // حاوية الصور مع تمرير أفقي عند التكبير
  let pagesBox = document.getElementById("pagesBox");
  if (!pagesBox && viewerBody) {
    pagesBox = document.createElement("div");
    pagesBox.id = "pagesBox";
    pagesBox.style.width = "100%";
    pagesBox.style.overflowX = "auto";
    pagesBox.style.display = "none";
    viewerBody.appendChild(pagesBox);
  }

  // نافذة تكبير ملء الشاشة عند لمس أي صورة
  let modal = document.getElementById("imgZoomModal");
  if (!modal) {
    modal = document.createElement("div");
    modal.id = "imgZoomModal";
    modal.style.cssText =
      "display:none; position:fixed; inset:0; background:rgba(0,0,0,0.92); z-index:9999; overflow:auto; text-align:center; padding:16px;";
    const closeBtn = document.createElement("button");
    closeBtn.type = "button";
    closeBtn.textContent = "✕ إغلاق";
    closeBtn.style.cssText =
      "position:fixed; top:14px; left:14px; z-index:10000; padding:8px 16px; border:none; border-radius:8px; background:#ef4444; color:#fff; font-weight:700; cursor:pointer;";
    const modalImg = document.createElement("img");
    modalImg.id = "modalZoomImg";
    modalImg.style.cssText =
      "max-width:none; width:100%; height:auto; margin-top:46px; border-radius:6px;";
    closeBtn.addEventListener("click", function () {
      modal.style.display = "none";
      modalImg.src = "";
    });
    modal.appendChild(closeBtn);
    modal.appendChild(modalImg);
    document.body.appendChild(modal);
  }

  if (fileInput) {
    fileInput.addEventListener("change", function (e) {
      const files = Array.from(e.target.files || []);
      if (!files.length) return;

      // تنظيف الروابط القديمة من الذاكرة
      currentUrls.forEach(function (u) {
        URL.revokeObjectURL(u);
      });
      currentUrls = [];

      if (placeholderBox) placeholderBox.style.display = "none";
      if (previewImage) previewImage.style.display = "none";
      if (previewPdf) previewPdf.style.display = "none";
      if (pagesBox) {
        pagesBox.innerHTML = "";
        pagesBox.style.display = "block";
      }
      if (zoomBar) zoomBar.style.display = "flex";
      if (viewerBody) viewerBody.style.display = "block";

      zoomLevel = 100;
      const zoomText = document.getElementById("zoomText");
      if (zoomText) zoomText.textContent = "100%";

      // تصفية الصور حتى 30 صورة كحد أقصى
      const imageFiles = files
        .filter(function (f) {
          return f.type.startsWith("image/");
        })
        .slice(0, 30);

      if (imageFiles.length > 0) {
        if (fileNameLabel) {
          fileNameLabel.textContent =
            imageFiles.length === 1
              ? imageFiles[0].name
              : "تم تحميل " + imageFiles.length + " صورة (اضغط على أي صورة للتكبير)";
        }

        // ترتيب الصور حسب الاسم عشان ما تلخبط الصفحات
        imageFiles.sort(function (a, b) {
          return a.name.localeCompare(b.name, undefined, { numeric: true });
        });

        imageFiles.forEach(function (file, idx) {
          const url = URL.createObjectURL(file);
          currentUrls.push(url);

          const wrap = document.createElement("div");
          wrap.style.marginBottom = "12px";

          const label = document.createElement("div");
          label.textContent = "صفحة " + (idx + 1) + " من " + imageFiles.length;
          label.style.cssText =
            "font-size:0.8rem; color:#475569; font-weight:700; margin-bottom:4px; text-align:right;";

          const img = document.createElement("img");
          img.src = url;
          img.loading = "lazy";
          img.alt = "صفحة " + (idx + 1);
          img.style.cssText =
            "width:100%; height:auto; display:block; border-radius:8px; box-shadow:0 2px 6px rgba(0,0,0,0.12); cursor:zoom-in;";

          img.addEventListener("click", function () {
            const modalImg = document.getElementById("modalZoomImg");
            if (modalImg && modal) {
              modalImg.src = url;
              modal.style.display = "block";
            }
          });

          wrap.appendChild(label);
          wrap.appendChild(img);
          pagesBox.appendChild(wrap);
        });
        return;
      }

      if (placeholderBox) {
        placeholderBox.textContent = "الرجاء اختيار صور (حتى 30 صورة).";
        placeholderBox.style.display = "block";
      }
      if (zoomBar) zoomBar.style.display = "none";
    });
  }
})();
