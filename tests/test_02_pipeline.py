"""المراحل 3 و4: مكتبة المناهج → أسئلة → اختبار → تصحيح → اعتماد → خطط علاجية → قياس الأثر."""
import io
import json

import pytest

from conftest import new_client
from helpers import make_book_pdf
from nafes.services.textutil import contains_excerpt

G3 = "الثالث الابتدائي"


@pytest.fixture(scope="session")
def book(tmp_path_factory):
    return make_book_pdf(str(tmp_path_factory.mktemp("book") / "book.pdf"), pages=8, per_page=8)


@pytest.fixture()
def world(app, admin, book):
    """مدرسة كاملة: مدير، معلمان، موجه ابتدائي، ولياً أمر، فصل وطلاب، كتاب مستورد وأسئلة معتمدة."""
    sid = admin.post("/api/schools", json={"name": "مدرسة اختبار", "principal": {"username": "pr", "password": "Principal123", "full_name": "مدير"}}).get_json()["id"]
    pr = new_client(app); pr.login("pr", "Principal123")
    for u, role in (("t1", "teacher"), ("t2", "teacher"), ("c1", "counselor_primary"), ("c2", "counselor_middle"), ("par1", "parent"), ("par2", "parent")):
        assert pr.post("/api/users", json={"username": u, "password": "Passw0rd123", "full_name": u, "role": role}).status_code == 201
    uid = {u["username"]: u["id"] for u in pr.get("/api/users").get_json()}
    cid = pr.post("/api/classes", json={"grade": G3, "name": "3/أ"}).get_json()["id"]
    names = ["طالب١", "طالب٢", "طالب٣", "طالب٤"]
    pr.post("/api/students/import", json={"class_id": cid, "csv": "\n".join(names)})
    studs = {s["full_name"]: s for s in pr.get("/api/students").get_json()}
    pr.post("/api/assignments", json={"teacher_id": uid["t1"], "class_id": cid, "subject": "الرياضيات"})
    pr.post("/api/parents/link", json={"parent_id": uid["par1"], "student_id": studs["طالب٢"]["id"]})
    pr.post("/api/parents/link", json={"parent_id": uid["par2"], "student_id": studs["طالب١"]["id"]})
    t1 = new_client(app); t1.login("t1", "Passw0rd123")
    with open(book, "rb") as f:
        r = t1.post("/api/sources", data={"file": (io.BytesIO(f.read()), "book.pdf"), "title": "كتاب الرياضيات التجريبي", "kind": "textbook",
                                           "grade": G3, "subject": "الرياضيات", "term": "الأول"}, content_type="multipart/form-data")
    assert r.status_code == 201, r.get_json()
    src = r.get_json()
    unit = t1.post("/api/units", json={"grade": G3, "subject": "الرياضيات", "term": "الأول", "name": "الوحدة الأولى"}).get_json()["id"]
    l1 = t1.post("/api/lessons", json={"unit_id": unit, "name": "الجمع", "page_from": 1, "page_to": 4, "source_id": src["id"]}).get_json()["id"]
    l2 = t1.post("/api/lessons", json={"unit_id": unit, "name": "الطرح", "page_from": 5, "page_to": 8, "source_id": src["id"]}).get_json()["id"]
    k1 = t1.post("/api/skills", json={"lesson_id": l1, "name": "جمع الأعداد"}).get_json()["id"]
    k2 = t1.post("/api/skills", json={"lesson_id": l2, "name": "طرح الأعداد"}).get_json()["id"]
    return dict(book_path=book, app=app, admin=admin, pr=pr, t1=t1, uid=uid, cid=cid, studs=studs, src=src, k1=k1, k2=k2, l1=l1, l2=l2, unit=unit, sid=sid)


def gen_and_approve(w, skill, **kw):
    r = w["t1"].post("/api/questions/generate", json={"skill_id": skill, "source_id": w["src"]["id"], "types": ["mcq"], **kw})
    assert r.status_code == 201, r.get_json()
    for qid in r.get_json()["ids"]:
        assert w["t1"].post(f"/api/questions/{qid}/review", json={"decision": "approve"}).status_code == 200
    return r.get_json()


