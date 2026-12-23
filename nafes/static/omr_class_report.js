(function () {
  const sheet = document.getElementById("reportSheet");
  const examId = sheet.dataset.examId || "test1";
  const className = sheet.dataset.className || "";

  const btnPrint = document.getElementById("btnPrint");
  const btnExportImg = document.getElementById("btnExportImg");

  btnPrint.addEventListener("click", () => window.print());
  btnExportImg.addEventListener("click", () => {
    // في حال عدم توفر مكتبة تحويل، نفتح نافذة الطباعة أو حفظ الصفحة كـ PDF/صورة
    window.print();
  });

  function drawBarChart(canvasId, skills) {
    const c = document.getElementById(canvasId);
    const ctx = c.getContext("2d");
    const w = c.width;
    const h = c.height;
    ctx.clearRect(0, 0, w, h);

    if (!skills.length) {
      ctx.fillStyle = "#64748b";
      ctx.font = "13px sans-serif";
      ctx.textAlign = "center";
      ctx.fillText("لا توجد بيانات مهارات", w / 2, h / 2);
      return;
    }

    const pad = 28;
    const plotW = w - pad * 2;
    const plotH = h - pad * 2;
    const barW = Math.min(48, plotW / skills.length - 10);
    const colors = ["#2563eb", "#16a34a", "#d97706", "#7c3aed", "#0891b2", "#dc2626"];

    ctx.strokeStyle = "#cbd5e1";
    ctx.beginPath();
    ctx.moveTo(pad, h - pad);
    ctx.lineTo(w - pad, h - pad);
    ctx.stroke();

    skills.forEach((sk, i) => {
      const pct = Math.max(0, Math.min(100, sk.percent));
      const bh = (pct / 100) * plotH;
      const x = pad + (i * plotW) / skills.length + (plotW / skills.length - barW) / 2;
      const y = h - pad - bh;

      ctx.fillStyle = colors[i % colors.length];
      ctx.fillRect(x, y, barW, bh);

      ctx.fillStyle = "#0f172a";
      ctx.font = "11px sans-serif";
      ctx.textAlign = "center";
      ctx.fillText(Math.round(pct) + "%", x + barW / 2, y - 5);

      const label = sk.name.length > 10 ? sk.name.slice(0, 10) + "…" : sk.name;
      ctx.fillStyle = "#334155";
      ctx.fillText(label, x + barW / 2, h - 10);
    });
  }

  function drawLineChart(canvasId, values) {
    const c = document.getElementById(canvasId);
    const ctx = c.getContext("2d");
    const w = c.width;
    const h = c.height;
    ctx.clearRect(0, 0, w, h);

    if (!values.length) {
      ctx.fillStyle = "#64748b";
      ctx.font = "13px sans-serif";
      ctx.textAlign = "center";
      ctx.fillText("لا توجد بيانات طلاب", w / 2, h / 2);
      return;
    }

    const sorted = [...values].sort((a, b) => a - b);
    const pad = 28;
    const plotW = w - pad * 2;
    const plotH = h - pad * 2;

    ctx.strokeStyle = "#cbd5e1";
    ctx.beginPath();
    ctx.moveTo(pad, h - pad);
    ctx.lineTo(w - pad, h - pad);
    ctx.stroke();

    ctx.strokeStyle = "#0d9488";
    ctx.lineWidth = 2.5;
    ctx.beginPath();
    sorted.forEach((v, i) => {
      const x = sorted.length === 1 ? w / 2 : pad + (i * plotW) / (sorted.length - 1);
      const y = h - pad - (Math.max(0, Math.min(100, v)) / 100) * plotH;
      if (i === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    });
    ctx.stroke();

    sorted.forEach((v, i) => {
      const x = sorted.length === 1 ? w / 2 : pad + (i * plotW) / (sorted.length - 1);
      const y = h - pad - (Math.max(0, Math.min(100, v)) / 100) * plotH;
      ctx.fillStyle = "#0f766e";
      ctx.beginPath();
      ctx.arc(x, y, 4, 0, Math.PI * 2);
      ctx.fill();
    });
  }

  function drawScatterChart(canvasId, students) {
    const c = document.getElementById(canvasId);
    const ctx = c.getContext("2d");
    const w = c.width;
    const h = c.height;
    ctx.clearRect(0, 0, w, h);

    if (!students.length) {
      ctx.fillStyle = "#64748b";
      ctx.font = "13px sans-serif";
      ctx.textAlign = "center";
      ctx.fillText("لا توجد بيانات", w / 2, h / 2);
      return;
    }

    const pad = 28;
    const plotW = w - pad * 2;
    const plotH = h - pad * 2;

    // خط المتوسط 70%
    const y70 = h - pad - 0.7 * plotH;
    ctx.setLineDash([4, 4]);
    ctx.strokeStyle = "#f59e0b";
    ctx.beginPath();
    ctx.moveTo(pad, y70);
    ctx.lineTo(w - pad, y70);
    ctx.stroke();
    ctx.setLineDash([]);

    students.forEach((st, i) => {
      const x = students.length === 1 ? w / 2 : pad + (i * plotW) / (students.length - 1);
      const y = h - pad - (Math.max(0, Math.min(100, st.percent)) / 100) * plotH;
      ctx.fillStyle = st.percent >= 90 ? "#16a34a" : st.percent >= 70 ? "#d97706" : "#dc2626";
      ctx.beginPath();
      ctx.arc(x, y, 5.5, 0, Math.PI * 2);
      ctx.fill();
    });
  }

  function drawPieChart(canvasId, high, mid, low) {
    const c = document.getElementById(canvasId);
    const ctx = c.getContext("2d");
    const w = c.width;
    const h = c.height;
    ctx.clearRect(0, 0, w, h);

    const total = high + mid + low;
    if (!total) {
      ctx.fillStyle = "#64748b";
      ctx.font = "13px sans-serif";
      ctx.textAlign = "center";
      ctx.fillText("لا توجد بيانات", w / 2, h / 2);
      return;
    }

    const slices = [
      { label: "متميز (>=90%)", val: high, color: "#16a34a" },
      { label: "متقن (70-89%)", val: mid, color: "#f59e0b" },
      { label: "يحتاج دعم (<70%)", val: low, color: "#dc2626" },
    ];

    const cx = 135;
    const cy = h / 2;
    const r = Math.min(60, h / 2 - 14);
    let start = -Math.PI / 2;

    slices.forEach((sl) => {
      if (!sl.val) return;
      const angle = (sl.val / total) * Math.PI * 2;
      ctx.fillStyle = sl.color;
      ctx.beginPath();
      ctx.moveTo(cx, cy);
      ctx.arc(cx, cy, r, start, start + angle);
      ctx.closePath();
      ctx.fill();
      start += angle;
    });

    // المفتاح (Legend)
    let ly = 45;
    ctx.font = "12px sans-serif";
    ctx.textAlign = "left";
    slices.forEach((sl) => {
      ctx.fillStyle = sl.color;
      ctx.fillRect(230, ly - 10, 12, 12);
      ctx.fillStyle = "#0f172a";
      const pct = Math.round((sl.val / total) * 100);
      ctx.fillText(`${sl.label}: ${sl.val} (${pct}%)`, 248, ly);
      ly += 28;
    });
  }

  async function loadReport() {
    const qs = className ? `?class_name=${encodeURIComponent(className)}` : "";
    try {
      const resp = await fetch(`/api/omr/class-report/${encodeURIComponent(examId)}${qs}`, {
        credentials: "same-origin",
      });
      if (!resp.ok) throw new Error("fetch failed");
      const data = await resp.json();

      document.getElementById("reportTitle").textContent = data.title || "التحليل الجماعي للفصل";
      document.getElementById("reportMeta").textContent =
        `الصف: ${data.grade_name || "-"} | الفصل: ${data.class_name || "-"} | المادة: ${data.subject || "-"}`;

      const students = data.students || [];
      const count = students.length;
      const avg = count ? (students.reduce((s, x) => s + x.percent, 0) / count).toFixed(1) : 0;
      const max = count ? Math.max(...students.map((x) => x.percent)).toFixed(1) : 0;
      const high = students.filter((x) => x.percent >= 90).length;
      const mid = students.filter((x) => x.percent >= 70 && x.percent < 90).length;
      const low = students.filter((x) => x.percent < 70).length;

      document.getElementById("kpiCount").textContent = count;
      document.getElementById("kpiAvg").textContent = avg + "%";
      document.getElementById("kpiMax").textContent = max + "%";
      document.getElementById("kpiLow").textContent = low;

      drawBarChart("barChart", data.skills || []);
      drawLineChart("lineChart", students.map((x) => x.percent));
      drawScatterChart("scatterChart", students);
      drawPieChart("pieChart", high, mid, low);

      const tbody = document.getElementById("studentsBody");
      if (!count) {
        tbody.innerHTML = '<tr><td colspan="6">لا توجد تسليمات لهذا الفصل حتى الآن.</td></tr>';
        return;
      }

      tbody.innerHTML = "";
      students.forEach((st, idx) => {
        const tr = document.createElement("tr");
        const levelClass = st.percent >= 90 ? "t-high" : st.percent >= 70 ? "t-mid" : "t-low";
        const levelText = st.percent >= 90 ? "متميز" : st.percent >= 70 ? "متقن" : "يحتاج دعم";
        const actionText = st.percent >= 90 ? "خطة إثرائية" : st.percent >= 70 ? "تعزيز" : "خطة علاجية";

        tr.innerHTML = `
          <td>${idx + 1}</td>
          <td class="name">${st.student_name}</td>
          <td>${st.score} / ${st.total}</td>
          <td>${st.percent}%</td>
          <td><span class="tag ${levelClass}">${levelText}</span></td>
          <td>${actionText}</td>
        `;
        tbody.appendChild(tr);
      });
    } catch (e) {
      document.getElementById("studentsBody").innerHTML =
        '<tr><td colspan="6">تعذر تحميل بيانات التقرير حالياً.</td></tr>';
    }
  }

  loadReport();
})();
