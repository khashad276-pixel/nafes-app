import { api, get, post, setCsrf, setSchool, state } from './api.js';
import { $, clear, field, h, modal, toast } from './ui.js';
import * as core from './pages_core.js';
import * as edu from './pages_edu.js';
import * as res from './pages_results.js';
import * as ops from './pages_ops.js';

window.addEventListener('error', e => {
  document.body.innerHTML = '<pre style="color:#b91c1c;background:#fef2f2;padding:20px;margin:16px;border-radius:8px;direction:ltr;text-align:left;white-space:pre-wrap;">Error: ' + e.message + '\nFile: ' + e.filename + ':' + e.lineno + '</pre>';
});
window.addEventListener('unhandledrejection', e => {
  document.body.innerHTML = '<pre style="color:#b91c1c;background:#fef2f2;padding:20px;margin:16px;border-radius:8px;direction:ltr;text-align:left;white-space:pre-wrap;">Promise Error: ' + (e.reason && e.reason.message ? e.reason.message : e.reason) + '</pre>';
});

const STAFF = ['naafes_admin', 'school_admin', 'coordinator', 'nafes_lead', 'admin', 'principal', 'teacher', 'counselor', 'student_counselor', 'counselor_primary', 'counselor_middle'];
const PRODUCT_CREDIT = 'جميع الحقوق محفوظة © أحمد علي موسى مكتلي';

const ROUTES = {
  home: { t: 'الرئيسية', i: '⌂', r: core.home },
  schools: { t: 'المدارس والتراخيص', i: '▦', r: core.schools, perm: 'platform.manage', sec: 'الإدارة' },
  ext_schools: { t: 'إدارة المدارس (سريع)', i: '▣', ext: '/s', perm: 'platform.manage', sec: 'الإدارة' },
  users: { t: 'المستخدمون', i: '☺', r: core.users, perm: 'users.manage', sec: 'الإدارة' },
  people: { t: 'الفصول والطلاب', i: '☰', r: core.people, any: ['students.manage', 'students.view'], sec: 'الإدارة' },
  team: { t: 'فريق نافس المدرسي', i: '★', r: core.team, perm: 'team.view', sec: 'الإدارة' },
  library: { t: 'مكتبتي الخاصة والمناهج', i: '▤', r: edu.library, perm: 'library.manage', sec: 'المحتوى والاختبارات' },
  questions: { t: 'بنك الأسئلة', i: '?', r: edu.questions, perm: 'questions.author', sec: 'المحتوى والاختبارات' },
  ext_paste: { t: 'لصق الأسئلة', i: '⎘', ext: '/p', perm: 'questions.author', sec: 'المحتوى والاختبارات' },
  exams: { t: 'الاختبارات', i: '✎', r: edu.exams, any: ['exams.subject', 'exams.general'], sec: 'المحتوى والاختبارات' },
  ext_omr: { t: 'الاختبارات (تظليل إلكتروني)', i: '◉', ext: '/b', any: ['exams.subject', 'exams.general'], sec: 'المحتوى والاختبارات' },
  results: { t: 'النتائج والاعتماد', i: '✔', r: res.results, any: ['results.approve_own', 'results.confirm', 'results.view_all', 'results.view_status'], sec: 'التحليل' },
  ext_report: { t: 'تحليل الفصل', i: '📊', ext: '/r', any: ['results.approve_own', 'results.confirm', 'results.view_all', 'results.view_status'], sec: 'التحليل' },
  ext_counselor: { t: 'لوحة الموجه الطلابي', i: '✉', ext: '/counselor', roles: ['naafes_admin', 'school_admin', 'coordinator', 'nafes_lead', 'admin', 'principal', 'counselor', 'student_counselor', 'counselor_primary', 'counselor_middle'], sec: 'التحليل' },
  parent: { t: 'أبنائي', i: '☺', r: res.parent, perm: 'parent.view_children', sec: 'التحليل' },
  audit: { t: 'سجل التدقيق', i: '☷', r: ops.audit, perm: 'audit.view', sec: 'النظام' },
  backups: { t: 'النسخ الاحتياطي', i: '⇩', r: ops.backups, perm: 'backup.manage', sec: 'النظام' },
  sync: { t: 'المزامنة والعمل دون إنترنت', i: '⇄', r: ops.sync, roles: STAFF, sec: 'النظام' },
  settings: { t: 'الإعدادات والحساب', i: '⚙', r: ops.settings, sec: 'النظام' },
};

const root = $('#root');
let shell = null;

const can = (route) => {
  const p = new Set(state.user.perms || []);
  if (route.perm) return p.has(route.perm);
  if (route.any) return route.any.some(x => p.has(x));
  if (route.roles) return route.roles.includes(state.user.role);
  return true;
};

