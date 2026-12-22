import base64
import fitz  # PyMuPDF
from flask import Blueprint, render_template, request, jsonify

paste_import_bp = Blueprint("paste_import", __name__)


@paste_import_bp.route("/paste-import", methods=["GET"])
def paste_import_page():
    return render_template("paste_import.html")


@paste_import_bp.route("/api/paste-import/parse", methods=["POST"])
def parse_pasted_text():
    data = request.get_json(silent=True) or {}
    raw_text = (data.get("text") or "").strip()

    if not raw_text:
        return jsonify({"ok": False, "error": "يرجى لصق النص أولاً."}), 400

    lines = [line.strip() for line in raw_text.splitlines() if line.strip()]
    return jsonify({
        "ok": True,
        "lines_count": len(lines),
        "words_count": len(raw_text.split()),
        "lines": lines,
    })


@paste_import_bp.route("/api/paste-import/pdf-pages", methods=["POST"])
def render_pdf_pages():
    pdf_file = request.files.get("file")
    if not pdf_file or not pdf_file.filename.lower().endswith(".pdf"):
        return jsonify({"ok": False, "error": "يرجى اختيار ملف PDF صحيح."}), 400

    try:
        from_page = int(request.form.get("from_page", 1))
        to_page = int(request.form.get("to_page", from_page))
    except ValueError:
        return jsonify({"ok": False, "error": "أرقام الصفحات غير صحيحة."}), 400

    if from_page < 1 or to_page < from_page:
        return jsonify({"ok": False, "error": "تأكد من رقم بداية ونهاية الصفحات."}), 400

    # حد أقصى 15 صفحة في المرة الواحدة لحماية سرعة الخادم
    if (to_page - from_page + 1) > 15:
        return jsonify({"ok": False, "error": "يرجى تحديد 15 صفحة كحد أقصى في المرة الواحدة."}), 400

    try:
        pdf_bytes = pdf_file.read()
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
        total_pages = len(doc)

        start_idx = min(max(from_page - 1, 0), total_pages - 1)
        end_idx = min(max(to_page - 1, start_idx), total_pages - 1)

        pages = []
        for idx in range(start_idx, end_idx + 1):
            page = doc[idx]
            pix = page.get_pixmap(dpi=150)
            img_b64 = base64.b64encode(pix.tobytes("png")).decode("utf-8")
            pages.append({
                "page_number": idx + 1,
                "image": "data:image/png;base64," + img_b64,
            })

        doc.close()
        return jsonify({
            "ok": True,
            "total_pages": total_pages,
            "pages": pages,
        })
    except Exception as exc:
        return jsonify({"ok": False, "error": f"تعذر قراءة ملف PDF: {exc}"}), 500

@paste_import_bp.route("/paste-import/analyze-ai", methods=["POST"])
def analyze_page_ai():
    import json
    import os
    import urllib.request
    import urllib.error

    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        return jsonify({
            "ok": False,
            "error": "ميزة التحليل التلقائي اختيارية وغير مفعّلة حالياً (أضف GEMINI_API_KEY في Render لتفعيلها)."
        }), 400

    data = request.get_json(silent=True) or {}
    image_data_url = data.get("image", "")
    if not image_data_url or "," not in image_data_url:
        return jsonify({"ok": False, "error": "لا توجد صورة صالحة للتحليل."}), 400

    mime_part, b64_data = image_data_url.split(",", 1)
    mime_type = "image/png"
    if "jpeg" in mime_part or "jpg" in mime_part:
        mime_type = "image/jpeg"

    prompt = (
        "استخرج جميع الأسئلة الرياضية الموجودة في هذه الصورة بصيغة JSON فقط بدون أي نص إضافي: "
        '[{"stem": "نص السؤال", "options": ["خيار1", "خيار2", "خيار3", "خيار4"], '
        '"answer": "الإجابة الصحيحة إن عُرفت أو فارغ"}]'
    )

    payload = {
        "contents": [{
            "parts": [
                {"text": prompt},
                {"inline_data": {"mime_type": mime_type, "data": b64_data}}
            ]
        }]
    }

    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={api_key}"
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            result = json.loads(resp.read().decode("utf-8"))
        text = result["candidates"][0]["content"]["parts"][0]["text"].strip()
        text = text.removeprefix("```json").removeprefix("```").removesuffix("```").strip()
        questions = json.loads(text)
        return jsonify({"ok": True, "questions": questions})
    except urllib.error.HTTPError as exc:
        return jsonify({"ok": False, "error": f"خطأ من خادم الذكاء الاصطناعي: {exc.code}"}), 502
    except Exception as exc:
        return jsonify({"ok": False, "error": f"تعذر تحليل الصورة: {exc}"}), 500
