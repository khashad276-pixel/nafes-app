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
