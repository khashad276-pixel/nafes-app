"""تشغيل الخادم. NODE_ROLE=central (الخادم المركزي) أو local (النسخة المحلية دون إنترنت).
   python3 scripts/run_server.py [--host 127.0.0.1] [--port 8080] [--role central|local]
للإنتاج: gunicorn -w 2 -b 127.0.0.1:8080 "nafes.wsgi:app"  خلف وكيل عكسي HTTPS مع NAFES_SECURE_COOKIE=1
"""
import argparse, os, sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from nafes.app import create_app


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8080)
    ap.add_argument("--role", default=os.environ.get("NODE_ROLE", "central"), choices=["central", "local"])
    ap.add_argument("--data", default=None)
    a = ap.parse_args()
    app = create_app(data_dir=a.data, node_role=a.role)
    app.run(host=a.host, port=a.port, threaded=True)


if __name__ == "__main__":
    main()