async function boot() {
  let me;
  try {
    me = await get('/api/me');
  } catch (e) {
    return renderLogin(e.offline ? 'الخادم غير متاح حاليًا' : null);
  }
  if (!me.user) return renderLogin();
  state.user = me.user;
  state.school = me.school;
  setCsrf(me.csrf);
  if (me.user.must_change_password) return forcePasswordChange();
  renderShell();
}

function renderLogin(msg) {
  clear(root);
  const inviteToken = (document.body.dataset.inviteToken || '').trim();
  const u = h('input', { id: 'u', autocomplete: 'username', required: true });
  const p = h('input', { id: 'p', type: 'password', autocomplete: 'current-password', required: true });

  const box = h(
    'div',
    { class: 'login' },
    h('div', { class: 'ksa' }, 'المملكة العربية السعودية'),
    h('div', { class: 'plat' }, 'منصة نافس الذكية المدرسية'),
    inviteToken ? h('div', { class: 'ok', style: 'background:#ecfdf5;color:#065f46;padding:8px;border-radius:8px;margin-bottom:10px;font-size:13px;' }, 'لديك رابط دعوة جاهز — اضغط «تسجيل جديد» لإكمال حسابك.') : null,
    msg ? h('div', { class: 'err' }, msg) : null,
    h(
      'form',
      {
        onsubmit: async ev => {
          ev.preventDefault();
          try {
            const r = await post('/api/auth/login', { username: u.value.trim(), password: p.value });
            state.user = r.user;
            setCsrf(r.csrf);
            boot();
          } catch (e) {
            const m = box.querySelector('.msg');
            m.textContent = e.message;
            m.className = 'err msg';
          }
        }
      },
      field('اسم المستخدم', u),
      h('div', { style: 'height:10px' }),
      field('كلمة المرور', p),
      h('div', { class: 'msg' }),
      h('button', { class: 'btn', style: 'width:100%;margin-top:12px' }, 'تسجيل الدخول')
    ),
    h(
      'div',
      { style: 'display:flex;gap:8px;margin-top:12px;flex-wrap:wrap;' },
      h('button', { type: 'button', class: 'btn alt', style: 'flex:1;', onclick: () => registerDialog(inviteToken) }, 'تسجيل جديد'),
      h('button', { type: 'button', class: 'btn alt', style: 'flex:1;', onclick: () => forgotDialog() }, 'نسيت بياناتي')
    ),
    h('div', { style: 'margin-top:12px;text-align:center;' },
      h('a', { href: '#', onclick: ev => { ev.preventDefault(); resetDialog(); } }, 'لدي رمز استعادة مؤقت')
    ),
    h('p', { style: 'font-size:11.5px;color:#64748b;margin-top:16px;text-align:center;' }, PRODUCT_CREDIT)
  );
  root.append(box);
}

function registerDialog(prefillToken = '') {
  const tokenEl = h('input', { value: prefillToken, placeholder: 'أدخل رمز الدعوة إن وُجد (للمعلم / الموجه / المدير)' });
  const schoolEl = h('input', { placeholder: 'اسم المدرسة' });
  const nameEl = h('input', { placeholder: 'الاسم الكامل' });
  const infoEl = h('div', { style: 'font-size:12.5px;color:#475569;margin-top:8px;' }, 'إذا كان لديك رابط دعوة من مسؤول نافس والتدريب، سيتم التحقق من الرمز وتفعيل صلاحياتك مباشرة.');

  modal(
    'تسجيل جديد في منصة نافس',
    h('div', {}, field('رمز الدعوة (إن وُجد)', tokenEl), field('اسم المدرسة', schoolEl), field('الاسم الكامل', nameEl), infoEl),
    close => [
      h('button', {
        class: 'btn',
        onclick: async () => {
          const tok = tokenEl.value.trim();
          if (tok) {
            try {
              const resCheck = await get('/api/invites/' + encodeURIComponent(tok) + '/check');
              toast(`رمز الدعوة صالح (${resCheck.role}${resCheck.subject ? ' - ' + resCheck.subject : ''}). أكمل التفعيل مع مسؤول المدرسة.`);
              close();
            } catch (e) {
              toast(e.message, true);
            }
          } else {
            toast('تم إرسال طلبك. لتسجيل مدرسة جديدة تواصل مع مسؤول المنصة لتفعيل الحساب.');
            close();
          }
        }
      }, 'تحقق ومتابعة')
    ]
  );
}

