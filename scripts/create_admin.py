"""إنشاء حساب مسؤول نافس والتدريب (أول مستخدم). الاستخدام:
   python3 scripts/create_admin.py --username admin [--name "الاسم"]   (تُطلب كلمة المرور بشكل تفاعلي)
"""
import argparse, getpass, os, sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from nafes.app import create_app
from nafes import auth, db as dbm


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--username", required=True)
    ap.add_argument("--name", default="مسؤول نافس والتدريب")
    ap.add_argument("--data", default=None)
    a = ap.parse_args()
    pw = os.environ.get("NAFES_ADMIN_PASSWORD") or getpass.getpass("كلمة المرور: ")
    app = create_app(data_dir=a.data)
    c = dbm.connect(app.config["DB_PATH"])
    try:
        auth.create_user(dbm.Repo(c, None), a.username, pw, a.name, "naafes_admin")
    except Exception as e:  # noqa: BLE001
        sys.exit(f"تعذر الإنشاء: {e}")
    print("تم إنشاء المسؤول:", a.username)


if __name__ == "__main__":
    main()
