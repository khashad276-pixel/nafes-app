"""مصنع تطبيق منصة نافس الذكية المدرسية - حقوق: أحمد علي موسى مكتلي."""
import json
import os
import random
import secrets

from flask import Flask, g, jsonify, redirect, render_template, request, send_from_directory

from . import auth, db as dbm, omr_store
from .security import Keys

BASE = os.path.dirname(os.path.abspath(__file__))
COPYRIGHT_NAME = "أحمد علي موسى مكتلي"


def create_app(data_dir=None, db_path=None, node_role="central", testing=False):
    app = Flask(__name__, static_folder=os.path.join(BASE, "static"), template_folder=os.path.join(BASE, "templates"))
    data_dir = os.path.abspath(data_dir or os.environ.get("NAFES_DATA", os.path.join(os.path.dirname(BASE), "data")))
    os.makedirs(data_dir, exist_ok=True)
    app.config.update(
        DATA_DIR=data_dir,
        DB_PATH=db_path or os.path.join(data_dir, "nafes.db"),
        TURSO_DATABASE_URL=os.environ.get("TURSO_DATABASE_URL", "").strip(),
        TURSO_AUTH_TOKEN=os.environ.get("TURSO_AUTH_TOKEN", "").strip(),
        NODE_ROLE=node_role,
        TESTING=testing,
        IMPORT_BACKGROUND=(not testing) and os.environ.get("NAFES_IMPORT_SYNC", "0") != "1",
        MAX_CONTENT_LENGTH=200 * 1024 * 1024,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("NAFES_SECURE_COOKIE", "0") == "1",
        JSON_AS_ASCII=False,
        COPYRIGHT_NAME=COPYRIGHT_NAME,
    )
    app.keys = Keys(data_dir)
    app.secret_key = app.keys.secret
    c = dbm.connect(app.config["DB_PATH"])
    dbm.init_db(c, seed_matrix=(node_role == "central"))
    omr_store.init_omr_tables(c)
    
    c.close()

    if not testing and os.environ.get("NAFES_AUTO_BACKUP", "1") != "0":
        from .services import backup as _bk
        _bk.start_scheduler(data_dir, app.config["DB_PATH"], every_hours=int(os.environ.get("NAFES_BACKUP_HOURS", "24")))

    @app.context_processor
    def _inject_globals():
        return {"copyright_name": COPYRIGHT_NAME}

    def _ensure_extended_tables(con):
        # جدول رموز الدعوة لمرة واحدة (للمعلم، الموجه، المدير)
        con.execute(
            """
            CREATE TABLE IF NOT EXISTS school_invite_tokens (
                token TEXT PRIMARY KEY,
                school_id TEXT NOT NULL,
                role TEXT NOT NULL,
                subject TEXT DEFAULT '',
                created_by TEXT DEFAULT '',
                used INTEGER DEFAULT 0,
                used_by TEXT DEFAULT '',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                used_at TIMESTAMP
            )
            """
        )
        # جدول طلبات "نسيت بياناتي"
        con.execute(
            """
            CREATE TABLE IF NOT EXISTS password_reset_requests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                school_name TEXT DEFAULT '',
                username_or_email TEXT NOT NULL,
                phone TEXT DEFAULT '',
                note TEXT DEFAULT '',
                status TEXT DEFAULT 'pending',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        # جدول ربط الاختبار بالمعلم/المادة/حالة الإرسال للموجه/النموذج التجريبي
        con.execute(
            """
            CREATE TABLE IF NOT EXISTS omr_exam_meta (
                exam_id TEXT PRIMARY KEY,
                school_id TEXT NOT NULL,
                teacher_id TEXT DEFAULT '',
                subject TEXT DEFAULT '',
                sent_to_counselor INTEGER DEFAULT 0,
                sent_at TIMESTAMP,
                is_demo INTEGER DEFAULT 0,
                attempt_no INTEGER DEFAULT 1
            )
            """
        )
        # جدول رموز الطلاب السرية (PIN من 4 أرقام)
        con.execute(
            """
            CREATE TABLE IF NOT EXISTS omr_student_pins (
                pin TEXT,
                school_id TEXT,
                student_name TEXT,
                grade_name TEXT,
                class_name TEXT,
                is_demo INTEGER DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (pin, school_id)
            )
            """
        )
        # جدول خطابات أولياء الأمور (المهارات الضعيفة + خطابات الشكر)
        con.execute(
            """
            CREATE TABLE IF NOT EXISTS counselor_letters (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                school_id TEXT NOT NULL,
                exam_id TEXT DEFAULT '',
                pin TEXT DEFAULT '',
                student_name TEXT NOT NULL,
                grade_name TEXT DEFAULT '',
                class_name TEXT DEFAULT '',
                subject TEXT DEFAULT '',
                letter_type TEXT NOT NULL,
                body_text TEXT NOT NULL,
                created_by TEXT DEFAULT '',
                is_demo INTEGER DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        con.commit()

    def _is_manager_role(role: str) -> bool:
        return role in ("naafes_admin", "school_admin", "coordinator", "nafes_lead", "admin")

    def _is_principal_readonly(role: str) -> bool:
        return role == "principal"

    def _is_counselor_role(role: str) -> bool:
        return role in ("counselor", "student_counselor")

    @app.before_request
    def _load():
        g.user = None
        auth.load_user()
        req_path = request.path or ""

        # السماح المباشر بجميع الملفات الثابتة وملف service worker دون أي اعتراض
        if req_path.startswith("/static/") or req_path == "/sw.js":
            return

        if g.user and g.user.get("role") != "naafes_admin":
            school_id = g.user.get("school_id")
            exempt = (
                req_path.startswith("/api/health")
                or req_path.startswith("/api/auth/")
                or req_path.startswith("/api/admin/schools")
                or req_path.startswith("/api/invites/accept")
                or req_path.startswith("/api/forgot-credentials")
            )
            if school_id and not exempt:
                con = g.get("con")
                if con is None:
                    con = dbm.connect(app.config["DB_PATH"])
                    g.con = con
                if not dbm.is_school_service_enabled(con, school_id):
                    if req_path.startswith("/api/"):
                        return jsonify({"error": "الخدمة موقوفة مؤقتاً لهذه المدرسة. يرجى التواصل مع إدارة المنصة."}), 403
                    return (
                        "<!doctype html><html lang='ar' dir='rtl'><head><meta charset='utf-8'>"
                        "<title>الخدمة موقوفة</title></head>"
                        "<body style='font-family:sans-serif;text-align:center;padding:60px;'>"
                        "<h2>الخدمة موقوفة مؤقتاً لهذه المدرسة</h2>"
                        "<p>يرجى التواصل مع مسؤول منصة نافس لإعادة التفعيل.</p>"
                        f"<p style='margin-top:24px;color:#64748b;font-size:13px;'>حقوق: {COPYRIGHT_NAME}</p></body></html>",
                        403,
                    )

        # حماية جميع مسارات الإدارة والتحليل واللصق والموجه (لا تفتح إلا بعد تسجيل الدخول)
        protected_prefixes = (
            "/b",
            "/r",
            "/p",
            "/counselor",
            "/admin/schools",
            "/paste-import",
            "/omr-report/",
            "/omr-student-report/",
        )
        if not g.user and (
            req_path == "/s"
            or req_path.startswith("/s/")
            or any(req_path.startswith(pfx) for pfx in protected_prefixes)
        ):
            return redirect("/")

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
        resp.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' data: blob:; "
            "style-src 'self' 'unsafe-inline'; script-src 'self'; connect-src 'self'"
        )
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

    @app.get("/invite/<token>")
    def invite_page(token):
        return render_template("index.html", invite_token=token)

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
        turso_ready = bool(app.config["TURSO_DATABASE_URL"] and app.config["TURSO_AUTH_TOKEN"])
        return jsonify({
            "ok": True,
            "node_role": app.config["NODE_ROLE"],
            "turso_configured": turso_ready,
            "copyright": COPYRIGHT_NAME,
        })

    # --- مسارات نسيت بياناتي ---
    @app.post("/api/forgot-credentials")
    def api_forgot_credentials():
        data = request.get_json(silent=True) or {}
        username_or_email = (data.get("username_or_email") or "").strip()
        if not username_or_email:
            return jsonify({"error": "اكتب اسم المستخدم أو البريد الإلكتروني"}), 400
        con = dbm.connect(app.config["DB_PATH"])
        try:
            _ensure_extended_tables(con)
            con.execute(
                """
                INSERT INTO password_reset_requests (school_name, username_or_email, phone, note)
                VALUES (?, ?, ?, ?)
                """,
                (
                    (data.get("school_name") or "").strip(),
                    username_or_email,
                    (data.get("phone") or "").strip(),
                    (data.get("note") or "").strip(),
                ),
            )
            con.commit()
            return jsonify({"ok": True, "message": "تم استلام طلبك بنجاح وسيتم التواصل معك من مسؤول المنصة أو المدرسة."})
        finally:
            con.close()

    # --- مسارات روابط الدعوة برمز لمرة واحدة (للمعلم، الموجه، المدير) ---
    @app.post("/api/invites/create")
    def api_create_invite():
        if not g.user:
            return jsonify({"error": "يجب تسجيل الدخول أولاً"}), 401
        if not _is_manager_role(str(g.user.get("role") or "")):
            return jsonify({"error": "توليد روابط الدعوة متاح لمسؤول نافس والمنسق فقط"}), 403
        data = request.get_json(silent=True) or {}
        target_role = (data.get("role") or "teacher").strip()
        if target_role not in ("teacher", "counselor", "principal", "coordinator"):
            return jsonify({"error": "نوع الدور غير صحيح"}), 400
        subject = (data.get("subject") or "").strip()
        school_id = g.user.get("school_id") or data.get("school_id") or "default"
        token = secrets.token_urlsafe(8)
        con = dbm.connect(app.config["DB_PATH"])
        try:
            _ensure_extended_tables(con)
            con.execute(
                """
                INSERT INTO school_invite_tokens (token, school_id, role, subject, created_by)
                VALUES (?, ?, ?, ?, ?)
                """,
                (token, school_id, target_role, subject, str(g.user.get("id") or "")),
            )
            con.commit()
            invite_url = f"/invite/{token}"
            return jsonify({
                "ok": True,
                "token": token,
                "role": target_role,
                "subject": subject,
                "school_id": school_id,
                "invite_url": invite_url,
            })
        finally:
            con.close()

    @app.get("/api/invites")
    def api_list_invites():
        if not g.user:
            return jsonify({"error": "يجب تسجيل الدخول أولاً"}), 401
        if not _is_manager_role(str(g.user.get("role") or "")):
            return jsonify({"error": "غير مصرح"}), 403
        school_id = g.user.get("school_id") or "default"
        con = dbm.connect(app.config["DB_PATH"])
        try:
            _ensure_extended_tables(con)
            rows = con.execute(
                """
                SELECT token, role, subject, used, used_by, created_at
                FROM school_invite_tokens
                WHERE school_id = ?
                ORDER BY created_at DESC LIMIT 100
                """,
                (school_id,),
            ).fetchall()
            return jsonify({"invites": [dict(r) for r in rows]})
        finally:
            con.close()

    @app.get("/api/invites/<token>/check")
    def api_check_invite(token):
        con = dbm.connect(app.config["DB_PATH"])
        try:
            _ensure_extended_tables(con)
            row = con.execute(
                "SELECT token, school_id, role, subject, used FROM school_invite_tokens WHERE token = ?",
                (token.strip(),),
            ).fetchone()
            if not row:
                return jsonify({"error": "رمز الدعوة غير صحيح"}), 404
            if int(row["used"] or 0) == 1:
                return jsonify({"error": "تم استخدام رمز الدعوة هذا مسبقاً"}), 403
            return jsonify({"ok": True, **dict(row)})
        finally:
            con.close()

    @app.get("/s")
    @app.get("/admin/schools")
    def admin_schools_page():
        return render_template("admin_schools.html")

    @app.get("/p")
    def short_paste_import():
        return redirect("/paste-import")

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

    # --- مسارات التظليل الإلكتروني (OMR) والاعتماد والتحليل الجماعي ---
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

    @app.post("/api/omr/exams")
    def api_create_omr_exam():
        if not g.user:
            return jsonify({"error": "يجب تسجيل الدخول أولاً"}), 401
        if _is_principal_readonly(str(g.user.get("role") or "")):
            return jsonify({"error": "حساب مدير المدرسة للاطلاع والطباعة فقط"}), 403
        data = request.get_json(silent=True) or {}
        school_id = g.user.get("school_id") or data.get("school_id") or "default"
        teacher_id = str(g.user.get("id") or "user")
        subject = (data.get("subject") or g.user.get("subject") or "").strip()
        con = dbm.connect(app.config["DB_PATH"])
        try:
            _ensure_extended_tables(con)
            res = omr_store.create_omr_exam(
                con,
                school_id=school_id,
                title=data.get("title") or "اختبار نافس",
                subject=subject,
                grade_name=data.get("grade_name") or "",
                class_name=data.get("class_name") or "",
                creator_id=teacher_id,
                creator_role=str(g.user.get("role") or "teacher"),
                images=data.get("images") or [],
                answer_key=data.get("answer_key") or DEMO_ANSWER_KEY,
                skills_map=data.get("skills_map") or {},
            )
            con.execute(
                """
                INSERT OR REPLACE INTO omr_exam_meta (exam_id, school_id, teacher_id, subject, is_demo, attempt_no)
                VALUES (?, ?, ?, ?, 0, ?)
                """,
                (res["id"], school_id, teacher_id, subject, int(data.get("attempt_no") or 1)),
            )
            con.commit()
            return jsonify({"ok": True, **res})
        finally:
            con.close()

    @app.post("/api/omr/exams/<exam_id>/send-to-counselor")
    def api_send_exam_to_counselor(exam_id):
        if not g.user:
            return jsonify({"error": "يجب تسجيل الدخول أولاً"}), 401
        if _is_principal_readonly(str(g.user.get("role") or "")):
            return jsonify({"error": "حساب مدير المدرسة للاطلاع والطباعة فقط"}), 403
        school_id = g.user.get("school_id") or "default"
        con = dbm.connect(app.config["DB_PATH"])
        try:
            _ensure_extended_tables(con)
            con.execute(
                """
                INSERT INTO omr_exam_meta (exam_id, school_id, teacher_id, sent_to_counselor, sent_at)
                VALUES (?, ?, ?, 1, CURRENT_TIMESTAMP)
                ON CONFLICT(exam_id) DO UPDATE SET sent_to_counselor = 1, sent_at = CURRENT_TIMESTAMP
                """,
                (exam_id, school_id, str(g.user.get("id") or "")),
            )
            con.commit()
            return jsonify({"ok": True, "exam_id": exam_id, "sent_to_counselor": True})
        finally:
            con.close()

    @app.post("/api/omr/exams/<exam_id>/approve")
    def api_approve_omr_exam(exam_id):
        if not g.user:
            return jsonify({"error": "يجب تسجيل الدخول أولاً"}), 401
        if _is_principal_readonly(str(g.user.get("role") or "")):
            return jsonify({"error": "حساب مدير المدرسة للاطلاع والطباعة فقط"}), 403
        school_id = g.user.get("school_id") or "default"
        con = dbm.connect(app.config["DB_PATH"])
        try:
            res = omr_store.approve_omr_exam(
                con,
                exam_id=exam_id,
                approver_id=str(g.user.get("id") or "user"),
                approver_role=str(g.user.get("role") or "teacher"),
                school_id=school_id,
            )
            return jsonify({"ok": True, **res})
        except KeyError as e:
            return jsonify({"error": str(e)}), 404
        except PermissionError as e:
            return jsonify({"error": str(e)}), 403
        finally:
            con.close()

    @app.route("/api/omr-exam/submit", methods=["POST"])
    def submit_omr_exam():
        data = request.get_json(silent=True) or {}
        answers = data.get("answers", {})
        exam_id = str(data.get("exam_id") or "test1")
        school_id = (g.user.get("school_id") if g.user else None) or data.get("school_id") or "default"

        con = dbm.connect(app.config["DB_PATH"])
        try:
            row = con.execute(
                "SELECT id FROM omr_exams WHERE id = ? AND school_id = ?",
                (exam_id, school_id),
            ).fetchone()
            if row:
                res = omr_store.save_submission_and_draft_plan(
                    con,
                    exam_id=exam_id,
                    school_id=school_id,
                    grade_name=str(data.get("grade_name") or ""),
                    class_name=str(data.get("class_name") or ""),
                    student_id=str(data.get("student_id") or data.get("student_name") or "guest"),
                    student_name=str(data.get("student_name") or "طالب"),
                    answers=answers,
                )
                return jsonify({"status": "ok", **res})
        finally:
            con.close()

        score = 0
        total = len(DEMO_ANSWER_KEY)
        for q_num, correct_opt in DEMO_ANSWER_KEY.items():
            if answers.get(str(q_num)) == correct_opt:
                score += 1
        return jsonify({"status": "ok", "score": score, "total": total})

    @app.get("/omr-report/<exam_id>")
    def view_omr_class_report(exam_id):
        class_name = request.args.get("class_name", "")
        grade_name = request.args.get("grade_name", "")
        subject = request.args.get("subject", "")
        return render_template(
            "omr_class_report.html",
            exam_id=exam_id,
            class_name=class_name,
            grade_name=grade_name,
            subject=subject,
            copyright_name=COPYRIGHT_NAME,
        )

    @app.get("/api/omr/class-report/<exam_id>")
    def api_omr_class_report(exam_id):
        class_name = (request.args.get("class_name") or "").strip()
        school_id = (g.user.get("school_id") if g.user else None) or request.args.get("school_id") or "default"

        con = dbm.connect(app.config["DB_PATH"])
        try:
            exam = con.execute(
                "SELECT * FROM omr_exams WHERE id = ? AND school_id = ?",
                (exam_id, school_id),
            ).fetchone()
            if not exam:
                return jsonify({
                    "title": "التحليل الجماعي للفصل (معاينة)",
                    "grade_name": "",
                    "class_name": class_name or "الكل",
                    "subject": "",
                    "skills": [],
                    "students": [],
                    "copyright": COPYRIGHT_NAME,
                })

            if class_name:
                rows = con.execute(
                    """
                    SELECT student_name, score, total, percent, skill_results_json
                    FROM omr_submissions
                    WHERE exam_id = ? AND school_id = ? AND class_name = ?
                    ORDER BY student_name ASC
                    """,
                    (exam_id, school_id, class_name),
                ).fetchall()
            else:
                rows = con.execute(
                    """
                    SELECT student_name, score, total, percent, skill_results_json
                    FROM omr_submissions
                    WHERE exam_id = ? AND school_id = ?
                    ORDER BY student_name ASC
                    """,
                    (exam_id, school_id),
                ).fetchall()

            agg_skills: dict[str, dict[str, int]] = {}
            students = []
            for r in rows:
                students.append({
                    "student_name": r["student_name"],
                    "score": r["score"],
                    "total": r["total"],
                    "percent": r["percent"],
                })
                sr = json.loads(r["skill_results_json"] or "{}")
                for sname, st in sr.items():
                    agg_skills.setdefault(sname, {"correct": 0, "total": 0})
                    agg_skills[sname]["correct"] += int(st.get("correct", 0))
                    agg_skills[sname]["total"] += int(st.get("total", 0))

            skills = [
                {
                    "name": sname,
                    "percent": round((st["correct"] / st["total"]) * 100, 1) if st["total"] > 0 else 0.0,
                }
                for sname, st in agg_skills.items()
            ]

            return jsonify({
                "title": exam["title"],
                "grade_name": exam["grade_name"],
                "class_name": class_name or exam["class_name"] or "الكل",
                "subject": exam["subject"],
                "skills": skills,
                "students": students,
                "copyright": COPYRIGHT_NAME,
            })
        finally:
            con.close()

    # --- شاشة إدارة الاختبارات والاعتماد والخطط ---
    @app.get("/b")
    def short_builder():
        return render_template("omr_builder.html", copyright_name=COPYRIGHT_NAME)

    @app.get("/api/omr/exams")
    def api_list_omr_exams():
        if not g.user:
            return jsonify({"error": "يجب تسجيل الدخول أولاً"}), 401
        school_id = g.user.get("school_id") or "default"
        role = str(g.user.get("role") or "teacher")
        user_id = str(g.user.get("id") or "")
        con = dbm.connect(app.config["DB_PATH"])
        try:
            _ensure_extended_tables(con)
            if _is_manager_role(role) or _is_principal_readonly(role) or _is_counselor_role(role):
                rows = con.execute(
                    """
                    SELECT e.*, COALESCE(m.sent_to_counselor, 0) AS sent_to_counselor,
                           COALESCE(m.is_demo, 0) AS is_demo, COALESCE(m.teacher_id, '') AS owner_id
                    FROM omr_exams e
                    LEFT JOIN omr_exam_meta m ON m.exam_id = e.id
                    WHERE e.school_id = ?
                    ORDER BY e.created_at DESC
                    """,
                    (school_id,),
                ).fetchall()
            else:
                # عزل تام للمعلم: لا يرى إلا اختباراته ومكتبته الخاصة فقط
                rows = con.execute(
                    """
                    SELECT e.*, COALESCE(m.sent_to_counselor, 0) AS sent_to_counselor,
                           COALESCE(m.is_demo, 0) AS is_demo, COALESCE(m.teacher_id, '') AS owner_id
                    FROM omr_exams e
                    LEFT JOIN omr_exam_meta m ON m.exam_id = e.id
                    WHERE e.school_id = ? AND (m.teacher_id = ? OR e.creator_id = ?)
                    ORDER BY e.created_at DESC
                    """,
                    (school_id, user_id, user_id),
                ).fetchall()

            exams = []
            for r in rows:
                chain = json.loads(r["approval_chain_json"] or "[]")
                step = int(r["current_step"])
                exams.append({
                    "id": r["id"],
                    "title": r["title"],
                    "subject": r["subject"],
                    "grade_name": r["grade_name"],
                    "class_name": r["class_name"],
                    "status": r["status"],
                    "sent_to_counselor": bool(r["sent_to_counselor"]),
                    "is_demo": bool(r["is_demo"]),
                    "next_role": chain[step] if step < len(chain) else None,
                })
            return jsonify({"exams": exams, "copyright": COPYRIGHT_NAME})
        finally:
            con.close()

    @app.get("/api/omr/plans")
    def api_list_omr_plans():
        if not g.user:
            return jsonify({"error": "يجب تسجيل الدخول أولاً"}), 401
        school_id = g.user.get("school_id") or "default"
        con = dbm.connect(app.config["DB_PATH"])
        try:
            rows = con.execute(
                "SELECT * FROM omr_plans WHERE school_id = ? ORDER BY created_at DESC LIMIT 100",
                (school_id,),
            ).fetchall()
            return jsonify({"plans": [dict(r) for r in rows], "copyright": COPYRIGHT_NAME})
        finally:
            con.close()

    @app.post("/api/omr/plans/<plan_id>/approve")
    def api_approve_omr_plan(plan_id):
        if not g.user:
            return jsonify({"error": "يجب تسجيل الدخول أولاً"}), 401
        if _is_principal_readonly(str(g.user.get("role") or "")):
            return jsonify({"error": "حساب مدير المدرسة للاطلاع والطباعة فقط"}), 403
        school_id = g.user.get("school_id") or "default"
        con = dbm.connect(app.config["DB_PATH"])
        try:
            con.execute(
                "UPDATE omr_plans SET status = 'approved', approved_by = ? WHERE id = ? AND school_id = ?",
                (str(g.user.get("id") or "teacher"), plan_id, school_id),
            )
            con.commit()
            return jsonify({"ok": True})
        finally:
            con.close()

    # --- مسارات الموجه الطلابي (حصر الضعيف + خطاب ولي الأمر + خطاب الشكر للطلاب المتميزين وأسرهم) ---
    @app.get("/counselor")
    def counselor_page():
        return render_template("omr_builder.html", mode="counselor", copyright_name=COPYRIGHT_NAME)

    @app.get("/api/counselor/overview")
    def api_counselor_overview():
        if not g.user:
            return jsonify({"error": "يجب تسجيل الدخول أولاً"}), 401
        role = str(g.user.get("role") or "")
        if not (_is_counselor_role(role) or _is_manager_role(role) or _is_principal_readonly(role)):
            return jsonify({"error": "غير مصرح"}), 403
        school_id = g.user.get("school_id") or "default"
        con = dbm.connect(app.config["DB_PATH"])
        try:
            _ensure_extended_tables(con)
            weak_rows = con.execute(
                """
                SELECT s.exam_id, e.title, e.subject, s.student_id, s.student_name,
                       s.grade_name, s.class_name, s.score, s.total, s.percent
                FROM omr_submissions s
                LEFT JOIN omr_exams e ON e.id = s.exam_id
                WHERE s.school_id = ? AND s.percent < 60
                ORDER BY s.percent ASC
                LIMIT 200
                """,
                (school_id,),
            ).fetchall()
            top_rows = con.execute(
                """
                SELECT s.exam_id, e.title, e.subject, s.student_id, s.student_name,
                       s.grade_name, s.class_name, s.score, s.total, s.percent
                FROM omr_submissions s
                LEFT JOIN omr_exams e ON e.id = s.exam_id
                WHERE s.school_id = ? AND s.percent >= 85
                ORDER BY s.percent DESC
                LIMIT 200
                """,
                (school_id,),
            ).fetchall()
            return jsonify({
                "weak_students": [dict(r) for r in weak_rows],
                "top_students": [dict(r) for r in top_rows],
                "copyright": COPYRIGHT_NAME,
            })
        finally:
            con.close()

    @app.post("/api/counselor/letters")
    def api_create_counselor_letter():
        if not g.user:
            return jsonify({"error": "يجب تسجيل الدخول أولاً"}), 401
        role = str(g.user.get("role") or "")
        if _is_principal_readonly(role):
            return jsonify({"error": "حساب مدير المدرسة للاطلاع والطباعة فقط"}), 403
        if not (_is_counselor_role(role) or _is_manager_role(role)):
            return jsonify({"error": "غير مصرح"}), 403
        data = request.get_json(silent=True) or {}
        school_id = g.user.get("school_id") or "default"
        letter_type = (data.get("letter_type") or "weak_skills").strip()
        if letter_type not in ("weak_skills", "appreciation"):
            return jsonify({"error": "نوع الخطاب غير صحيح"}), 400
        student_name = (data.get("student_name") or "").strip()
        body_text = (data.get("body_text") or "").strip()
        if not student_name or not body_text:
            return jsonify({"error": "اسم الطالب ونص الخطاب مطلوبان"}), 400
        con = dbm.connect(app.config["DB_PATH"])
        try:
            _ensure_extended_tables(con)
            cur = con.execute(
                """
                INSERT INTO counselor_letters
                (school_id, exam_id, pin, student_name, grade_name, class_name, subject, letter_type, body_text, created_by)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    school_id,
                    (data.get("exam_id") or "").strip(),
                    (data.get("pin") or "").strip(),
                    student_name,
                    (data.get("grade_name") or "").strip(),
                    (data.get("class_name") or "").strip(),
                    (data.get("subject") or "").strip(),
                    letter_type,
                    body_text,
                    str(g.user.get("id") or ""),
                ),
            )
            con.commit()
            return jsonify({"ok": True, "id": cur.lastrowid, "copyright": COPYRIGHT_NAME})
        finally:
            con.close()

    # --- النموذج التجريبي القابل للحذف للتأكد من عمل المنصة ---
    @app.post("/api/demo/seed")
    def api_demo_seed():
        if not g.user or not _is_manager_role(str(g.user.get("role") or "")):
            return jsonify({"error": "غير مصرح"}), 403
        school_id = g.user.get("school_id") or "default"
        con = dbm.connect(app.config["DB_PATH"])
        try:
            omr_store.init_omr_tables(con)
            _ensure_extended_tables(con)
            demo_exam_id = f"demo-{school_id}"
            con.execute(
                """
                INSERT OR REPLACE INTO omr_exams
                (id, school_id, title, subject, grade_name, class_name, creator_id, creator_role, status, answer_key_json, skills_map_json, approval_chain_json, current_step)
                VALUES (?, ?, 'اختبار تجريبي (قابل للحذف)', 'الرياضيات', 'السادس', 'أ', ?, ?, 'approved', ?, '{}', '[]', 0)
                """,
                (
                    demo_exam_id,
                    school_id,
                    str(g.user.get("id") or "admin"),
                    str(g.user.get("role") or "naafes_admin"),
                    json.dumps(DEMO_ANSWER_KEY, ensure_ascii=False),
                ),
            )
            con.execute(
                """
                INSERT OR REPLACE INTO omr_exam_meta (exam_id, school_id, teacher_id, subject, sent_to_counselor, is_demo)
                VALUES (?, ?, ?, 'الرياضيات', 1, 1)
                """,
                (demo_exam_id, school_id, str(g.user.get("id") or "admin")),
            )
            demo_students = [
                ("9901", "طالب تجريبي متفوق", 5, 5, 100.0),
                ("9902", "طالب تجريبي متوسط", 3, 5, 60.0),
                ("9903", "طالب تجريبي يحتاج دعم", 1, 5, 20.0),
            ]
            for pin, name, sc, tot, pct in demo_students:
                con.execute(
                    """
                    INSERT OR REPLACE INTO omr_student_pins (pin, school_id, student_name, grade_name, class_name, is_demo)
                    VALUES (?, ?, ?, 'السادس', 'أ', 1)
                    """,
                    (pin, school_id, name),
                )
                con.execute(
                    "DELETE FROM omr_submissions WHERE exam_id = ? AND school_id = ? AND student_id = ?",
                    (demo_exam_id, school_id, f"pin:{pin}"),
                )
                con.execute(
                    """
                    INSERT INTO omr_submissions
                    (exam_id, school_id, grade_name, class_name, student_id, student_name, score, total, percent, skill_results_json)
                    VALUES (?, ?, 'السادس', 'أ', ?, ?, ?, ?, ?, '{}')
                    """,
                    (demo_exam_id, school_id, f"pin:{pin}", name, sc, tot, pct),
                )
            con.commit()
            return jsonify({"ok": True, "exam_id": demo_exam_id, "students_count": len(demo_students)})
        except Exception as e:
            return jsonify({"error": f"خطأ: {e}"}), 500
        finally:
            con.close()

    @app.post("/api/demo/clear")
    def api_demo_clear():
        if not g.user or not _is_manager_role(str(g.user.get("role") or "")):
            return jsonify({"error": "غير مصرح"}), 403
        school_id = g.user.get("school_id") or "default"
        con = dbm.connect(app.config["DB_PATH"])
        try:
            omr_store.init_omr_tables(con)
            _ensure_extended_tables(con)
            demo_exam_id = f"demo-{school_id}"
            con.execute("DELETE FROM omr_submissions WHERE exam_id = ? AND school_id = ?", (demo_exam_id, school_id))
            con.execute("DELETE FROM omr_exams WHERE id = ? AND school_id = ?", (demo_exam_id, school_id))
            con.execute("DELETE FROM omr_exam_meta WHERE exam_id = ? AND school_id = ? AND is_demo = 1", (demo_exam_id, school_id))
            con.execute("DELETE FROM omr_student_pins WHERE school_id = ? AND is_demo = 1", (school_id,))
            con.execute("DELETE FROM counselor_letters WHERE school_id = ? AND is_demo = 1", (school_id,))
            con.commit()
            return jsonify({"ok": True, "message": "تم حذف النموذج التجريبي بالكامل."})
        except Exception as e:
            return jsonify({"error": f"خطأ: {e}"}), 500
        finally:
            con.close()

    # --- نظام الرمز السري الخاص بكل طالب (PIN من 4 أرقام) ---
    @app.post("/api/omr/pins/generate")
    def api_generate_student_pins():
        if not g.user:
            return jsonify({"error": "يجب تسجيل الدخول أولاً"}), 401
        if _is_principal_readonly(str(g.user.get("role") or "")):
            return jsonify({"error": "حساب مدير المدرسة للاطلاع والطباعة فقط"}), 403
        data = request.get_json(silent=True) or {}
        school_id = g.user.get("school_id") or "default"
        grade_name = (data.get("grade_name") or "").strip()
        class_name = (data.get("class_name") or "").strip()
        raw_names = (data.get("names_text") or "").strip()
        names = [line.strip() for line in raw_names.splitlines() if line.strip()]
        if not names:
            return jsonify({"error": "ألصق أسماء الطلاب أولاً (اسم في كل سطر)"}), 400

        con = dbm.connect(app.config["DB_PATH"])
        try:
            _ensure_extended_tables(con)
            existing = {
                r["pin"]
                for r in con.execute(
                    "SELECT pin FROM omr_student_pins WHERE school_id = ?",
                    (school_id,),
                ).fetchall()
            }
            created = []
            for name in names:
                pin = None
                for _ in range(50):
                    cand = f"{random.randint(1000, 9999)}"
                    if cand not in existing:
                        pin = cand
                        existing.add(cand)
                        break
                if not pin:
                    continue
                con.execute(
                    """
                    INSERT INTO omr_student_pins (pin, school_id, student_name, grade_name, class_name)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (pin, school_id, name, grade_name, class_name),
                )
                created.append({"pin": pin, "student_name": name, "grade_name": grade_name, "class_name": class_name})
            con.commit()
            return jsonify({"ok": True, "created": created})
        finally:
            con.close()

    @app.get("/api/omr/pins")
    def api_list_student_pins():
        if not g.user:
            return jsonify({"error": "يجب تسجيل الدخول أولاً"}), 401
        school_id = g.user.get("school_id") or "default"
        class_name = (request.args.get("class_name") or "").strip()
        con = dbm.connect(app.config["DB_PATH"])
        try:
            _ensure_extended_tables(con)
            if class_name:
                rows = con.execute(
                    """
                    SELECT pin, student_name, grade_name, class_name
                    FROM omr_student_pins
                    WHERE school_id = ? AND class_name = ?
                    ORDER BY student_name ASC
                    """,
                    (school_id, class_name),
                ).fetchall()
            else:
                rows = con.execute(
                    """
                    SELECT pin, student_name, grade_name, class_name
                    FROM omr_student_pins
                    WHERE school_id = ?
                    ORDER BY class_name ASC, student_name ASC
                    """,
                    (school_id,),
                ).fetchall()
            return jsonify({"students": [dict(r) for r in rows]})
        finally:
            con.close()

    @app.post("/api/omr/verify-pin")
    def api_verify_student_pin():
        data = request.get_json(silent=True) or {}
        pin = "".join(ch for ch in str(data.get("pin") or "") if ch.isdigit())
        exam_id = str(data.get("exam_id") or "test1")
        school_id = (g.user.get("school_id") if g.user else None) or data.get("school_id") or "default"
        if len(pin) != 4:
            return jsonify({"error": "الرمز السري يتكون من 4 أرقام"}), 400

        con = dbm.connect(app.config["DB_PATH"])
        try:
            _ensure_extended_tables(con)
            student = con.execute(
                """
                SELECT pin, student_name, grade_name, class_name
                FROM omr_student_pins
                WHERE pin = ? AND school_id = ?
                """,
                (pin, school_id),
            ).fetchone()
            if not student:
                return jsonify({"error": "الرمز السري غير صحيح"}), 404

            done = con.execute(
                """
                SELECT 1 FROM omr_submissions
                WHERE exam_id = ? AND school_id = ? AND student_id = ?
                LIMIT 1
                """,
                (exam_id, school_id, f"pin:{pin}"),
            ).fetchone()
            if done:
                return jsonify({"error": "تم تسليم هذا الاختبار مسبقاً بهذا الرمز"}), 403

            return jsonify({
                "ok": True,
                "student_id": f"pin:{pin}",
                "student_name": student["student_name"],
                "grade_name": student["grade_name"],
                "class_name": student["class_name"],
            })
        finally:
            con.close()

    # --- التصحيح اليدوي / تعديل درجة المعلم ---
    @app.post("/api/omr/manual-score")
    def api_omr_manual_score():
        if not g.user:
            return jsonify({"error": "يجب تسجيل الدخول أولاً"}), 401
        if _is_principal_readonly(str(g.user.get("role") or "")):
            return jsonify({"error": "حساب مدير المدرسة للاطلاع والطباعة فقط"}), 403
        data = request.get_json(silent=True) or {}
        school_id = g.user.get("school_id") or "default"
        exam_id = str(data.get("exam_id") or "").strip()
        pin = "".join(ch for ch in str(data.get("pin") or "") if ch.isdigit())
        score = int(data.get("score") or 0)
        total = int(data.get("total") or 5)
        if not exam_id or total <= 0:
            return jsonify({"error": "بيانات الاختبار غير مكتملة"}), 400
        if len(pin) != 4:
            return jsonify({"error": "أدخل الرمز السري للطالب (4 أرقام)"}), 400

        con = dbm.connect(app.config["DB_PATH"])
        try:
            _ensure_extended_tables(con)
            student = con.execute(
                "SELECT student_name, grade_name, class_name FROM omr_student_pins WHERE pin = ? AND school_id = ?",
                (pin, school_id),
            ).fetchone()
            if not student:
                return jsonify({"error": "الرمز السري غير مسجل في كشف المدرسة"}), 404

            percent = round((score / total) * 100, 1)
            student_id = f"pin:{pin}"
            existing = con.execute(
                "SELECT id FROM omr_submissions WHERE exam_id = ? AND school_id = ? AND student_id = ?",
                (exam_id, school_id, student_id),
            ).fetchone()

            if existing:
                con.execute(
                    """
                    UPDATE omr_submissions
                    SET score = ?, total = ?, percent = ?
                    WHERE id = ?
                    """,
                    (score, total, percent, existing["id"]),
                )
            else:
                con.execute(
                    """
                    INSERT INTO omr_submissions
                    (exam_id, school_id, grade_name, class_name, student_id, student_name, score, total, percent, skill_results_json)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, '{}')
                    """,
                    (
                        exam_id,
                        school_id,
                        student["grade_name"],
                        student["class_name"],
                        student_id,
                        student["student_name"],
                        score,
                        total,
                        percent,
                    ),
                )
            con.commit()
            return jsonify({
                "ok": True,
                "student_name": student["student_name"],
                "class_name": student["class_name"],
                "score": score,
                "total": total,
                "percent": percent,
            })
        finally:
            con.close()

    # --- التحليل الفردي للطالب (مربوط بالرمز السري PIN) ---
    @app.get("/omr-student-report/<exam_id>/<pin>")
    def view_omr_student_report(exam_id, pin):
        return render_template("omr_student_report.html", exam_id=exam_id, pin=pin, copyright_name=COPYRIGHT_NAME)

    @app.get("/api/omr/student-report/<exam_id>/<pin>")
    def api_omr_student_report(exam_id, pin):
        if not g.user:
            return jsonify({"error": "يجب تسجيل الدخول أولاً"}), 401
        school_id = g.user.get("school_id") or "default"
        pin_clean = "".join(ch for ch in str(pin or "") if ch.isdigit())
        student_id = f"pin:{pin_clean}"

        con = dbm.connect(app.config["DB_PATH"])
        try:
            exam = con.execute(
                "SELECT title, subject, grade_name, class_name FROM omr_exams WHERE id = ? AND school_id = ?",
                (exam_id, school_id),
            ).fetchone()
            sub = con.execute(
                """
                SELECT student_name, grade_name, class_name, score, total, percent, skill_results_json
                FROM omr_submissions
                WHERE exam_id = ? AND school_id = ? AND student_id = ?
                LIMIT 1
                """,
                (exam_id, school_id, student_id),
            ).fetchone()
            if not sub:
                return jsonify({"error": "لا توجد نتيجة مسجلة لهذا الطالب في هذا الاختبار"}), 404

            sr = json.loads(sub["skill_results_json"] or "{}")
            skills = [
                {
                    "name": sname,
                    "correct": int(st.get("correct", 0)),
                    "total": int(st.get("total", 0)),
                    "percent": round((int(st.get("correct", 0)) / int(st.get("total", 0))) * 100, 1) if int(st.get("total", 0)) > 0 else 0.0,
                }
                for sname, st in sr.items()
            ]
            return jsonify({
                "title": exam["title"] if exam else "تقرير الطالب",
                "subject": exam["subject"] if exam else "",
                "grade_name": sub["grade_name"] or (exam["grade_name"] if exam else ""),
                "class_name": sub["class_name"] or (exam["class_name"] if exam else ""),
                "student_name": sub["student_name"],
                "pin": pin_clean,
                "score": sub["score"],
                "total": sub["total"],
                "percent": sub["percent"],
                "skills": skills,
                "copyright": COPYRIGHT_NAME,
            })
        finally:
            con.close()

    return app


app = create_app()