function forgotDialog() {
  const schoolEl = h('input', { placeholder: 'اسم المدرسة (اختياري)' });
  const userEl = h('input', { placeholder: 'اسم المستخدم أو البريد الإلكتروني' });
  const phoneEl = h('input', { placeholder: 'رقم الجوال للتواصل (اختياري)' });
  const noteEl = h('input', { placeholder: 'ملاحظة إضافية (اختياري)' });

  modal(
    'نسيت بيانات الدخول',
    h('div', {}, field('اسم المدرسة', schoolEl), field('اسم المستخدم / البريد', userEl), field('رقم الجوال', phoneEl), field('ملاحظة', noteEl)),
    close => [
      h('button', {
        class: 'btn',
        onclick: async () => {
          try {
            const r = await post('/api/forgot-credentials', {
              school_name: schoolEl.value.trim(),
              username_or_email: userEl.value.trim(),
              phone: phoneEl.value.trim(),
              note: noteEl.value.trim(),
            });
            toast(r.message || 'تم إرسال طلب الاستعادة بنجاح');
            close();
          } catch (e) {
            toast(e.message, true);
          }
        }
      }, 'إرسال طلب الاستعادة')
    ]
  );
}

function resetDialog() {
  const t = h('input');
  const n = h('input', { type: 'password' });
  modal(
    'استعادة الحساب',
    h('div', {}, field('رمز الاستعادة', t), field('كلمة المرور الجديدة (8 أحرف على الأقل، حروف وأرقام)', n)),
    close => [
      h('button', {
        class: 'btn',
        onclick: async () => {
          try {
            await post('/api/auth/reset', { token: t.value.trim(), new_password: n.value });
            toast('تم تغيير كلمة المرور');
            close();
          } catch (e) {
            toast(e.message, true);
          }
        }
      }, 'تعيين')
    ]
  );
}

function forcePasswordChange() {
  clear(root);
  const o = h('input', { type: 'password' });
  const n = h('input', { type: 'password' });
  root.append(
    h(
      'div',
      { class: 'login' },
      h('h2', {}, 'يلزم تغيير كلمة المرور المؤقتة'),
      field('كلمة المرور الحالية', o),
      field('كلمة المرور الجديدة', n),
      h(
        'button',
        {
          class: 'btn',
          style: 'margin-top:12px',
          onclick: async () => {
            try {
              await post('/api/auth/change-password', { old_password: o.value, new_password: n.value });
              toast('تم');
              boot();
            } catch (e) {
              toast(e.message, true);
            }
          }
        },
        'حفظ'
      )
    )
  );
}

function renderShell() {
  clear(root);
  const u = state.user;
  const menuBtn = h('button', { class: 'menu-btn', 'aria-label': 'القائمة', onclick: () => side.classList.toggle('open') }, '☰');
  const nav = h('nav', { class: 'nav' });
  let sec = null;
  for (const [k, r] of Object.entries(ROUTES)) {
    if (!can(r)) continue;
    if (r.sec && r.sec !== sec) {
      sec = r.sec;
      nav.append(h('div', { class: 'sec' }, sec));
    }
    nav.append(
      h(
        'a',
        { href: r.ext ? r.ext : '#/' + k, 'data-r': k, onclick: () => side.classList.remove('open') },
        h('span', { class: 'ni' }, r.i),
        r.t
      )
    );
  }
  const schoolSel = h('select', {
    class: 'school-sel',
    onchange: ev => {
      setSchool(ev.target.value);
      loadIdentity().then(route);
    }
  });
  const userCard = h(
    'div',
    { class: 'ucard' },
    h('div', { class: 'av' }, (u.full_name || '؟').trim().charAt(0)),
    h('div', {}, h('small', {}, 'مرحبًا بك'), h('b', {}, u.full_name), h('em', {}, u.role_label))
  );
  const logout = h(
    'button',
    {
      class: 'logout',
      onclick: async () => {
        await post('/api/auth/logout');
        state.user = null;
        boot();
      }
    },
    h('span', {}, '⇦'),
    'تسجيل الخروج'
  );
  const side = h('aside', { class: 'side' }, userCard, u.role === 'naafes_admin' ? schoolSel : null, nav, logout);
  const eduEl = h('div', { class: 'hdr-edu' });
  const pill = h('div', { class: 'school-pill', hidden: true });
  const hdr = h(
    'header',
    { class: 'hdr' },
    h('div', { class: 'hdr-brand' }, menuBtn, h('div', { class: 'logo-mark' }), h('div', { class: 'wm' }, h('b', {}, 'نافس'), h('small', {}, 'NAFS'))),
    h('div', { class: 'hdr-title' }, h('div', { class: 'ksa' }, 'المملكة العربية السعودية'), h('h1', {}, 'منصة نافس الذكية المدرسية'), pill),
    eduEl
  );
  const main = h('main', { id: 'main' });
  const foot = h('footer', { class: 'foot' });
  shell = { main, hdr, eduEl, pill, schoolSel, foot };
  root.append(h('div', { class: 'app' }, hdr, side, main, foot));
  loadIdentity().then(() => { route(); });
  loadFooter();
}

