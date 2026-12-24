(function () {
  const ROLE_AR = {
    teacher: "المعلم",
    counselor: "الموجه الطلابي",
    naafes_admin: "منسق نافس",
    principal: "مدير المدرسة",
    coordinator: "منسق / مسؤول نافس",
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
    await Promise.all([loadExams(), loadPlans(), loadPins()]);
  }

  async function loadExams() {
    const box = document.getElementById("examsList");
    if (!box) return;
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
        const demoBadge = ex.is_demo ? ' <span class="badge b-wait">تجريبي</span>' : "";
        const sentBadge = ex.sent_to_counselor ? ' <span class="badge b-ok">أُرسل للموجه</span>' : "";
        const examUrl = `${location.origin}/omr-exam/${ex.id}`;
        const repUrl = `${location.origin}/omr-report/${ex.id}?class_name=${encodeURIComponent(ex.class_name || "")}`;
        div.innerHTML = `
          <div><strong>${ex.title}</strong> ${badge}${demoBadge}${sentBadge}</div>
          <div>${ex.grade_name || "-"} | فصل: ${ex.class_name || "الكل"} | ${ex.subject || "-"} | المعرّف: <code>${ex.id}</code></div>
          <div style="margin-top:6px;display:flex;gap:6px;flex-wrap:wrap;">
            ${!isOk ? `<button class="btn btn-ok btn-sm" data-approve="${ex.id}">اعتماد الآن</button>` : ""}
            ${!ex.sent_to_counselor ? `<button class="btn btn-warn btn-sm" data-send-counselor="${ex.id}">إرسال للموجه</button>` : ""}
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

      box.querySelectorAll("[data-send-counselor]").forEach((btn) => {
        btn.addEventListener("click", async () => {
          const res = await fetch(`/api/omr/exams/${btn.dataset.sendCounselor}/send-to-counselor`, {
            method: "POST",
            credentials: "same-origin",
          });
          const d = await res.json();
          if (!res.ok) alert(d.error || "تعذر الإرسال للموجه");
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
    if (!box) return;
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

  async function loadPins() {
    const box = document.getElementById("pinsList");
    if (!box) return;
    try {
      const r = await fetch("/api/omr/pins", { credentials: "same-origin" });
      if (!r.ok) return;
      const data = await r.json();
      const list = data.students || [];
      box.innerHTML = list.length
        ? list
            .map(
              (s) =>
                `<div class="item"><strong>${s.student_name}</strong> (${s.class_name || "-"}) — الرمز: <strong>${s.pin}</strong></div>`
            )
            .join("")
        : "لا توجد رموز محفوظة بعد.";
    } catch {
      box.textContent = "تعذر تحميل الرموز.";
    }
  }

  const btnCreate = document.getElementById("btnCreate");
  if (btnCreate) {
    btnCreate.addEventListener("click", async () => {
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
  }

  const btnGenPins = document.getElementById("btnGenPins");
  if (btnGenPins) {
    btnGenPins.addEventListener("click", async () => {
      const msg = document.getElementById("pinGenMsg");
      const res = await fetch("/api/omr/pins/generate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "same-origin",
        body: JSON.stringify({
          grade_name: document.getElementById("pinGrade").value.trim(),
          class_name: document.getElementById("pinClass").value.trim(),
          names_text: document.getElementById("pinNames").value,
        }),
      });
      const data = await res.json();
      if (!res.ok) {
        msg.style.color = "#dc2626";
        msg.textContent = data.error || "تعذر توليد الرموز.";
        return;
      }
      msg.style.color = "#16a34a";
      msg.textContent = `تم توليد ${(data.created || []).length} رمز بنجاح ✓`;
      loadPins();
    });
  }

  const btnManual = document.getElementById("btnManualScore");
  if (btnManual) {
    btnManual.addEventListener("click", async () => {
      const msg = document.getElementById("manualMsg");
      const res = await fetch("/api/omr/manual-score", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "same-origin",
        body: JSON.stringify({
          exam_id: document.getElementById("manualExamId").value.trim(),
          pin: document.getElementById("manualPin").value.trim(),
          score: Number(document.getElementById("manualScore").value),
          total: Number(document.getElementById("manualTotal").value),
        }),
      });
      const data = await res.json();
      if (!res.ok) {
        msg.style.color = "#dc2626";
        msg.textContent = data.error || "تعذر حفظ الدرجة.";
        return;
      }
      msg.style.color = "#16a34a";
      msg.textContent = `تم حفظ درجة ${data.student_name}: ${data.score}/${data.total} (${data.percent}%) ✓`;
    });
  }

  const btnOpenReport = document.getElementById("btnOpenStudentReport");
  if (btnOpenReport) {
    btnOpenReport.addEventListener("click", () => {
      const examId = document.getElementById("reportExamId").value.trim() || "test1";
      const pin = (document.getElementById("reportPin").value || "").replace(/\D/g, "");
      if (pin.length !== 4) {
        alert("أدخل الرمز السري للطالب (4 أرقام)");
        return;
      }
      window.location.href = `/omr-student-report/${encodeURIComponent(examId)}/${encodeURIComponent(pin)}`;
    });
  }

  // --- روابط الدعوة برمز لمرة واحدة ---
  const btnGenInvite = document.getElementById("btnGenInvite");
  if (btnGenInvite) {
    btnGenInvite.addEventListener("click", async () => {
      const msg = document.getElementById("inviteMsg");
      const res = await fetch("/api/invites/create", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "same-origin",
        body: JSON.stringify({
          role: document.getElementById("inviteRole").value,
          subject: document.getElementById("inviteSubject").value.trim(),
        }),
      });
      const data = await res.json();
      if (!res.ok) {
        msg.style.color = "#dc2626";
        msg.textContent = data.error || "تعذر توليد رابط الدعوة.";
        return;
      }
      const fullUrl = `${location.origin}${data.invite_url}`;
      msg.style.color = "#16a34a";
      msg.innerHTML = `تم توليد الرابط (${ROLE_AR[data.role] || data.role}):<br><code>${fullUrl}</code>`;
      try {
        await navigator.clipboard.writeText(fullUrl);
      } catch {}
    });
  }

  // --- لوحة الموجه الطلابي (حصر الضعيف + خطابات أولياء الأمور والشكر) ---
  const btnLoadCounselor = document.getElementById("btnLoadCounselor");
  if (btnLoadCounselor) {
    btnLoadCounselor.addEventListener("click", async () => {
      const weakBox = document.getElementById("weakList");
      const topBox = document.getElementById("topList");
      weakBox.textContent = "جاري التحميل...";
      topBox.textContent = "جاري التحميل...";
      const res = await fetch("/api/counselor/overview", { credentials: "same-origin" });
      const data = await res.json();
      if (!res.ok) {
        weakBox.textContent = data.error || "غير مصرح بعرض هذه القائمة.";
        topBox.textContent = "";
        return;
      }
      const weak = data.weak_students || [];
      const top = data.top_students || [];
      weakBox.innerHTML = weak.length
        ? weak.map((s) => `<div class="item"><strong>${s.student_name}</strong> (${s.percent}%) — ${s.subject || ""} <button class="btn btn-warn btn-sm" data-pick-weak="${s.student_name}">إصدار خطاب</button></div>`).join("")
        : "لا يوجد طلاب أقل من 60% حالياً.";
      topBox.innerHTML = top.length
        ? top.map((s) => `<div class="item"><strong>${s.student_name}</strong> (${s.percent}%) — ${s.subject || ""} <button class="btn btn-ok btn-sm" data-pick-top="${s.student_name}">خطاب شكر</button></div>`).join("")
        : "لا يوجد طلاب متميزون حالياً.";

      weakBox.querySelectorAll("[data-pick-weak]").forEach((b) => {
        b.addEventListener("click", () => {
          document.getElementById("letterStudent").value = b.dataset.pickWeak;
          document.getElementById("letterType").value = "weak_skills";
          document.getElementById("letterBody").value = `المكرم ولي أمر الطالب / ${b.dataset.pickWeak} وفقه الله\nنود إحاطتكم بأن ابنكم بحاجة إلى دعم ومتابعة في المهارات الأساسية التي لم يتقنها في الاختبار الأخير، ونأمل التعاون معنا في تنفيذ الخطة العلاجية المرفقة.\nمع تحيات التوجيه الطلابي.`;
        });
      });

      topBox.querySelectorAll("[data-pick-top]").forEach((b) => {
        b.addEventListener("click", () => {
          document.getElementById("letterStudent").value = b.dataset.pickTop;
          document.getElementById("letterType").value = "appreciation";
          document.getElementById("letterBody").value = `المكرم ولي أمر الطالب المتميز / ${b.dataset.pickTop} وفقه الله\nتتقدم إدارة المدرسة والتوجيه الطلابي بخالص الشكر والتقدير لكم ولابنكم على تميزه وتفوقه المشرف في اختبار نافس، متمنين له دوام التوفيق والنجاح.`;
        });
      });
    });
  }

  const btnSaveLetter = document.getElementById("btnSaveLetter");
  if (btnSaveLetter) {
    btnSaveLetter.addEventListener("click", async () => {
      const msg = document.getElementById("letterMsg");
      const res = await fetch("/api/counselor/letters", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "same-origin",
        body: JSON.stringify({
          student_name: document.getElementById("letterStudent").value.trim(),
          letter_type: document.getElementById("letterType").value,
          body_text: document.getElementById("letterBody").value.trim(),
        }),
      });
      const data = await res.json();
      if (!res.ok) {
        msg.style.color = "#dc2626";
        msg.textContent = data.error || "تعذر حفظ الخطاب.";
        return;
      }
      msg.style.color = "#16a34a";
      msg.textContent = "تم حفظ الخطاب بنجاح ✓ — جاري فتح نافذة الطباعة...";
      setTimeout(() => window.print(), 400);
    });
  }

  // --- النموذج التجريبي القابل للحذف ---
  const btnDemoSeed = document.getElementById("btnDemoSeed");
  if (btnDemoSeed) {
    btnDemoSeed.addEventListener("click", async () => {
      const msg = document.getElementById("demoMsg");
      const res = await fetch("/api/demo/seed", { method: "POST", credentials: "same-origin" });
      const data = await res.json();
      if (!res.ok) {
        msg.style.color = "#dc2626";
        msg.textContent = data.error || "غير مصرح.";
        return;
      }
      msg.style.color = "#16a34a";
      msg.textContent = `تم إنشاء النموذج التجريبي (${data.students_count} طلاب) بنجاح ✓`;
      loadAll();
    });
  }

  const btnDemoClear = document.getElementById("btnDemoClear");
  if (btnDemoClear) {
    btnDemoClear.addEventListener("click", async () => {
      const msg = document.getElementById("demoMsg");
      const res = await fetch("/api/demo/clear", { method: "POST", credentials: "same-origin" });
      const data = await res.json();
      if (!res.ok) {
        msg.style.color = "#dc2626";
        msg.textContent = data.error || "غير مصرح.";
        return;
      }
      msg.style.color = "#16a34a";
      msg.textContent = data.message || "تم حذف النموذج التجريبي بالكامل ✓";
      loadAll();
    });
  }

  loadAll();
})();
