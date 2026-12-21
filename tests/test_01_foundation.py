"""المرحلة 1: مدارس، مستخدمون، عزل، صلاحيات، تدقيق."""
from conftest import Client, new_client


def mk_school(admin, name, prefix):
    r = admin.post("/api/schools", json={"name": name, "principal": {
        "username": f"{prefix}_principal", "password": "Principal123", "full_name": f"مدير {name}"}})
    assert r.status_code == 201, r.get_json()
    return r.get_json()["id"]


def test_create_school_edit_identity_and_isolation(app, admin):
    s1 = mk_school(admin, "مدرسة اختبار أ", "a")
    s2 = mk_school(admin, "مدرسة اختبار ب", "b")
    # تعديل بيانات المدرسة
    r = admin.patch(f"/api/schools/{s1}", json={"name": "مدرسة أ المعدلة", "edu_admin": "إدارة تعليم اختبار"})
    assert r.status_code == 200
    assert admin.get(f"/api/schools/{s1}").get_json()["name"] == "مدرسة أ المعدلة"
    # مدير مدرسة أ لا يرى ولا يعدّل مدرسة ب
    pa = new_client(app)
    assert pa.login("a_principal", "Principal123").status_code == 200
    assert pa.get(f"/api/schools/{s2}").status_code == 403
    assert pa.patch(f"/api/schools/{s2}", json={"name": "اختراق"}).status_code == 403
    # المدير لا يستطيع تغيير الترخيص
    pa.patch(f"/api/schools/{s1}", json={"max_users": 9999, "plan": "gold"})
    sc = admin.get(f"/api/schools/{s1}").get_json()
    assert sc["max_users"] == 50 and sc["plan"] == "trial"
    # بيانات الفريق منفصلة
    ta = pa.get("/api/team").get_json()
    assert len(ta) == 5 and ta[0]["title"].startswith("مدير المدرسة – رئيس فريق نافس")
    assert all(m["member_name"] is None for m in ta), "لا تُخترع أسماء أعضاء"


def test_users_roles_and_teacher_scope(app, admin):
    s1 = mk_school(admin, "أ", "a")
    pa = new_client(app); pa.login("a_principal", "Principal123")
    for u in ("t1", "t2"):
        r = pa.post("/api/users", json={"username": u, "password": "Teacher1234", "full_name": u, "role": "teacher"})
        assert r.status_code == 201
    # المدير لا ينشئ مسؤول نافس أو مديرًا
    assert pa.post("/api/users", json={"username": "x", "password": "Teacher1234", "full_name": "x", "role": "naafes_admin"}).status_code == 403
    assert pa.post("/api/users", json={"username": "y", "password": "Teacher1234", "full_name": "y", "role": "principal"}).status_code == 403
    # كلمة مرور ضعيفة
    assert pa.post("/api/users", json={"username": "w", "password": "123", "full_name": "w", "role": "teacher"}).status_code == 400
    # فصول وطلاب وإسناد
    c3 = pa.post("/api/classes", json={"grade": "الثالث الابتدائي", "name": "3/أ"}).get_json()["id"]
    c6 = pa.post("/api/classes", json={"grade": "السادس الابتدائي", "name": "6/أ"}).get_json()["id"]
    assert pa.post("/api/classes", json={"grade": "الأول الثانوي", "name": "x"}).status_code == 400
    pa.post("/api/students", json={"class_id": c3, "full_name": "طالب ثالث"})
    pa.post("/api/students", json={"class_id": c6, "full_name": "طالب سادس"})
    users = {u["username"]: u["id"] for u in pa.get("/api/users").get_json()}
    assert pa.post("/api/assignments", json={"teacher_id": users["t1"], "class_id": c3, "subject": "الرياضيات"}).status_code == 201
    # مادة غير ضمن توزيع الصف (علوم للثالث الابتدائي)
    assert pa.post("/api/assignments", json={"teacher_id": users["t1"], "class_id": c3, "subject": "العلوم"}).status_code == 400
    pa.post("/api/assignments", json={"teacher_id": users["t2"], "class_id": c6, "subject": "العلوم"})
    t1 = new_client(app); t1.login("t1", "Teacher1234")
    t2 = new_client(app); t2.login("t2", "Teacher1234")
    n1 = [s["full_name"] for s in t1.get("/api/students").get_json()]
    n2 = [s["full_name"] for s in t2.get("/api/students").get_json()]
    assert n1 == ["طالب ثالث"] and n2 == ["طالب سادس"]
    # المعلم لا يدير المستخدمين
    assert t1.post("/api/users", json={"username": "z", "password": "Teacher1234", "full_name": "z", "role": "teacher"}).status_code == 403
    assert t1.get("/api/users").status_code == 403


