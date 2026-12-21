"""المرحلة 5: Local-First والمزامنة: عقدة محلية مستقلة + خادم مركزي، تعارضات، استئناف، عزل، ملفات."""
import io
import os

import pytest

from conftest import Client, make_admin, new_client
from helpers import make_book_pdf
from nafes.app import create_app
from nafes import db as dbm
from nafes.services import sync as sy

G3 = "الثالث الابتدائي"


class FakeTransport:
    """ينقل طلبات المزامنة إلى تطبيق الخادم المركزي مباشرة (بدل HTTP) مع إمكانية قطع الاتصال."""

    def __init__(self, central, token, fail_after=None):
        self.c = central.test_client()
        self.token = token
        self.calls = 0
        self.fail_after = fail_after

    def request(self, method, path, payload=None, raw=None, headers=None):
        self.calls += 1
        if self.fail_after is not None and self.calls > self.fail_after:
            raise sy.SyncError("انقطع الاتصال (محاكاة)")
        h = {"X-Sync-Token": self.token, **(headers or {})}
        if raw is not None:
            r = self.c.open(path, method=method, data=raw, headers=h, content_type="application/octet-stream")
        else:
            r = self.c.open(path, method=method, json=payload, headers=h)
        return r.status_code, r.get_data()


@pytest.fixture(scope="session")
def book(tmp_path_factory):
    return make_book_pdf(str(tmp_path_factory.mktemp("book") / "book.pdf"), pages=4, per_page=8)


@pytest.fixture()
def duo(app, admin, tmp_path):
    sid = admin.post("/api/schools", json={"name": "مدرسة أ", "principal": {"username": "pr", "password": "Principal123", "full_name": "مدير"}}).get_json()["id"]
    pr = new_client(app); pr.login("pr", "Principal123")
    for u, role in (("t1", "teacher"), ("c1", "counselor_primary")):
        pr.post("/api/users", json={"username": u, "password": "Passw0rd123", "full_name": u, "role": role})
    uid = {u["username"]: u["id"] for u in pr.get("/api/users").get_json()}
    cid = pr.post("/api/classes", json={"grade": G3, "name": "3/أ"}).get_json()["id"]
    pr.post("/api/students/import", json={"class_id": cid, "csv": "طالب١\nطالب٢"})
    pr.post("/api/assignments", json={"teacher_id": uid["t1"], "class_id": cid, "subject": "الرياضيات"})
    token = admin.post("/api/sync/nodes", json={"school_id": sid, "label": "حاسوب المعلم"}).get_json()["token"]
    local = create_app(data_dir=str(tmp_path / "local"), node_role="local", testing=True)
    lc = dbm.connect(local.config["DB_PATH"])
    tr = FakeTransport(app, token)
    return dict(central=app, local=local, lc=lc, sid=sid, pr=pr, token=token, tr=tr, cid=cid, admin=admin, uid=uid)


def run_sync(d, tr=None):
    return sy.sync_once(d["lc"], tr or d["tr"], d["local"].config["DATA_DIR"], "local")


def counts(app, table, sid=None):
    c = dbm.connect(app.config["DB_PATH"])
    n = c.execute(f"SELECT COUNT(*) n FROM {table} WHERE deleted=0" + (" AND school_id=?" if sid else ""), (sid,) if sid else ()).fetchone()["n"]
    c.close()
    return n


