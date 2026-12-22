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
