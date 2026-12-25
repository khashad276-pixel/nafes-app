document.addEventListener('DOMContentLoaded', () => {
  const copyBtn = document.getElementById('copyInviteBtn');
  if (copyBtn) {
    copyBtn.addEventListener('click', copyInvite);
  }
  loadSchools();
});

async function loadSchools() {
  const tbody = document.getElementById('schoolsBody');
  try {
    const res = await fetch('/api/admin/schools');
    const data = await res.json();
    if (!res.ok) {
      tbody.innerHTML = `<tr><td colspan="4" style="color:#dc2626;">${data.error || 'تعذر تحميل المدارس'}</td></tr>`;
      return;
    }
    const schools = data.schools || [];
    if (!schools.length) {
      tbody.innerHTML = '<tr><td colspan="4" style="text-align:center;">لا توجد مدارس مسجلة.</td></tr>';
      return;
    }
    tbody.innerHTML = '';
    schools.forEach(s => {
      const enabled = Number(s.service_enabled) !== 0 && s.service_enabled !== false;
      const sid = s.id || s.school_id;
      const name = s.name || s.school_name || sid;
      const edu = s.edu_office || s.education_office || s.department || '—';

      const tr = document.createElement('tr');
      tr.innerHTML = `
        <td>${name}</td>
        <td>${edu}</td>
        <td><span class="badge ${enabled ? 'on' : 'off'}">${enabled ? 'مفعلة' : 'موقوفة'}</span></td>
        <td>
          <div class="actions">
            <button type="button" class="${enabled ? 'btn-red' : 'btn-green'} toggle-btn">
              ${enabled ? 'تعطيل الخدمة' : 'تفعيل الخدمة'}
            </button>
            <button type="button" class="btn-blue invite-btn">
              رابط مسؤول نافس
            </button>
          </div>
        </td>
      `;

      tr.querySelector('.toggle-btn').addEventListener('click', () => toggleService(sid, !enabled));
      tr.querySelector('.invite-btn').addEventListener('click', () => createCoordinatorInvite(sid, name));
      tbody.appendChild(tr);
    });
  } catch (e) {
    tbody.innerHTML = '<tr><td colspan="4" style="color:#dc2626;">حدث خطأ أثناء الاتصال بالخادم.</td></tr>';
  }
}

async function toggleService(schoolId, enabled) {
  const res = await fetch(`/api/admin/schools/${encodeURIComponent(schoolId)}/toggle-service`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ enabled })
  });
  if (res.ok) loadSchools();
  else alert('تعذر تحديث حالة الخدمة');
}

async function createCoordinatorInvite(schoolId, schoolName) {
  try {
    const res = await fetch('/api/invites/create', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ school_id: schoolId, role: 'coordinator' })
    });
    const data = await res.json();
    if (!res.ok) {
      alert(data.error || 'تعذر إنشاء الرابط');
      return;
    }
    const fullUrl = window.location.origin + data.invite_url;
    document.getElementById('inviteTitle').textContent = `رابط تنصيب مسؤول نافس (${schoolName}):`;
    document.getElementById('inviteUrl').value = fullUrl;
    document.getElementById('inviteBox').style.display = 'block';
    document.getElementById('inviteBox').scrollIntoView({ behavior: 'smooth' });
  } catch (e) {
    alert('حدث خطأ أثناء إنشاء رابط الدعوة');
  }
}

function copyInvite() {
  const inp = document.getElementById('inviteUrl');
  inp.select();
  inp.setSelectionRange(0, 99999);
  navigator.clipboard.writeText(inp.value).then(() => alert('تم نسخ الرابط بنجاح!'));
}
