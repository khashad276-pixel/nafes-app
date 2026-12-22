import base64
import json
import os
import re
import urllib.error
import urllib.request

import fitz  # PyMuPDF
from flask import Blueprint, jsonify, render_template, request

paste_import_bp = Blueprint("paste_import", __name__)

# نمط التعرف على بداية السؤال (مثل: س 1 ، س١ ، س 2: ، سؤال 3)
QUESTION_START_RE = re.compile(
    r"^(?:سؤال|س)\s*[0-9٠-٩]+\s*[:\-\.\)]?"
)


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

    if (to_page - from_page + 1) > 15:
        return jsonify({"ok": False, "error": "يرجى تحديد 15 صفحة كحد أقصى في المرة الواحدة."}), 400

    try:
        pdf_bytes = pdf_file.read()
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
        total_pages = len(doc)

        start_idx = min(max(from_page - 1, 0), total_pages - 1)
        end_idx = min(max(to_page - 1, start_idx), total_pages - 1)

        pages = []
        mat = fitz.Matrix(2.0, 2.0)
        for idx in range(start_idx, end_idx + 1):
            page = doc[idx]
            pix = page.get_pixmap(matrix=mat, alpha=False)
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


@paste_import_bp.route("/api/paste-import/extract-questions", methods=["POST"])
def extract_questions_from_pdf():
    """
    يفرز صفحات PDF ويقصّ كل سؤال كصورة PNG عالية الدقة
    مع استبعاد الترويسة والتذييل تلقائياً.
    """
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

    if (to_page - from_page + 1) > 15:
        return jsonify({"ok": False, "error": "يرجى تحديد 15 صفحة كحد أقصى في المرة الواحدة."}), 400

    try:
        pdf_bytes = pdf_file.read()
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
        total_pages = len(doc)

        start_idx = min(max(from_page - 1, 0), total_pages - 1)
        end_idx = min(max(to_page - 1, start_idx), total_pages - 1)

        questions = []
        mat = fitz.Matrix(2.5, 2.5)  # دقة عالية وواضحة للخطوط والأشكال الهندسية والعملات
        pad_x = 14
        pad_y = 10

        for idx in range(start_idx, end_idx + 1):
            page = doc[idx]
            pw, ph = page.rect.width, page.rect.height

            # حدود افتراضية لتجاهل الترويسة العلوية والتذييل السفلي
            header_limit = ph * 0.08
            footer_limit = ph * 0.93

            blocks = page.get_text("blocks")
            # ترتيب الكتل من الأعلى إلى الأسفل
            text_blocks = [b for b in blocks if b[6] == 0 and (b[4] or "").strip()]
            text_blocks.sort(key=lambda b: (round(b[1], 1), -b[2]))

            # إيجاد بدايات الأسئلة في الصفحة
            anchors = []
            for b in text_blocks:
                y0 = b[1]
                if y0 < header_limit or y0 > footer_limit:
                    continue
                first_line = b[4].strip().splitlines()[0].strip()
                if QUESTION_START_RE.match(first_line):
                    # منع تكرار نفس النقطة إذا كانت الكتلتان في نفس السطر
                    if not anchors or abs(y0 - anchors[-1]["y0"]) > 28:
                        anchors.append({
                            "y0": y0,
                            "label": first_line[:25],
                        })

            if not anchors:
                # إذا لم يُعثر على ترقيم أسئلة، نعرض محتوى الصفحة كاملاً بدون الترويسة/التذييل
                rect = fitz.Rect(pad_x, header_limit, pw - pad_x, footer_limit)
                pix = page.get_pixmap(matrix=mat, clip=rect, alpha=False)
                img_b64 = base64.b64encode(pix.tobytes("png")).decode("utf-8")
                questions.append({
                    "page_number": idx + 1,
                    "label": f"صفحة {idx + 1} (كاملة)",
                    "question_type": "mcq",
                    "answer": "",
                    "image": "data:image/png;base64," + img_b64,
                })
                continue

            for i, anchor in enumerate(anchors):
                top = max(header_limit, anchor["y0"] - pad_y)
                if i + 1 < len(anchors):
                    bottom = min(footer_limit, anchors[i + 1]["y0"] - 4)
                else:
                    bottom = footer_limit

                if bottom - top < 25:
                    continue

                rect = fitz.Rect(pad_x, top, pw - pad_x, bottom)
                pix = page.get_pixmap(matrix=mat, clip=rect, alpha=False)
                img_b64 = base64.b64encode(pix.tobytes("png")).decode("utf-8")

                questions.append({
                    "page_number": idx + 1,
                    "label": anchor["label"],
                    "question_type": "mcq",
                    "answer": "",
                    "image": "data:image/png;base64," + img_b64,
                })

        doc.close()
        return jsonify({
            "ok": True,
            "total_pages": total_pages,
            "count": len(questions),
            "questions": questions,
        })
    except Exception as exc:
        return jsonify({"ok": False, "error": f"تعذر فرز الأسئلة من PDF: {exc}"}), 500


@paste_import_bp.route("/paste-import/analyze-ai", methods=["POST"])
def analyze_page_ai():
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        return jsonify({
            "ok": False,
            "error": "ميزة التحليل التلقائي اختيارية وغير مفعّلة حالياً (أضف GEMINI_API_KEY في Render لتفعيلها).",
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
                {"inline_data": {"mime_type": mime_type, "data": b64_data}},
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
