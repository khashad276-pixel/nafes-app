(function () {
  const root = document.getElementById("reportRoot");
  if (!root) return;
  const examId = root.getAttribute("data-exam-id");
  const pin = root.getAttribute("data-pin");

  const btnPrint = document.getElementById("btnPrint");
  if (btnPrint) btnPrint.addEventListener("click", () => window.print());

  function levelLabel(pct) {
    if (pct >= 85) return "متقن";
    if (pct >= 70) return "جيد جداً";
    if (pct >= 50) return "يحتاج دعم";
    return "تدخل عاجل";
  }

  async function load() {
    const tbody = document.getElementById("skillsBody");
    try {
      const r = await fetch(`/api/omr/student-report/${encodeURIComponent(examId)}/${encodeURIComponent(pin)}`, {
        credentials: "same-origin",
      });
      const d = await r.json();
      if (!r.ok) {
        tbody.innerHTML = `<tr><td colspan="4">${d.error || "تعذر تحميل التقرير."}</td></tr>`;
        return;
      }
      document.getElementById("examTitle").textContent = d.exam_title || "اختبار نافس";
      document.getElementById("stName").textContent = d.student_name || "-";
      document.getElementById("stClass").textContent = `${d.grade_name || "-"} / ${d.class_name || "-"}`;
      document.getElementById("stSubject").textContent = d.subject || "-";
      document.getElementById("stPin").textContent = d.pin || "-";
      document.getElementById("kScore").textContent = `${d.score} / ${d.total}`;
      document.getElementById("kPercent").textContent = `${d.percent}%`;
      document.getElementById("kLevel").textContent = levelLabel(Number(d.percent || 0));

      const skills = d.skills || [];
      tbody.innerHTML = skills.length
        ? skills.map((s) => `<tr><td>${s.name}</td><td>${s.correct}</td><td>${s.total}</td><td>${s.percent}%</td></tr>`).join("")
        : `<tr><td colspan="4">لم تُربط مهارات تفصيلية بهذا التصحيح.</td></tr>`;

      const planBox = document.getElementById("planBox");
      if (d.plan) {
        const typeLbl = d.plan.plan_type === "remedial" ? "خطة علاجية" : "خطة إثرائية";
        const statusLbl = d.plan.status === "approved" ? "معتمدة" : "مسودة";
        planBox.innerHTML = `<strong>${typeLbl} (${statusLbl}):</strong> ${d.plan.plan_text}`;
      }
    } catch {
      tbody.innerHTML = `<tr><td colspan="4">تعذر الاتصال بالخادم.</td></tr>`;
    }
  }

  load();
})();