def test_cross_school_data_isolation(app, admin):
    s1 = mk_school(admin, "أ", "a"); s2 = mk_school(admin, "ب", "b")
    pa = new_client(app); pa.login("a_principal", "Principal123")
    pb = new_client(app); pb.login("b_principal", "Principal123")
    ca = pa.post("/api/classes", json={"grade": "الثالث الابتدائي", "name": "3/أ"}).get_json()["id"]
    pa.post("/api/students", json={"class_id": ca, "full_name": "طالب مدرسة أ"})
    assert pb.get("/api/students").get_json() == []
    assert pb.get("/api/classes").get_json() == []
    # مدير ب لا يستطيع إضافة طالب إلى فصل مدرسة أ
    assert pb.post("/api/students", json={"class_id": ca, "full_name": "تسلل"}).status_code == 400
    # مدير مدرسة ب لا يستطيع تعديل مستخدم مدرسة أ
    uid = pa.post("/api/users", json={"username": "ta", "password": "Teacher1234", "full_name": "ta", "role": "teacher"}).get_json()["id"]
    assert pb.patch(f"/api/users/{uid}", json={"full_name": "اختراق"}).status_code == 404
    assert pb.post(f"/api/users/{uid}/reset-token").status_code == 404
    # التدقيق معزول
    assert all(a["school_id"] == s2 for a in pb.get("/api/audit").get_json())


def test_login_lockout_csrf_and_reset(app, admin):
    mk_school(admin, "أ", "a")
    c = new_client(app)
    for _ in range(5):
        assert c.login("a_principal", "خطأ").status_code == 401
    assert c.login("a_principal", "Principal123").status_code == 401  # مقفل
    # CSRF: طلب كتابة بلا رمز يُرفض
    raw = app.test_client()
    raw.post("/api/auth/login", json={"username": "admin", "password": "Admin12345"})
    assert raw.post("/api/schools", json={"name": "x"}).status_code == 403
    # استعادة الحساب برمز
    tok = admin.post("/api/users/" + admin.get("/api/me").get_json()["user"]["id"] + "/reset-token").get_json()["token"]
    c2 = new_client(app)
    assert c2.c.post("/api/auth/reset", json={"token": tok, "new_password": "NewPass12345"}).status_code == 200
    assert c2.c.post("/api/auth/reset", json={"token": tok, "new_password": "Another12345"}).status_code == 400  # استخدام واحد
    assert new_client(app).login("admin", "NewPass12345").status_code == 200


def test_license_limit_and_suspend(app, admin):
    r = admin.post("/api/schools", json={"name": "صغيرة", "max_users": 2, "principal": {"username": "p", "password": "Principal123", "full_name": "م"}})
    sid = r.get_json()["id"]
    p = new_client(app); p.login("p", "Principal123")
    assert p.post("/api/users", json={"username": "t", "password": "Teacher1234", "full_name": "t", "role": "teacher"}).status_code == 201
    assert p.post("/api/users", json={"username": "t2", "password": "Teacher1234", "full_name": "t", "role": "teacher"}).status_code == 400
    admin.patch(f"/api/schools/{sid}", json={"status": "suspended"})
    assert p.get("/api/students").status_code == 401  # الجلسة أُبطلت
    assert new_client(app).login("p", "Principal123").status_code == 401