def test_import_extracts_all_pages_and_reports(world):
    rep = world["src"]["report"]
    assert rep["complete"] and rep["pages_total"] == 8 and rep["pages_ok"] == 8 and rep["failed_pages"] == []
    pages = world["t1"].get(f"/api/sources/{world['src']['id']}/pages").get_json()
    assert [p["page_no"] for p in pages] == list(range(1, 9)) and all(p["status"] == "ok" for p in pages)
    # آخر صفحة فيها نص فعلاً (ليس الصفحات الأولى فقط)
    p8 = world["t1"].get(f"/api/sources/{world['src']['id']}/pages/8").get_json()
    assert "طرح" in p8["text"] and "الكتاب التجريبي" in p8["text"]
    # بحث
    hits = world["t1"].get("/api/library/search", query_string={"q": "كراسة التمارين"}).get_json()
    assert hits and all(h["page_no"] >= 5 for h in hits)
    # إعادة استيراد نفس الملف مرفوضة، والملف التالف يُرفض برسالة (لا خطأ 500)
    again = world["t1"].post("/api/sources", data={"file": (io.BytesIO(open(world["book_path"], "rb").read()), "dup.pdf"), "title": "نسخة أخرى", "kind": "textbook",
                                                   "grade": G3, "subject": "الرياضيات"}, content_type="multipart/form-data")
    assert again.status_code == 400 and "مضاف مسبقًا" in again.get_json()["error"]
    corrupt = world["t1"].post("/api/sources", data={"file": (io.BytesIO(b"not a pdf at all"), "bad.pdf"), "title": "تالف", "kind": "textbook",
                                                     "grade": G3, "subject": "الرياضيات"}, content_type="multipart/form-data")
    assert corrupt.status_code == 400 and "تعذرت قراءة" in corrupt.get_json()["error"]
    assert len(world["t1"].get("/api/sources").get_json()) == 1


def test_questions_always_carry_source_reference_and_no_invention(world):
    rep = gen_and_approve(world, world["k1"], count=10)
    assert rep["created"] == 10
    qs = world["t1"].get("/api/questions", query_string={"skill_id": world["k1"]}).get_json()
    pages = {p["page_no"]: world["t1"].get(f"/api/sources/{world['src']['id']}/pages/{p['page_no']}").get_json()["text"]
             for p in world["t1"].get(f"/api/sources/{world['src']['id']}/pages").get_json()}
    for q in qs:
        assert 1 <= q["page_no"] <= 4 and q["source_id"] == world["src"]["id"]          # ضمن صفحات الدرس
        assert contains_excerpt(pages[q["page_no"]], q["excerpt"])                        # المقتطف من الصفحة نفسها
        assert q["difficulty"] in ("easy", "medium", "hard") and q["status"] == "approved"
        if q["qtype"] == "mcq":
            assert q["answer"] in q["options"]
    # طلب عدد أكبر من المتاح: لا اختلاق
    big = world["t1"].post("/api/questions/generate", json={"skill_id": world["k1"], "source_id": world["src"]["id"], "count": 5000}).get_json()
    assert big["report"]["shortage"] and "لا يكفي" in big["message"] and big["created"] <= big["report"]["available"]
    # نسب الصعوبة يجب أن تساوي 100
    assert world["t1"].post("/api/questions/generate", json={"skill_id": world["k1"], "source_id": world["src"]["id"], "count": 5, "mix": {"easy": 50, "hard": 20}}).status_code == 400
    # سؤال يدوي بمقتطف غير موجود في الصفحة مرفوض
    bad = world["t1"].post("/api/questions", json={"skill_id": world["k1"], "source_id": world["src"]["id"], "page_no": 1, "excerpt": "نص مخترع لا وجود له في الكتاب إطلاقًا",
                                                  "qtype": "numeric", "stem": "٢+٢؟", "answer": "4", "difficulty": "easy"})
    assert bad.status_code == 400 and "المقتطف" in bad.get_json()["error"]
    # معلم آخر لا يرى بنك الأسئلة ولا يولّد على مادة غير مسندة
    t2 = new_client(world["app"]); t2.login("t2", "Passw0rd123")
    assert t2.get("/api/questions").get_json() == []
    assert t2.post("/api/questions/generate", json={"skill_id": world["k1"], "source_id": world["src"]["id"], "count": 3}).status_code == 403


