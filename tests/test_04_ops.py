"""النسخ الاحتياطي والاستعادة."""
import hashlib
import os
import shutil
import sqlite3
import zipfile

import pytest

from conftest import new_client
from nafes.app import create_app
from nafes.services import backup as bk


def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def test_backup_verify_restore_roundtrip(app, admin, tmp_path):
    sid = admin.post("/api/schools", json={"name": "م", "principal": {"username": "pr", "password": "Principal123", "full_name": "م"}}).get_json()["id"]
    pr = new_client(app); pr.login("pr", "Principal123")
    cid = pr.post("/api/classes", json={"grade": "الثالث الابتدائي", "name": "3/أ"}).get_json()["id"]
    pr.post("/api/users", json={"username": "p1", "password": "Passw0rd123", "full_name": "ولي", "role": "parent", "phone": "0500000000"})
    pr.post("/api/students/import", json={"class_id": cid, "csv": "أ\nب\nج"})
    # ملف مصدر وشعار فعليان في مجلد البيانات
    d = app.config["DATA_DIR"]
    os.makedirs(os.path.join(d, "sources", sid), exist_ok=True)
    open(os.path.join(d, "sources", sid, "x.pdf"), "wb").write(b"%PDF-fake-content")
    r = admin.post("/api/backups", json={"include_keys": False})
    assert r.status_code == 201 and r.get_json()["verified"] is True and "مفاتيح" in r.get_json()["warning"]
    name = r.get_json()["name"]
    assert any(b["name"] == name for b in admin.get("/api/backups").get_json())
    assert pr.get("/api/backups").status_code == 403                      # المدير لا يدير النسخ
    assert admin.post(f"/api/backups/{name}/verify").get_json()["ok"] is True
    assert admin.get(f"/api/backups/{name}/download").status_code == 200
    assert admin.get("/api/backups/..%2Fsecret.key/download").status_code in (400, 404)
    # تغيّر البيانات بعد النسخة
    pr.post("/api/students", json={"class_id": cid, "full_name": "طالب بعد النسخة"})
    bpath = os.path.join(bk.backups_dir(d), name)
    # استعادة إلى مجلد جديد
    tgt = str(tmp_path / "restored")
    res = bk.restore_backup(bpath, tgt)
    assert res["note"] and "مفاتيح" in res["note"]
    c = sqlite3.connect(os.path.join(tgt, "nafes.db"))
    assert c.execute("SELECT COUNT(*) FROM students WHERE deleted=0").fetchone()[0] == 3        # حالة وقت النسخة
    assert sha(os.path.join(tgt, "sources", sid, "x.pdf")) == sha(os.path.join(d, "sources", sid, "x.pdf"))
    # تشغيل التطبيق على النسخة المستعادة (مع نسخ المفاتيح المحفوظة منفصلة): الحقول المشفّرة تُفك
    for k in ("secret.key", "field.key"):
        shutil.copy(os.path.join(d, k), os.path.join(tgt, k))
    app2 = create_app(data_dir=tgt, testing=True)
    a2 = new_client(app2); assert a2.login("pr", "Principal123").status_code == 200
    users = a2.get("/api/users").get_json()
    assert next(u for u in users if u["username"] == "p1")["phone"] == "0500000000"
    # رفض الاستعادة فوق مجلد غير فارغ دون overwrite، ومعه تُنقل البيانات القديمة جانبًا
    with pytest.raises(ValueError):
        bk.restore_backup(bpath, tgt)
    res2 = bk.restore_backup(bpath, tgt, overwrite=True)
    assert os.path.isdir(res2["previous_data_moved_to"])


def test_corrupted_backup_is_rejected(app, admin, tmp_path):
    name = admin.post("/api/backups", json={}).get_json()["name"]
    p = os.path.join(bk.backups_dir(app.config["DATA_DIR"]), name)
    bad = str(tmp_path / "bad.zip")
    with zipfile.ZipFile(p) as zin, zipfile.ZipFile(bad, "w") as zout:
        for it in zin.infolist():
            data = zin.read(it.filename)
            if it.filename == "nafes.db":
                data = data[:-50] + b"\x00" * 50          # إفساد القاعدة
            zout.writestr(it, data)
    ok, info = bk.verify_backup(bad)
    assert not ok and info["problems"]
    with pytest.raises(ValueError):
        bk.restore_backup(bad, str(tmp_path / "t"))
    # الاحتفاظ: لا تتراكم النسخ بلا حدّ
    for _ in range(4):
        bk.create_backup(app.config["DATA_DIR"], app.config["DB_PATH"], keep=3)
    assert len(bk.list_backups(app.config["DATA_DIR"])) == 3