async function loadIdentity() {
  const u = state.user;
  let sc = null;
  try {
    if (u.role === 'naafes_admin') {
      const list = await get('/api/schools');
      clear(shell.schoolSel);
      shell.schoolSel.append(h('option', { value: '' }, 'المنصة المركزية (كل المدارس)'));
      list.forEach(s => shell.schoolSel.append(h('option', { value: s.id, selected: s.id === state.schoolId }, s.name)));
      if (state.schoolId && !list.find(s => s.id === state.schoolId)) setSchool('');
      sc = list.find(s => s.id === state.schoolId) || null;
    } else if (u.school_id) {
      sc = await get('/api/schools/' + u.school_id);
    }
  } catch { /* الهوية اختيارية */ }
  state.school = sc;
  clear(shell.eduEl);
  shell.pill.hidden = !(sc && sc.name);
  shell.pill.textContent = sc && sc.name ? sc.name : '';
  if (sc) {
    if (sc.logo_path) shell.eduEl.append(h('img', { src: '/logos/' + encodeURIComponent(sc.logo_path), alt: '' }));
    if (sc.edu_admin) shell.eduEl.append(h('span', {}, sc.edu_admin));
  }
}

async function loadFooter() {
  clear(shell.foot);
  let st = null;
  try { st = await get('/api/sync/status'); } catch { /* غير متاح */ }
  const local = st && st.node_role === 'local';
  const syncTxt = !st
    ? 'مزامنة تلقائية عند الاتصال بالإنترنت'
    : local
      ? (st.pending ? `مزامنة تلقائية — ${st.pending} سجل بانتظار تأكيد الخادم` : 'مزامنة تلقائية — لا سجلات معلّقة')
      : 'مزامنة تلقائية عند الاتصال بالإنترنت';
  const item = (ic, t) => h('span', { class: 'fi' }, h('i', {}, ic), t);
  shell.foot.append(
    item('⛨', 'أمن وموثوق'),
    item('⌁', local ? 'نسخة محلية تعمل دون إنترنت' : 'يعمل بدون إنترنت'),
    item('⟳', syncTxt),
    item('◆', 'جودة عالية وذكاء متقدم'),
    h('span', { class: 'sp' }),
    h('span', { class: 'credit' }, PRODUCT_CREDIT)
  );
}

async function route() {
  if (!state.user || !shell) return;
  let k = (location.hash.replace(/^#\//, '') || 'home').split('?')[0];
  if (!ROUTES[k] || !ROUTES[k].r || !can(ROUTES[k])) k = 'home';
  [...document.querySelectorAll('.nav a')].forEach(a => a.classList.toggle('on', a.dataset.r === k));
  clear(shell.main);
  if (state.user.role === 'principal') {
    shell.main.append(
      h('div', { style: 'background:#eff6ff;color:#1e40af;border:1px solid #bfdbfe;padding:10px 14px;border-radius:10px;margin-bottom:12px;font-size:13px;' },
        'وضع مدير المدرسة: يمكنك الاطلاع على التقارير النهائية وطباعتها فقط.'
      )
    );
  }
  const ctx = {
    user: state.user,
    school: state.school,
    go: r => { location.hash = '#/' + r; },
    reload: route,
    refreshIdentity: () => loadIdentity()
  };
  try {
    await ROUTES[k].r(shell.main, ctx);
  } catch (e) {
    shell.main.append(h('div', { class: 'err' }, e.message));
  }
}

// --- منع تكرار الضغط على جميع أزرار الإرسال والحفظ في المنصة ---
document.addEventListener('submit', function (e) {
  const form = e.target;
  const btn = form.querySelector('button[type="submit"], button:not([type])');
  if (!btn) return;
  if (btn.dataset.busy === '1') {
    e.preventDefault();
    e.stopImmediatePropagation();
    return;
  }
  btn.dataset.busy = '1';
  btn.disabled = true;
  setTimeout(() => {
    btn.dataset.busy = '0';
    btn.disabled = false;
  }, 2500);
}, true);

document.addEventListener('click', function (e) {
  const btn = e.target.closest('button.btn');
  if (!btn || btn.type === 'submit' || btn.classList.contains('alt')) return;
  if (btn.dataset.busy === '1') {
    e.preventDefault();
    e.stopImmediatePropagation();
    return;
  }
  btn.dataset.busy = '1';
  btn.disabled = true;
  setTimeout(() => {
    btn.dataset.busy = '0';
    btn.disabled = false;
  }, 1500);
}, true);

window.addEventListener('hashchange', route);
window.addEventListener('nafes-unauth', () => { state.user = null; renderLogin('انتهت الجلسة، سجّل الدخول من جديد'); });
if ('serviceWorker' in navigator) navigator.serviceWorker.register('/sw.js').catch(() => {});
boot();
