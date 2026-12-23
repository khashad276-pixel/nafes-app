"""مصنع تطبيق منصة نافس الذكية المدرسية."""
import os

from flask import Flask, g, jsonify, render_template, request, send_from_directory

from . import auth, db as dbm
from .security import Keys

BASE = os.path.dirname(os.path.abspath(__file__))


def create_app(data_dir=None, db_path=None, node_role="central", testing=False):
    app = Flask(__name__, static_folder=os.path.join(BASE, "static"), template_folder=os.path.join(BASE, "templates"))
    data_dir = os.path.abspath(data_dir or os.environ.get("NAFES_DATA", os.path.join(os.path.dirname(BASE), "data")))
    os.makedirs(data_dir, exist_ok=True)
    app.config.update(
        DATA_DIR=data_dir,
        DB_PATH=db_path or os.path.join(data_dir, "nafes.db"),
        NODE_ROLE=node_role,
        TESTING=testing,
        IMPORT_BACKGROUND=(not testing) and os.environ.get("NAFES_IMPORT_SYNC", "0") != "1",
        MAX_CONTENT_LENGTH=200 * 1024 * 1024,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("NAFES_SECURE_COOKIE", "0") == "1",
        JSON_AS_ASCII=False,
    )
    app.keys = Keys(data_dir)
    app.secret_key = app.keys.secret
    c = dbm.connect(app.config["DB_PATH"])
    dbm.init_db(c, seed_matrix=(node_role == "central"))
    c.close()
    if not testing and os.environ.get("NAFES_AUTO_BACKUP", "1") != "0":
        from .services import backup as _bk
        _bk.start_scheduler(data_dir, app.config["DB_PATH"], every_hours=int(os.environ.get("NAFES_BACKUP_HOURS", "24")))

    @app.before_request
    def _load():
        g.user = None
        auth.load_user()
        # التحقق من مفتاح تفعيل الخدمة للمدرسة (يُستثنى مسؤول المنصة ومسارات النظام الأساسية)
        if g.user and g.user.get("role") != "naafes_admin":
            school_id = g.user.get("school_id")
            path = request.path or ""
            exempt = (
                path.startswith("/static/")
                or path.startswith("/api/health")
                or path.startswith("/api/auth/")
                or path.startswith("/api/admin/schools")
            )
            if school_id and not exempt:
                con = g.get("con")
                created_con = False
                if con is None:
                    con = dbm.connect(app.config["DB_PATH"])
                    g.con = con
                    created_con = True
                if not dbm.is_school_service_enabled(con, school_id):
                    if path.startswith("/api/"):
                        return jsonify({"error": "الخدمة موقوفة مؤقتاً لهذه المدرسة. يرجى التواصل مع إدارة المنصة."}), 403
                    return (
                        "<!doctype html><html lang='ar' dir='rtl'><head><meta charset='utf-8'>"
                        "<title>الخدمة موقوفة</title></head>"
                        "<body style='font-family:sans-serif;text-align:center;padding:60px;'>"
                        "<h2>الخدمة موقوفة مؤقتاً لهذه المدرسة</h2>"
                        "<p>يرجى التواصل مع مسؤول منصة نافس لإعادة التفعيل.</p></body></html>",
                        403,
                    )

    @app.teardown_appcontext
    def _close(_exc):
        c_ = g.pop("con", None)
        if c_ is not None:
            c_.close()

    @app.after_request
    def _headers(resp):
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["X-Frame-Options"] = "DENY"
        resp.headers["Referrer-Policy"] = "same-origin"
        resp.headers["Content-Security-Policy"] = ("default-src 'self'; img-src 'self' data: blob:; "
                                                   "style-src 'self' 'unsafe-inline'; script-src 'self'; connect-src 'self'")
        return resp

    from .routes import core
    app.register_blueprint(core.bp)
    for modname in ("library", "exams", "analysis", "portals", "reports", "syncapi", "ops"):
        try:
            mod = __import__(f"nafes.routes.{modname}", fromlist=["bp"])
        except ModuleNotFoundError as e:
            if e.name != f"nafes.routes.{modname}":
                raise
            continue
        app.register_blueprint(mod.bp)

    @app.get("/")
    def index():
        return render_template("index.html")

    @app.get("/exam/<token>")
    def exam_page(token):
        return render_template("exam.html", token=token)

    @app.get("/logos/<name>")
    def logos(name):
        return send_from_directory(os.path.join(data_dir, "logos"), name)

    @app.get("/sw.js")
    def sw():
        r = send_from_directory(app.static_folder, "sw.js")
        r.headers["Service-Worker-Allowed"] = "/"
        r.headers["Cache-Control"] = "no-cache"
        return r

    @app.get("/api/health")
    def health():
        return jsonify({"ok": True, "node_role": app.config["NODE_ROLE"]})

    @app.get("/admin/schools")
    def admin_schools_page():
        return render_template("admin_schools.html")

    # --- مسارات إدارة المدارس ومفتاح تفعيل/تعطيل الخدمة (لمسؤول نافس فقط) ---
    @app.get("/api/admin/schools")
    def admin_list_schools():
        if not g.user or g.user.get("role") != "naafes_admin":
            return jsonify({"error": "غير مصرح"}), 403
        con = dbm.connect(app.config["DB_PATH"])
        try:
            return jsonify({"schools": dbm.list_schools(con, include_disabled=True)})
        finally:
            con.close()

    @app.post("/api/admin/schools/<school_id>/toggle-service")
    def admin_toggle_school_service(school_id):
        if not g.user or g.user.get("role") != "naafes_admin":
            return jsonify({"error": "غير مصرح"}), 403
        data = request.get_json(silent=True) or {}
        if "enabled" not in data:
            return jsonify({"error": "يجب تمرير الحقل enabled (true أو false)"}), 400
        con = dbm.connect(app.config["DB_PATH"])
        try:
            flag = dbm.set_school_service(con, school_id, bool(data["enabled"]))
            return jsonify({"ok": True, "school_id": school_id, "service_enabled": flag})
        except KeyError as e:
            return jsonify({"error": str(e)}), 404
        finally:
            con.close()

    @app.errorhandler(413)
    def too_big(_e):
        return jsonify({"error": "الملف أكبر من الحد المسموح"}), 413

    @app.errorhandler(404)
    def nf(_e):
        return jsonify({"error": "غير موجود"}), 404

    @app.errorhandler(500)
    def boom(_e):
        return jsonify({"error": "حدث خطأ في الخادم"}), 500

    from .routes.paste_import import paste_import_bp
    app.register_blueprint(paste_import_bp)

    # --- مسارات التظليل الإلكتروني (OMR) ---
    DEMO_ANSWER_KEY = {
        "1": "أ",
        "2": "ج",
        "3": "ب",
        "4": "د",
        "5": "أ",
    }

    @app.route("/omr-exam/<exam_id>")
    def view_omr_exam(exam_id):
        return render_template(
            "omr_exam.html",
            exam_id=exam_id,
            exam_title="اختبار نافس - التظليل الإلكتروني",
            pdf_url="/static/uploads/sample_exam.pdf",
            total_questions=len(DEMO_ANSWER_KEY),
        )

    @app.route("/api/omr-exam/submit", methods=["POST"])
    def submit_omr_exam():
        data = request.get_json(silent=True) or {}
        answers = data.get("answers", {})

        score = 0
        total = len(DEMO_ANSWER_KEY)
        for q_num, correct_opt in DEMO_ANSWER_KEY.items():
            if answers.get(str(q_num)) == correct_opt:
                score += 1

        return jsonify({"status": "ok", "score": score, "total": total})

    return app