def make_exam(w, count=6, **extra):
    gen_and_approve(w, w["k1"], count=None)
    gen_and_approve(w, w["k2"], count=None)
    r = w["t1"].post("/api/exams", json={"title": "اختبار قبلي", "kind": "subject", "grade": G3, "subject": "الرياضيات", "class_id": w["cid"],
                                         "parts": [{"subject": "الرياضيات", "skill_ids": [w["k1"]], "count": count},
                                                   {"subject": "الرياضيات", "skill_ids": [w["k2"]], "count": count}], **extra})
    assert r.status_code == 201, r.get_json()
    return r.get_json()["id"]


def take(w, token, code, answer_fn):
    c = new_client(w["app"])
    st = c.c.post(f"/api/public/exam/{token}/start", json={"code": code})
    assert st.status_code == 200, st.get_json()
    st = st.get_json()
    answers = {q["id"]: answer_fn(q) for q in st["questions"]}
    r = c.c.post(f"/api/public/attempt/{st['attempt_id']}/submit", json={"answers": answers})
    assert r.status_code == 200
    return r.get_json(), st


def test_exam_to_complete_approval_and_remediation_cycle(world):
    w = world
    eid = make_exam(w)
    prev = w["t1"].get(f"/api/exams/{eid}").get_json()
    assert len(prev["questions"]) == 12 and all("source_title" in q and q["source_version"] == 1 for q in prev["questions"])
    # لا يمكن للطالب الدخول قبل النشر
    pub = w["t1"].post(f"/api/exams/{eid}/publish").get_json()
    token = pub["token"]
    assert pub["status"] == "published"
    key = {q["id"]: q for q in prev["questions"]}
    studs = w["studs"]
    # رمز خاطئ
    assert new_client(w["app"]).c.post(f"/api/public/exam/{token}/start", json={"code": "ZZZZZZZZ"}).status_code == 403
    # طالب1: كله صحيح. طالب2: جمع صحيح وطرح خاطئ. طالب3: يترك كل شيء.
    take(w, token, studs["طالب١"]["access_code"], lambda q: key[q["id"]]["answer"])
    take(w, token, studs["طالب٢"]["access_code"], lambda q: key[q["id"]]["answer"] if key[q["id"]]["skill_id"] == w["k1"] else
         next(o for o in key[q["id"]]["options"] if o != key[q["id"]]["answer"]))
    take(w, token, studs["طالب٣"]["access_code"], lambda q: None)
    # لا تسليم ثانٍ
    assert new_client(w["app"]).c.post(f"/api/public/exam/{token}/start", json={"code": studs["طالب١"]["access_code"]}).status_code == 409

    # ---- النتائج لكل مادة مستقلة ودورة الاعتماد
    batches = w["t1"].get("/api/batches").get_json()
    assert len(batches) == 1 and batches[0]["status"] == "review"
    bid = batches[0]["id"]
    summ = w["t1"].get(f"/api/batches/{bid}").get_json()["summary"]
    byname = {s["name"]: s for s in summ["students"]}
    assert byname["طالب١"]["pct"] == 100 and byname["طالب١"]["grade"] == "ممتاز +"
    assert byname["طالب٢"]["pct"] == 50 and byname["طالب٢"]["grade"] == "مقبول"
    assert byname["طالب٣"]["pct"] == 0 and byname["طالب٣"]["grade"] == "ضعيف"
    assert byname["طالب٤"]["submitted"] is False and summ["submitted"] == 3

    # المدير لا يعتمد ولا يرى الدرجات قبل اكتمال الاعتماد
    pr = w["pr"]
    assert pr.post(f"/api/batches/{bid}/approve").status_code == 403
    assert pr.post(f"/api/batches/{bid}/confirm").status_code == 403
    pb = pr.get(f"/api/batches/{bid}").get_json()
    assert pb["status"] == "review" and "summary" not in pb
    # معلم آخر لا يرى الدفعة
    t2 = new_client(w["app"]); t2.login("t2", "Passw0rd123")
    assert t2.get("/api/batches").get_json() == [] and t2.post(f"/api/batches/{bid}/approve").status_code == 404
    # الموجه لا يؤكد قبل اعتماد المعلم، والموجه الخطأ لا يراها
    c1 = new_client(w["app"]); c1.login("c1", "Passw0rd123")
    c2 = new_client(w["app"]); c2.login("c2", "Passw0rd123")
    assert c1.post(f"/api/batches/{bid}/confirm").status_code == 400
    assert c1.get("/api/batches").get_json() == []
    # اعتماد المعلم
    assert w["t1"].post(f"/api/batches/{bid}/approve").status_code == 200
    assert c2.post(f"/api/batches/{bid}/confirm").status_code == 404        # موجه المرحلة المتوسطة
    # الإعادة للتصحيح: لا تُعدّ معتمدة
    assert c1.post(f"/api/batches/{bid}/return", json={}).status_code == 400
    assert c1.post(f"/api/batches/{bid}/return", json={"note": "راجع درجات الطالب٣"}).status_code == 200
    assert pr.get(f"/api/batches/{bid}").get_json()["status"] == "returned"
    assert c1.post(f"/api/batches/{bid}/confirm").status_code == 400
    assert w["admin"].get("/api/central/results", headers={"X-School-Id": w["sid"]}).get_json() == []
    # إعادة اعتماد ثم تأكيد
    assert w["t1"].post(f"/api/batches/{bid}/approve").status_code == 200
    # ولي الأمر لا يرى النتيجة قبل اكتمال الاعتماد
    par1 = new_client(w["app"]); par1.login("par1", "Passw0rd123")
    sid2 = studs["طالب٢"]["id"]
    assert par1.get(f"/api/students/{sid2}/profile").get_json()["timeline"] == []
    assert c1.post(f"/api/batches/{bid}/confirm").status_code == 200
    # الآن مكتمل: المدير والأب يريان، والمنصة الأم تعرضه
    assert pr.get(f"/api/batches/{bid}").get_json()["summary"]["submitted"] == 3
    prof = par1.get(f"/api/students/{sid2}/profile").get_json()
    assert prof["timeline"][0]["pct"] == 50 and prof["timeline"][0]["approval"] == "complete"
    sk = {s["skill"]: s for s in prof["subjects"]["الرياضيات"]["skills"]}
    assert sk["جمع الأعداد"]["level"] == "متقن" and sk["طرح الأعداد"]["level"] == "يحتاج إلى دعم"
    assert prof["subjects"]["الرياضيات"]["needs_support"] == ["طرح الأعداد"]
    assert len(prof["wrong_questions"]) == 6 and all(x["page_no"] >= 5 for x in prof["wrong_questions"])
    # ولي أمر آخر لا يرى أبناء غيره
    par2 = new_client(w["app"]); par2.login("par2", "Passw0rd123")
    assert par2.get(f"/api/students/{sid2}/profile").status_code == 404
    notes = par1.get("/api/notifications").get_json()
    assert any("نتيجة معتمدة" in n["text"] for n in notes)
    central = w["admin"].get("/api/central/results", headers={"X-School-Id": w["sid"]}).get_json()
    assert len(central) == 1 and central[0]["average"] == 50.0
    # سجل التدقيق لمسار الاعتماد
    trail = [a["action"] for a in w["t1"].get(f"/api/batches/{bid}/audit").get_json()]
    assert trail == ["teacher_approve", "counselor_return", "teacher_approve", "counselor_confirm"]

    # ---- الخطة العلاجية للطالب٢ (مهارة الطرح فقط)
    plans = w["t1"].get("/api/plans", query_string={"student_id": sid2}).get_json()
    assert len(plans) == 1 and plans[0]["skill"] == "طرح الأعداد" and set(plans[0]["shortage"] or {}) <= {"examples"}  # لا نقص في البعدي/المتابعة/التدريب
    plan = w["t1"].get(f"/api/plans/{plans[0]['id']}").get_json()
    assert all(5 <= p["page_no"] <= 8 for p in plan["explanation"]["passages"]) and plan["explanation"]["passages"]
    pre_ids = {q["id"] for q in prev["questions"]}
    qs_plan = {q["id"] for k in ("examples", "training", "check") for q in plan[k]}
    assert qs_plan and not (qs_plan & pre_ids)                            # أسئلة جديدة لا تنسخ القبلي
    assert len(plan["training"]) <= 5 and len(plan["check"]) <= 5
    # الطالب يفتح خطته برمزه فقط ولا يرى أسئلة القياس
    code2 = studs["طالب٢"]["access_code"]
    assert new_client(w["app"]).c.get(f"/api/public/plan/{plans[0]['id']}?code=BAD00000").status_code == 403
    pub_plan = new_client(w["app"]).c.get(f"/api/public/plan/{plans[0]['id']}?code={code2}").get_json()
    assert "post" not in pub_plan and "followup" not in pub_plan
    assert all("answer" not in q for q in pub_plan["training"]) and pub_plan["links"]["training"] and pub_plan["links"]["post"]
    # طالب آخر لا يستطيع دخول اختبار خطة غيره
    assert new_client(w["app"]).c.post(f"/api/public/exam/{pub_plan['links']['post']}/start", json={"code": studs["طالب١"]["access_code"]}).status_code == 403
    # تدريب بتغذية راجعة فورية
    tr_key = {q["id"]: q for q in plan["training"] + plan["check"]}
    fb, _ = take(w, pub_plan["links"]["training"], code2, lambda q: next(o for o in tr_key[q["id"]]["options"] if o != tr_key[q["id"]]["answer"]))
    assert fb["correct"] == 0 and fb["feedback"][0]["page_no"] >= 5 and "راجع" in fb["advice"]
    # بعدي: يجيب صح (نحصل على الإجابات من الخطة عبر بنك الأسئلة كمعلم)
    bank = {q["id"]: q for q in w["t1"].get("/api/questions", query_string={"skill_id": w["k2"]}).get_json()}
    post_qs = new_client(w["app"]).c.post(f"/api/public/exam/{pub_plan['links']['post']}/start", json={"code": code2}).get_json()
    sub = new_client(w["app"]).c.post(f"/api/public/attempt/{post_qs['attempt_id']}/submit",
                                      json={"answers": {q["id"]: bank[q["id"]]["answer"] for q in post_qs["questions"]}})
    assert sub.status_code == 200 and "feedback" not in sub.get_json()    # لا كشف نتيجة في البعدي
    plans = w["t1"].get("/api/plans", query_string={"student_id": sid2}).get_json()
    imp = plans[0]["impact"]
    assert imp["pre_pct"] == 0 and imp["post_pct"] == 100 and imp["improvement_points"] == 100 and "الانتقال" in imp["recommendation"]
    # متابعة مؤجلة: تراجع كبير → توصية بمراجعة
    ft = new_client(w["app"]).c.post(f"/api/public/exam/{pub_plan['links']['followup']}/start", json={"code": code2}).get_json()
    new_client(w["app"]).c.post(f"/api/public/attempt/{ft['attempt_id']}/submit", json={"answers": {}})
    imp = w["t1"].get("/api/plans", query_string={"student_id": sid2}).get_json()[0]["impact"]
    assert imp["followup_pct"] == 0 and imp["followup_change_points"] == -100 and "تراجعًا" in imp["recommendation"]
    assert w["t1"].get("/api/plans", query_string={"student_id": sid2}).get_json()[0]["status"] == "completed"


