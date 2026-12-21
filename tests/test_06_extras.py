from conftest import new_client
from test_02_pipeline import world, book, gen_and_approve, G3  # noqa: F401


def test_qr_endpoint_requires_login_and_returns_svg(app, admin):
    anon = new_client(app)
    assert anon.get("/api/qr", query_string={"data": "https://x.sa/#/results"}).status_code == 401
    r = admin.get("/api/qr", query_string={"data": "https://x.sa/#/results"})
    assert r.status_code == 200 and b"<svg" in r.data
    assert admin.get("/api/qr", query_string={"data": "javascript:alert(1)"}).status_code == 400


def test_matrix_limited_by_role_and_dashboard_metrics_are_real(world):
    t1 = world["t1"]
    mat = t1.get("/api/matrix").get_json()
    assert {(m["grade"], m["subject"]) for m in mat} == {(G3, "الرياضيات")}   # المعلم يرى مادته المسندة فقط
    d = t1.get("/api/dashboard").get_json()
    assert d["avg_pct"] is None and d["pass_rate"] is None                   # لا أرقام قبل وجود نتائج معتمدة
