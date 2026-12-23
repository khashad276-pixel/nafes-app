(function () {
  const tbody = document.getElementById("schoolsBody");
  const statusBar = document.getElementById("statusBar");

  function showMsg(text, isError) {
    statusBar.textContent = text;
    statusBar.className = "status-bar " + (isError ? "err" : "ok");
  }

  async function loadSchools() {
    try {
      const resp = await fetch("/api/admin/schools", { credentials: "same-origin" });
      const data = await resp.json();
      if (!resp.ok) {
        tbody.innerHTML = '<tr><td colspan="4" class="empty">يجب تسجيل الدخول بحساب مسؤول نافس لعرض المدارس.</td></tr>';
        showMsg(data.error || "غير مصرح بالوصول", true);
        return;
      }

      const schools = data.schools || [];
      if (!schools.length) {
        tbody.innerHTML = '<tr><td colspan="4" class="empty">لا توجد مدارس مسجلة حالياً في قاعدة البيانات.</td></tr>';
        return;
      }

      tbody.innerHTML = "";
      schools.forEach((s) => {
        const isEnabled = Boolean(s.service_enabled) && s.status === "active";
        const tr = document.createElement("tr");

        const tdName = document.createElement("td");
        tdName.textContent = s.name || "-";

        const tdAdmin = document.createElement("td");
        tdAdmin.textContent = s.edu_admin || "-";

        const tdStatus = document.createElement("td");
        const badge = document.createElement("span");
        badge.className = "badge " + (isEnabled ? "badge-active" : "badge-disabled");
        badge.textContent = isEnabled ? "مفعلة" : "موقوفة";
        tdStatus.appendChild(badge);

        const tdAction = document.createElement("td");
        const btn = document.createElement("button");
        btn.className = "btn " + (isEnabled ? "btn-disable" : "btn-enable");
        btn.textContent = isEnabled ? "تعطيل الخدمة" : "تفعيل الخدمة";
        btn.addEventListener("click", () => toggleSchool(s.id, !isEnabled, btn));
        tdAction.appendChild(btn);

        tr.appendChild(tdName);
        tr.appendChild(tdAdmin);
        tr.appendChild(tdStatus);
        tr.appendChild(tdAction);
        tbody.appendChild(tr);
      });
    } catch (err) {
      tbody.innerHTML = '<tr><td colspan="4" class="empty">تعذر الاتصال بالخادم.</td></tr>';
      showMsg("حدث خطأ أثناء تحميل المدارس", true);
    }
  }

  async function toggleSchool(schoolId, enable, btn) {
    btn.disabled = true;
    try {
      const resp = await fetch(`/api/admin/schools/${encodeURIComponent(schoolId)}/toggle-service`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "same-origin",
        body: JSON.stringify({ enabled: enable }),
      });
      const data = await resp.json();
      if (!resp.ok) {
        showMsg(data.error || "تعذر تحديث حالة المدرسة", true);
        btn.disabled = false;
        return;
      }
      showMsg(enable ? "تم تفعيل الخدمة للمدرسة بنجاح." : "تم تعطيل الخدمة للمدرسة بنجاح.", false);
      await loadSchools();
    } catch (err) {
      showMsg("فشل الاتصال بالخادم أثناء التحديث", true);
      btn.disabled = false;
    }
  }

  loadSchools();
})();