def test_late_submission_after_approval_revokes_approval(world):
    w = world
    eid = make_exam(w, count=3)
    token = w["t1"].post(f"/api/exams/{eid}/publish").get_json()["token"]
    prev = w["t1"].get(f"/api/exams/{eid}").get_json()
    key = {q["id"]: q for q in prev["questions"]}
    s = w["studs"]
    take(w, token, s["طالب١"]["access_code"], lambda q: key[q["id"]]["answer"])
    bid = w["t1"].get("/api/batches").get_json()[0]["id"]
    w["t1"].post(f"/api/batches/{bid}/approve")
    c1 = new_client(w["app"]); c1.login("c1", "Passw0rd123")
    assert c1.post(f"/api/batches/{bid}/confirm").status_code == 200
    take(w, token, s["طالب٤"]["access_code"], lambda q: key[q["id"]]["answer"])
    assert w["t1"].get(f"/api/batches/{bid}").get_json()["status"] == "review"      # أُلغي الاعتماد لتغيّر النتائج
    assert w["admin"].get("/api/central/results", headers={"X-School-Id": w["sid"]}).get_json() == []


def test_general_exam_permissions_and_separate_subject_results(world):
    w = world
    gen_and_approve(w, w["k1"], count=5)
    gen_and_approve(w, w["k2"], count=5)
    body = {"title": "اختبار عام", "kind": "general", "grade": G3, "parts": [{"subject": "الرياضيات", "skill_ids": [w["k1"], w["k2"]], "count": 6}]}
    # المعلم لا ينشئ اختبارًا عامًا
    assert w["t1"].post("/api/exams", json=body).status_code == 403
    # الموجه المختص بمرحلة أخرى لا ينشئه
    c2 = new_client(w["app"]); c2.login("c2", "Passw0rd123")
    assert c2.post("/api/exams", json=body).status_code == 403
    c1 = new_client(w["app"]); c1.login("c1", "Passw0rd123")
    # لا يتجاوز المتاح: 12 مطلوب ومتاح 10
    over = {**body, "parts": [{"subject": "الرياضيات", "skill_ids": [w["k1"], w["k2"]], "count": 12}]}
    r = c1.post("/api/exams", json=over)
    assert r.status_code == 409 and r.get_json()["needs_confirmation"] and r.get_json()["reports"][0]["shortage"]
    r = c1.post("/api/exams", json={**over, "allow_shortage": True})
    assert r.status_code == 201 and r.get_json()["questions"] == 10
    # المعلم لا يستطيع إنشاء اختبار لمادة غير مسندة (لغتي)
    assert w["t1"].post("/api/exams", json={"title": "x", "kind": "subject", "grade": G3, "subject": "لغتي", "parts": [{"count": 3}]}).status_code == 403
    # المدير لا ينشئ اختبارات
    assert w["pr"].post("/api/exams", json=body).status_code == 403


