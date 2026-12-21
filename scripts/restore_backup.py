"""استعادة نسخة: python3 scripts/restore_backup.py FILE.zip --target DATA_DIR [--overwrite]
أوقف الخادم قبل الاستعادة. مع --overwrite تُنقل البيانات الحالية إلى مجلد جانبي ولا تُحذف."""
import argparse, os, sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from nafes.services import backup as bk

ap = argparse.ArgumentParser(); ap.add_argument("file"); ap.add_argument("--target", required=True); ap.add_argument("--overwrite", action="store_true")
a = ap.parse_args()
print(bk.restore_backup(a.file, a.target, overwrite=a.overwrite))