def test_initial_pull_then_offline_work_then_push(duo, book):
    d = duo
    rep = run_sync(d)
    assert rep["pulled"] > 10 and rep["pushed"] == 0
    # العقدة المحلية تحوي المدرسة والمستخدمين والطلاب والمصفوفة، ويدخل المعلم محليًا بنفس كلمة المرور
    lt = Client(d["local"])
    assert lt.login("t1", "Passw0rd123").status_code == 200
    assert len(lt.get("/api/students").get_json()) == 2
    # عمل كامل دون إنترنت: مصدر + تصنيف + أسئلة + اختبار
    with open(book, "rb") as f:
        r = lt.post("/api/sources", data={"file": (io.BytesIO(f.read()), "b.pdf"), "title": "كتاب", "kind": "textbook", "grade": G3,
                                          "subject": "الرياضيات"}, content_type="multipart/form-data")
    assert r.status_code == 201
    src = r.get_json()["id"]
    unit = lt.post("/api/units", json={"grade": G3, "subject": "الرياضيات", "name": "و1"}).get_json()["id"]
    les = lt.post("/api/lessons", json={"unit_id": unit, "name": "د1", "page_from": 1, "page_to": 4, "source_id": src}).get_json()["id"]
    sk = lt.post("/api/skills", json={"lesson_id": les, "name": "م1"}).get_json()["id"]
    gen = lt.post("/api/questions/generate", json={"skill_id": sk, "source_id": src, "count": 6}).get_json()
    for qid in gen["ids"]:
        lt.post(f"/api/questions/{qid}/review", json={"decision": "approve"})
    eid = lt.post("/api/exams", json={"title": "اختبار محلي", "kind": "subject", "grade": G3, "subject": "الرياضيات",
                                      "parts": [{"subject": "الرياضيات", "count": 6}]}).get_json()["id"]
    pub = lt.post(f"/api/exams/{eid}/publish").get_json()
    assert pub["status"] == "pending_publish" and "المزامنة" in pub["note"]
    # الطالب لا يستطيع الإجابة على النسخة المحلية
    code = lt.get("/api/students").get_json()[0]["access_code"]
    assert Client(d["local"]).c.post(f"/api/public/exam/{pub['token']}/start", json={"code": code}).status_code == 503
    assert sy.pending_count(d["lc"]) > 20
    # مزامنة: الرفع إلى المركزي
    rep = run_sync(d)
    assert rep["pushed"] > 20 and rep["blobs_up"] == 1
    assert sy.pending_count(d["lc"]) == 0
    assert counts(d["central"], "questions") == 6 and counts(d["central"], "source_pages") == 4 and counts(d["central"], "sources") == 1
    pdfs = os.listdir(os.path.join(d["central"].config["DATA_DIR"], "sources", d["sid"]))
    assert len(pdfs) == 1 and pdfs[0].endswith(".pdf")
    # نشر الاختبار فعليًا على المركزي، ثم الطالب يجيب هناك
    cc = dbm.connect(d["central"].config["DB_PATH"])
    assert cc.execute("SELECT status FROM exams WHERE id=?", (eid,)).fetchone()["status"] == "published"
    stc = Client(d["central"]).c.post(f"/api/public/exam/{pub['token']}/start", json={"code": code})
    assert stc.status_code == 200
    qs = stc.get_json()
    bank = {q["id"]: q for q in lt.get("/api/questions").get_json()}
    ok = Client(d["central"]).c.post(f"/api/public/attempt/{qs['attempt_id']}/submit", json={"answers": {q["id"]: bank[q["id"]]["answer"] for q in qs["questions"]}})
    assert ok.status_code == 200
    # السحب إلى المحلي: النتائج والدفعة والاختبار «منشور»
    rep = run_sync(d)
    assert rep["pulled"] > 0 and rep["pushed"] == 0
    batches = lt.get("/api/batches").get_json()
    assert len(batches) == 1 and batches[0]["status"] == "review"
    assert lt.get(f"/api/exams/{eid}").get_json()["exam"]["status"] == "published"
    # اعتماد المعلم محليًا ثم رفعه
    assert lt.post(f"/api/batches/{batches[0]['id']}/approve").status_code == 200
    run_sync(d)
    assert cc.execute("SELECT status FROM result_batches WHERE id=?", (batches[0]["id"],)).fetchone()["status"] == "teacher_approved"
    # التكرار: مزامنة ثانية وثالثة لا تغير شيئًا ولا تكرر السجلات
    before = {t: counts(d["central"], t) for t in ("questions", "answers", "attempts", "students", "users")}
    r2, r3 = run_sync(d), run_sync(d)
    assert r2["pushed"] == 0 and r3["pushed"] == 0
    assert before == {t: counts(d["central"], t) for t in before}
    # البيانات المحلية محفوظة بعد الرفع
    assert counts(d["local"], "questions") == 6 and counts(d["local"], "source_pages") == 4
    # بيانات التطبيقين متطابقة بعد التقارب (نفس معرّفات الأسئلة)
    lq = {r["id"] for r in d["lc"].execute("SELECT id FROM questions")}
    cq = {r["id"] for r in cc.execute("SELECT id FROM questions")}
    assert lq == cq


def test_concurrent_edit_conflict_converges(duo):
    d = duo
    run_sync(d)
    lp = Client(d["local"]); assert lp.login("pr", "Principal123").status_code == 200
    # تعديل نفس الفصل على الطرفين دون مزامنة
    d["pr"].patch(f"/api/schools/{d['sid']}", json={"edu_admin": "قيمة المركزي"})
    lp.patch(f"/api/schools/{d['sid']}", json={"edu_admin": "قيمة المحلي"})
    run_sync(d); run_sync(d)
    cc = dbm.connect(d["central"].config["DB_PATH"])
    a = cc.execute("SELECT edu_admin, version FROM schools WHERE id=?", (d["sid"],)).fetchone()
    b = d["lc"].execute("SELECT edu_admin, version FROM schools WHERE id=?", (d["sid"],)).fetchone()
    assert a["edu_admin"] == b["edu_admin"] and a["version"] == b["version"]            # تقاربا
    assert a["edu_admin"] in ("قيمة المركزي", "قيمة المحلي")
    n_conf = cc.execute("SELECT COUNT(*) n FROM sync_conflicts").fetchone()["n"] + d["lc"].execute("SELECT COUNT(*) n FROM sync_conflicts").fetchone()["n"]
    assert n_conf >= 1                                                                    # الخاسر محفوظ للمراجعة


