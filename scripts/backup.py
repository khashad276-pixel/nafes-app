"""إنشاء نسخة احتياطية: python3 scripts/backup.py [--keys] [--data DIR]"""
import argparse, os, sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from nafes.app import create_app
from nafes.services import backup as bk

ap = argparse.ArgumentParser(); ap.add_argument("--keys", action="store_true"); ap.add_argument("--data")
a = ap.parse_args()
app = create_app(data_dir=a.data)
p = bk.create_backup(app.config["DATA_DIR"], app.config["DB_PATH"], include_keys=a.keys)
ok, info = bk.verify_backup(p)
print(p, "سليمة" if ok else "بها مشاكل: " + str(info))
