"""التقارير: PDF/HTML/PNG/Excel وقواعد الرؤية."""
import io

import pytest
from openpyxl import load_workbook

from conftest import new_client
from test_02_pipeline import G3, book, gen_and_approve, make_exam, take, world  # noqa: F401


def _complete_cycle(w):
    eid = make_exam(w, count=4)
    token = w["t1"].post(f"/api/exams/{eid}/publish").get_json()["token"]
    prev = w["t1"].get(f"/api/exams/{eid}").get_json()
    key = {q["id"]: q for q in prev["questions"]}
    s = w["studs"]
    take(w, token, s["طالب١"]["access_code"], lambda q: key[q["id"]]["answer"])
    take(w, token, s["طالب٢"]["access_code"], lambda q: key[q["id"]]["answer"] if key[q["id"]]["skill_id"] == w["k1"] else None)
    bid = w["t1"].get("/api/batches").get_json()[0]["id"]
    return bid


def test_reports_formats_visibility_and_identity(world):
    w = world
    bid = _complete_cycle(w)
    c1 = new_client(w["app"]); c1.login("c1", "Passw0rd123")
    pr = w["pr"]
    # قبل الاعتماد: المدير لا يحصل على التقرير؛ المعلم نعم
    assert pr.get(f"/api/reports/batch/{bid}.pdf").status_code == 403
    html = w["t1"].get(f"/api/reports/batch/{bid}.html")
    assert html.status_code == 200
    t = html.get_data(as_text=True)
    assert "المملكة العربية السعودية" in t and "منصة نافس الذكية المدرسية" in t and "مدرسة اختبار" in t
    assert "طالب١" in t and "ترتيب الطلاب" in t and "جمع الأعداد" in t
    w["t1"].post(f"/api/batches/{bid}/approve"); c1.post(f"/api/batches/{bid}/confirm")
    # PDF حقيقي بالعربية، وPNG، وExcel بتخطيط RTL
    pdf = pr.get(f"/api/reports/batch/{bid}.pdf")
    assert pdf.status_code == 200 and pdf.data[:5] == b"%PDF-" and len(pdf.data) > 3000
    png = w["t1"].get(f"/api/reports/batch/{bid}.png")
    assert png.status_code == 200 and png.data[:8] == b"\x89PNG\r\n\x1a\n"
    x = w["t1"].get(f"/api/reports/batch/{bid}.xlsx")
    wb = load_workbook(io.BytesIO(x.data))
    assert wb["النتائج"].sheet_view.rightToLeft and wb["النتائج"]["B2"].value in ("طالب١", "طالب٢")
    assert wb.sheetnames == ["النتائج", "المهارات", "معلومات"]
    # تقرير الطالب: كامل للمعلم، مبسّط لولي الأمر، وولي أمر آخر ممنوع
    sid2 = w["studs"]["طالب٢"]["id"]
    full = w["t1"].get(f"/api/reports/student/{sid2}.html").get_data(as_text=True)
    assert "الأسئلة الخاطئة وأنماط الأخطاء" in full
    par1 = new_client(w["app"]); par1.login("par1", "Passw0rd123")
    simple = par1.get(f"/api/reports/student/{sid2}.html").get_data(as_text=True)
    assert "الأسئلة الخاطئة" not in simple and "الأنشطة المنزلية" in simple
    assert par1.get(f"/api/reports/student/{sid2}.pdf").data[:5] == b"%PDF-"
    par2 = new_client(w["app"]); par2.login("par2", "Passw0rd123")
    assert par2.get(f"/api/reports/student/{sid2}.pdf").status_code == 404
    # معلم آخر لا يصل لتقارير غيره
    t2 = new_client(w["app"]); t2.login("t2", "Passw0rd123")
    assert t2.get(f"/api/reports/batch/{bid}.html").status_code == 404
    # أداء المعلمين: للمدير فقط وللمكتمل فقط
    rows = pr.get("/api/reports/teachers.html").get_data(as_text=True)
    assert "t1" in rows and "الرياضيات" in rows
    assert w["t1"].get("/api/reports/teachers.html").status_code == 403
    xl = load_workbook(io.BytesIO(pr.get("/api/reports/teachers.xlsx").data))
    assert xl.active["A2"].value == "t1"
    # خطة علاجية PDF وكشف الفريق
    plans = w["t1"].get("/api/plans", query_string={"student_id": sid2}).get_json()
    assert plans and w["t1"].get(f"/api/reports/plan/{plans[0]['id']}.pdf").data[:5] == b"%PDF-"
    assert pr.get(f"/api/reports/plan/{plans[0]['id']}.pdf").status_code == 404
    team = pr.get("/api/reports/team.html").get_data(as_text=True)
    assert "مدير المدرسة – رئيس فريق نافس والمنسق العام للفريق" in team and team.index("مدير المدرسة") < team.index("مسؤول نافس والتدريب")


def test_identity_is_customizable_and_has_no_default_school(app, admin):
    sid = admin.post("/api/schools", json={"name": "مدرسة النخبة", "edu_admin": "إدارة تعليم تجريبية", "contact": "0112345678",
                                          "officials": ["مدير المدرسة: ____", "الموجه: ____"],
                                          "principal": {"username": "p", "password": "Principal123", "full_name": "م"}}).get_json()["id"]
    p = new_client(app); p.login("p", "Principal123")
    h = p.get("/api/reports/team.html").get_data(as_text=True)
    assert "مدرسة النخبة" in h and "إدارة تعليم تجريبية" in h and "0112345678" in h and "الموجه: ____" in h
    # حذف الحقول الاختيارية يزيلها من التقارير
    p.patch(f"/api/schools/{sid}", json={"edu_admin": "", "contact": "", "officials": []})
    h2 = p.get("/api/reports/team.html").get_data(as_text=True)
    assert "إدارة تعليم تجريبية" not in h2 and "0112345678" not in h2 and "المملكة العربية السعودية" in h2
    # لا شعار السيفين والنخلة ولا صور افتراضية
    assert "<img" not in h2