def test_interrupted_sync_resumes_without_duplicates(duo):
    d = duo
    run_sync(d)
    lp = Client(d["local"]); lp.login("pr", "Principal123")
    cid = lp.get("/api/classes").get_json()[0]["id"]
    lp.post("/api/students/import", json={"class_id": cid, "csv": "\n".join(f"طالب جديد {i}" for i in range(450))})
    total_local = counts(d["local"], "students")
    with pytest.raises(sy.SyncError):
        run_sync(d, FakeTransport(d["central"], d["token"], fail_after=1))          # ينجح الدفعة الأولى فقط ثم ينقطع
    pend = sy.pending_count(d["lc"])
    assert 0 < pend < 450, "لا يُعدّ المرفوع متزامنًا إلا بعد تأكيد الخادم، وما لم يُؤكَّد يبقى معلّقًا"
    run_sync(d)                                                                       # استئناف
    assert sy.pending_count(d["lc"]) == 0
    assert counts(d["central"], "students") == total_local == 452
    cc = dbm.connect(d["central"].config["DB_PATH"])
    assert cc.execute("SELECT COUNT(*) n, COUNT(DISTINCT id) u FROM students").fetchone()["n"] == 452
    assert cc.execute("SELECT COUNT(*) n, COUNT(DISTINCT access_code) u FROM students").fetchone()["u"] == 452


def test_school_isolation_in_sync(duo):
    d = duo
    sid_b = d["admin"].post("/api/schools", json={"name": "مدرسة ب", "principal": {"username": "prb", "password": "Principal123", "full_name": "مدير ب"}}).get_json()["id"]
    prb = new_client(d["central"]); prb.login("prb", "Principal123")
    cb = prb.post("/api/classes", json={"grade": G3, "name": "3/ب"}).get_json()["id"]
    prb.post("/api/students", json={"class_id": cb, "full_name": "سري من مدرسة ب"})
    run_sync(d)
    # العقدة المحلية لمدرسة أ لا تتلقى أي صف لمدرسة ب
    assert d["lc"].execute("SELECT COUNT(*) n FROM students WHERE school_id=?", (sid_b,)).fetchone()["n"] == 0
    assert d["lc"].execute("SELECT COUNT(*) n FROM schools WHERE id=?", (sid_b,)).fetchone()["n"] == 0
    assert d["lc"].execute("SELECT COUNT(*) n FROM users WHERE school_id=?", (sid_b,)).fetchone()["n"] == 0
    assert d["lc"].execute("SELECT COUNT(*) n FROM users WHERE role='naafes_admin'").fetchone()["n"] == 0
    # محاولة رفع صف لمدرسة ب برمز مدرسة أ مرفوضة
    forged = {"id": "f" * 32, "school_id": sid_b, "version": 1, "updated_at": dbm.now_iso(), "deleted": 0, "origin_node": "x",
              "class_id": cb, "full_name": "مزوّر", "access_code": "FORGED22", "student_no_enc": None, "active": 1}
    c = d["central"].test_client()
    r = c.post("/api/sync/push", json={"node_id": "x", "changes": [{"tbl": "students", "row": forged}]}, headers={"X-Sync-Token": d["token"]}).get_json()
    assert r["rejected"] and not r["acked"]
    assert counts(d["central"], "students", sid_b) == 1
    # رفع مسؤول منصة مرفوض، ورمز خاطئ مرفوض
    adm = {"id": "e" * 32, "school_id": d["sid"], "version": 1, "updated_at": dbm.now_iso(), "deleted": 0, "origin_node": "x", "username": "evil",
           "password_hash": "x", "full_name": "x", "role": "naafes_admin", "stage": None, "active": 1, "phone_enc": None, "must_change_password": 0}
    r = c.post("/api/sync/push", json={"node_id": "x", "changes": [{"tbl": "users", "row": adm}]}, headers={"X-Sync-Token": d["token"]}).get_json()
    assert r["rejected"]
    assert c.post("/api/sync/pull", json={"cursor": 0}, headers={"X-Sync-Token": "nsn_wrong"}).status_code == 401
    # الرمز الملغى يتوقف
    tid = d["admin"].get("/api/sync/nodes").get_json()[0]["id"]
    d["admin"].delete(f"/api/sync/nodes/{tid}")
    with pytest.raises(sy.SyncError):
        run_sync(d)