def test_unapproved_questions_never_reach_exams(world):
    w = world
    r = w["t1"].post("/api/questions/generate", json={"skill_id": w["k1"], "source_id": w["src"]["id"], "count": 5}).get_json()
    assert r["created"] == 5
    resp = w["t1"].post("/api/exams", json={"title": "x", "kind": "subject", "grade": G3, "subject": "الرياضيات", "parts": [{"subject": "الرياضيات", "count": 3}]})
    assert resp.status_code == 400 and "معتمدة" in resp.get_json()["error"]
    # سؤال مستخدم في اختبار لا يُعدَّل
    gen_and_approve(w, w["k1"], count=4)
    eid = w["t1"].post("/api/exams", json={"title": "x", "kind": "subject", "grade": G3, "subject": "الرياضيات", "parts": [{"subject": "الرياضيات", "count": 2}]}).get_json()["id"]
    qid = w["t1"].get(f"/api/exams/{eid}").get_json()["questions"][0]["id"]
    assert w["t1"].patch(f"/api/questions/{qid}", json={"stem": "تعديل"}).status_code == 400
    assert w["t1"].delete(f"/api/questions/{qid}").status_code == 400


def test_source_versioning_keeps_old_and_links_exams(world, tmp_path):
    w = world
    eid = make_exam(w, count=3)
    new_pdf = make_book_pdf(str(tmp_path / "v2.pdf"), pages=6, per_page=7)
    r = w["t1"].post("/api/sources", data={"file": (io.BytesIO(open(new_pdf, "rb").read()), "v2.pdf"), "title": "كتاب الرياضيات التجريبي", "kind": "textbook",
                                           "grade": G3, "subject": "الرياضيات", "supersedes": w["src"]["id"]}, content_type="multipart/form-data")
    assert r.status_code == 201
    srcs = {s["id"]: s for s in w["t1"].get("/api/sources").get_json()}
    assert srcs[w["src"]["id"]]["status"] == "superseded" and srcs[r.get_json()["id"]]["source_version"] == 2
    # النسخة القديمة محفوظة وصفحاتها متاحة، والاختبار القديم مرتبط بالنسخة 1
    assert len(w["t1"].get(f"/api/sources/{w['src']['id']}/pages").get_json()) == 8
    assert {q["source_version"] for q in w["t1"].get(f"/api/exams/{eid}").get_json()["questions"]} == {1}
    # لا أسئلة جديدة على نسخة مستبدلة
    assert w["t1"].post("/api/questions/generate", json={"skill_id": w["k1"], "source_id": w["src"]["id"], "count": 2}).status_code == 400
