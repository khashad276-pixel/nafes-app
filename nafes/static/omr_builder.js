(function () {
  const ROLE_AR = {
    teacher: "المعلم",
    counselor: "الموجه الطلابي",
    naafes_admin: "منسق نافس",
    principal: "مدير المدرسة",
  };

  function parsePairs(str) {
    const out = {};
    (str || "").split(/[,،\n]/).forEach((part) => {
      const idx = part.indexOf(":");
      if (idx > 0) {
        const k = part.slice(0, idx).trim();
        const v = part.slice(idx + 1).trim();
        if (k && v) out[k] = v;
      }
    });
    return out;
  }

  async function loadAll() {
    await Promise.all([loadExams(), loadPlans()]);
  }

  async function loadExams() {
    const box = document.getElementById("examsList");
    try {
      const r = await fetch("/api/omr/exams", { credentials: "same-origin" });
      if (!r.ok) {
        box.textContent = "سجّل الدخول أولاً لعرض اختبارات مدرستك.";
        return;
      }
      const data = await r.json();
      const exams = data.exams || [];
      if (!exams.length) {
        box.textContent = "لا توجد اختبارات بعد. أنشئ أول اختبار من النموذج.";
        return;
      }
      box.innerHTML = "";
      exams.forEach((ex) => {
        const div = document.createElement("div");
        div.className = "item";
        const isOk = ex.status === "approved";
        const badge = isOk
          ? '<span class="badge b-ok">معتمد</span>'
          : `<span class="badge b-wait">بانتظار: ${ROLE_AR[ex.next_role] || ex.next_role || ""}</span>`;
        const examUrl = `${location.origin}/omr-exam/${ex.id}`;
        const repUrl = `${location.origin}/omr-report/${ex.id}?class_name=${encodeURIComponent(ex.class_name || "")}`;
        div.innerHTML = `
          <div><strong>${ex.title}</strong> ${badge}</div>
          <div>${ex.grade_name || "-"} | فصل: ${ex.class_name || "الكل"} | ${ex.subject || "-"}</div>
          <div style="margin-top:6px;display:flex;gap:6px;flex-wrap:wrap;">
            ${!isOk ? `<button class="btn btn-ok btn-sm" data-approve="${ex.id}">اعتماد الآن</button>` : ""}
            <a class="btn btn-sm" style="text-decoration:none;" href="${examUrl}">فتح الاختبار</a>
            <a class="btn btn-sm" style="text-decoration:none;background:#0f766e;" href="${repUrl}">تقرير الفصل</a>
            <button class="btn btn-sm" style="background:#475569;" data-copy="${examUrl}">نسخ رابط الطالب</button>
          </div>
        `;
        box.appendChild(div);
      });

      box.querySelectorAll("[data-approve]").forEach((btn) => {
        btn.addEventListener("click", async () => {
          const res = await fetch(`/api/omr/exams/${btn.dataset.approve}/approve`, {
            method: "POST",
            credentials: "same-origin",
          });
          const d = await res.json();
          if (!res.ok) alert(d.error || "غير مصرح بالاعتماد في هذه الخطوة");
          loadExams();
        });
      });

      box.querySelectorAll("[data-copy]").forEach((btn) => {
        btn.addEventListener("click", async () => {
          await navigator.clipboard.writeText(btn.dataset.copy);
          btn.textContent = "تم النسخ ✓";
          setTimeout(() => (btn.textContent = "نسخ رابط الطالب"), 1500);
        });
      });
    } catch {
      box.textContent = "تعذر تحميل الاختبارات.";
    }
  }

  async function loadPlans() {
    const box = document.getElementById("plansList");
    try {
      const r = await fetch("/api/omr/plans", { credentials: "same-origin" });
      if (!r.ok) {
        box.textContent = "سجّل الدخول أولاً لعرض الخطط.";
        return;
      }
      const data = await r.json();
      const plans = data.plans || [];
      if (!plans.length) {
        box.textContent = "لا توجد مسودات خطط حالياً (تظهر تلقائياً بعد تسليم الطلاب).";
        return;
      }
      box.innerHTML = "";
      plans.forEach((p) => {
        const div = document.createElement("div");
        div.className = "item";
        const typeLbl = p.plan_type === "remedial" ? "خطة علاجية" : "خطة إثرائية";
        const badge = p.status === "approved"
          ? '<span class="badge b-ok">معتمدة</span>'
          : '<span class="badge b-wait">مسودة</span>';
        div.innerHTML = `
          <div><strong>${p.student_name}</strong> (${p.class_name || "-"}) — ${typeLbl} ${badge}</div>
          <div style="margin:4px 0;">${p.plan_text}</div>
          ${p.status !== "approved" ? `<button class="btn btn-ok btn-sm" data-plan="${p.id}">اعتماد الخطة</button>` : ""}
        `;
        box.appendChild(div);
      });
      box.querySelectorAll("[data-plan]").forEach((btn) => {
        btn.addEventListener("click", async () => {
          await fetch(`/api/omr/plans/${btn.dataset.plan}/approve`, {
            method: "POST",
            credentials: "same-origin",
          });
          loadPlans();
        });
      });
    } catch {
      box.textContent = "تعذر تحميل الخطط.";
    }
  }

  document.getElementById("btnCreate").addEventListener("click", async () => {
    const msg = document.getElementById("createMsg");
    const payload = {
      title: document.getElementById("title").value.trim() || "اختبار نافس",
      subject: document.getElementById("subject").value.trim(),
      grade_name: document.getElementById("grade").value.trim(),
      class_name: document.getElementById("className").value.trim(),
      answer_key: parsePairs(document.getElementById("answerKey").value),
      skills_map: parsePairs(document.getElementById("skillsMap").value),
    };
    const res = await fetch("/api/omr/exams", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      credentials: "same-origin",
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    if (!res.ok) {
      msg.style.color = "#dc2626";
      msg.textContent = data.error || "سجّل الدخول أولاً ثم أعد المحاولة.";
      return;
    }
    msg.style.color = "#16a34a";
    msg.textContent = "تم حفظ الاختبار بنجاح ✓";
    loadExams();
  });

  loadAll();
})();
