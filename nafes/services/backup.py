"""النسخ الاحتياطي والاستعادة: قاعدة البيانات (نسخة متسقة) + ملفات المصادر والشعارات + بيان تحقق (manifest)."""
import hashlib
import json
import os
import shutil
import sqlite3
import tempfile
import zipfile
from datetime import datetime

from .. import db as dbm

KEEP_DEFAULT = 14


def _sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def backups_dir(data_dir):
    d = os.path.join(data_dir, "backups")
    os.makedirs(d, exist_ok=True)
    return d


def create_backup(data_dir, db_path, include_keys=False, keep=KEEP_DEFAULT):
    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
    out = os.path.join(backups_dir(data_dir), f"nafes-backup-{ts}.zip")
    n = 1
    while os.path.exists(out):
        n += 1
        out = os.path.join(backups_dir(data_dir), f"nafes-backup-{ts}-{n}.zip")
    with tempfile.TemporaryDirectory() as tmp:
        snap = os.path.join(tmp, "nafes.db")
        src = sqlite3.connect(db_path)
        dst = sqlite3.connect(snap)
        with dst:
            src.backup(dst)                                   # نسخة متسقة حتى أثناء الكتابة
        counts = {t: dst.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in dbm.SYNC_TABLES}
        node = dst.execute("SELECT v FROM node_meta WHERE k='node_id'").fetchone()
        src.close()
        dst.close()
        files = {}
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
            z.write(snap, "nafes.db")
            for sub in ("sources", "logos"):
                base = os.path.join(data_dir, sub)
                for root, _, names in os.walk(base):
                    for nme in names:
                        full = os.path.join(root, nme)
                        arc = os.path.join("files", os.path.relpath(full, data_dir))
                        z.write(full, arc)
                        files[arc] = _sha(full)
            if include_keys:
                for k in ("secret.key", "field.key"):
                    p = os.path.join(data_dir, k)
                    if os.path.exists(p):
                        z.write(p, os.path.join("keys", k))
            manifest = {"created": datetime.now().isoformat(timespec="seconds"), "node_id": node[0] if node else None,
                        "db_sha256": _sha(snap), "counts": counts, "files": files, "includes_keys": include_keys, "format": 1}
            z.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
    # الاحتفاظ بآخر N نسخ فقط
    allb = sorted(f for f in os.listdir(backups_dir(data_dir)) if f.startswith("nafes-backup-") and f.endswith(".zip"))
    for old in allb[:-keep]:
        os.remove(os.path.join(backups_dir(data_dir), old))
    return out


def list_backups(data_dir):
    d = backups_dir(data_dir)
    out = []
    for f in sorted(os.listdir(d), reverse=True):
        if f.startswith("nafes-backup-") and f.endswith(".zip"):
            out.append({"name": f, "size": os.path.getsize(os.path.join(d, f)),
                        "created": datetime.fromtimestamp(os.path.getmtime(os.path.join(d, f))).isoformat(timespec="seconds")})
    return out


def verify_backup(path):
    """يتحقق من سلامة الأرشيف والبيان وقاعدة البيانات. يعيد (ok, تفاصيل)."""
    problems = []
    try:
        with zipfile.ZipFile(path) as z:
            bad = z.testzip()
            if bad:
                problems.append(f"ملف تالف في الأرشيف: {bad}")
            manifest = json.loads(z.read("manifest.json"))
            with tempfile.TemporaryDirectory() as tmp:
                z.extract("nafes.db", tmp)
                dbp = os.path.join(tmp, "nafes.db")
                if _sha(dbp) != manifest["db_sha256"]:
                    problems.append("بصمة قاعدة البيانات لا تطابق البيان")
                c = sqlite3.connect(dbp)
                if c.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                    problems.append("فشل فحص سلامة قاعدة البيانات")
                for t, n in manifest["counts"].items():
                    if c.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] != n:
                        problems.append(f"عدد سجلات {t} لا يطابق البيان")
                c.close()
            for arc, sha in manifest["files"].items():
                if hashlib.sha256(z.read(arc)).hexdigest() != sha:
                    problems.append(f"بصمة الملف {arc} لا تطابق")
    except (zipfile.BadZipFile, KeyError, ValueError, sqlite3.DatabaseError) as e:
        problems.append(f"أرشيف غير صالح: {type(e).__name__}")
        return False, {"problems": problems}
    return not problems, {"problems": problems, "created": manifest["created"], "counts": manifest["counts"], "includes_keys": manifest["includes_keys"],
                          "files": len(manifest["files"])}


def restore_backup(path, target_dir, overwrite=False):
    """يستعيد النسخة إلى target_dir. إن كان غير فارغ يلزم overwrite وتُنقل البيانات الحالية إلى مجلد احتياطي جانبي."""
    ok, info = verify_backup(path)
    if not ok:
        raise ValueError("النسخة الاحتياطية غير سليمة: " + "; ".join(info["problems"]))
    target_dir = os.path.abspath(target_dir)
    aside = None
    if os.path.isdir(target_dir) and os.listdir(target_dir):
        if not overwrite:
            raise ValueError("مجلد الوجهة غير فارغ؛ استخدم overwrite لنقل البيانات الحالية جانبًا ثم الاستعادة")
        aside = f"{target_dir}.before-restore-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
        shutil.move(target_dir, aside)
    os.makedirs(target_dir, exist_ok=True)
    with zipfile.ZipFile(path) as z:
        z.extract("nafes.db", target_dir)
        for name in z.namelist():
            if name.startswith("files/"):
                rel = name[len("files/"):]
                dest = os.path.join(target_dir, rel)
                if not os.path.abspath(dest).startswith(target_dir + os.sep):
                    raise ValueError("مسار غير آمن داخل الأرشيف")
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                with open(dest, "wb") as f:
                    f.write(z.read(name))
            elif name.startswith("keys/"):
                dest = os.path.join(target_dir, os.path.basename(name))
                with open(dest, "wb") as f:
                    f.write(z.read(name))
                os.chmod(dest, 0o600)
    note = None
    if not info["includes_keys"] and not (os.path.exists(os.path.join(target_dir, "field.key"))):
        note = "النسخة لا تتضمن مفاتيح التشفير؛ انسخ secret.key وfield.key المحفوظين بشكل منفصل إلى مجلد البيانات وإلا تعذّر فك الحقول المشفّرة."
    return {"restored_to": target_dir, "previous_data_moved_to": aside, "note": note, "counts": info["counts"]}


def start_scheduler(data_dir, db_path, every_hours=24, include_keys=False):
    """نسخ احتياطي تلقائي دوري في خيط خلفي (لا يتضمن مفاتيح التشفير افتراضيًا). يعيد الخيط."""
    import threading
    import time

    def loop():
        while True:
            try:
                items = list_backups(data_dir)
                last = max((os.path.getmtime(os.path.join(backups_dir(data_dir), b["name"])) for b in items), default=0)
                if time.time() - last >= every_hours * 3600:
                    create_backup(data_dir, db_path, include_keys=include_keys)
            except Exception:  # noqa: BLE001 - لا يجب أن يوقف الخادم
                pass
            time.sleep(1800)

    t = threading.Thread(target=loop, name="nafes-auto-backup", daemon=True)
    t.start()
    return t
