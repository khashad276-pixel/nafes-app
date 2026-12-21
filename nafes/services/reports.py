"""توليد التقارير: HTML للطباعة المباشرة، PDF وPNG عبر Chrome، وExcel (RTL)."""
import base64
import io
import mimetypes
import os
import shutil
import subprocess
import tempfile
from datetime import date

from flask import current_app
from jinja2 import Environment, FileSystemLoader, select_autoescape

from . import analysis

TEMPLATES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "templates")
_env = Environment(loader=FileSystemLoader(TEMPLATES), autoescape=select_autoescape(["html"]))
STATUS_LABELS = {"review": "قيد المراجعة", "teacher_approved": "بانتظار تأكيد الموجه", "complete": "مكتمل الاعتماد", "returned": "أُعيد للتصحيح"}


def chrome_bin():
    for n in ("google-chrome", "chromium", "chromium-browser", "chrome"):
        p = shutil.which(n)
        if p:
            return p
    return None


def identity(con, school_id, data_dir):
    s = con.execute("SELECT * FROM schools WHERE id=?", (school_id,)).fetchone() if school_id else None
    school = {"name": None, "edu_admin": None, "contact": None}
    logo, officials = None, []
    if s:
        school = {"name": s["name"], "edu_admin": s["edu_admin"], "contact": s["contact"]}
        if s["logo_path"]:
            p = os.path.join(data_dir, "logos", os.path.basename(s["logo_path"]))
            if os.path.exists(p):
                mt = mimetypes.guess_type(p)[0] or "image/png"
                logo = f"data:{mt};base64," + base64.b64encode(open(p, "rb").read()).decode()
        if s["officials"]:
            import json
            officials = [str(o) for o in json.loads(s["officials"]) if o]
    return school, logo, officials


def render(template, con, school_id, data_dir, title, footer="صدر عن منصة نافس الذكية المدرسية", **ctx):
    school, logo, officials = identity(con, school_id, data_dir)
    return _env.get_template(f"reports/{template}").render(title=title, school=school, logo=logo, officials=officials,
                                                          today=date.today().isoformat(), footer_note=footer,
                                                          status_labels=STATUS_LABELS, **ctx)


def _chrome(args, html, ext=""):
    exe = chrome_bin()
    if not exe:
        raise RuntimeError("متصفح Chrome/Chromium غير متوفر لتوليد PDF")
    with tempfile.TemporaryDirectory() as tmp:
        hp = os.path.join(tmp, "r.html")
        with open(hp, "w", encoding="utf-8") as f:
            f.write(html)
        out = os.path.join(tmp, "out" + ext)
        cmd = [exe, "--headless=new", "--no-sandbox", "--disable-gpu", "--hide-scrollbars", f"--user-data-dir={tmp}/profile", *[a.replace("{out}", out) for a in args], "file://" + hp]
        subprocess.run(cmd, capture_output=True, timeout=90)
        if not os.path.exists(out) or os.path.getsize(out) < 500:
            raise RuntimeError("فشل توليد الملف")
        return open(out, "rb").read()


def to_pdf(html):
    return _chrome(["--print-to-pdf={out}", "--no-pdf-header-footer"], html, ".pdf")


def to_png(html, rows):
    h = 330 + 42 * max(rows, 1) + 260
    return _chrome([f"--window-size=1100,{h}", "--screenshot={out}", "--force-device-scale-factor=1.5"], html, ".png")


# ---------------------------------------------------------------- Excel
def batch_xlsx(b, s):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    wb = Workbook()
    head = PatternFill("solid", fgColor="0B4F6C")

    def sheet(ws, headers, rows):
        ws.sheet_view.rightToLeft = True
        ws.append(headers)
        for c in ws[1]:
            c.font, c.fill, c.alignment = Font(bold=True, color="FFFFFF"), head, Alignment(horizontal="center")
        for r in rows:
            ws.append(r)
        for col in ws.columns:
            ws.column_dimensions[col[0].column_letter].width = max(12, min(40, max(len(str(c.value or "")) for c in col) + 3))
    ws = wb.active
    ws.title = "النتائج"
    sheet(ws, ["الترتيب", "الطالب", "الدرجة", "من", "النسبة %", "التقدير"],
          [[r.get("rank"), r["name"], r.get("correct"), r.get("total"), r.get("pct"), r.get("grade")] if r["submitted"] else [None, r["name"], None, None, None, "لم يسلّم"] for r in s["students"]])
    sheet(wb.create_sheet("المهارات"), ["المهارة", "النسبة %", "المستوى"], [[k["skill"], k["pct"], k["level"]] for k in s["skills"]])
    sheet(wb.create_sheet("معلومات"), ["البند", "القيمة"], [["الاختبار", b["exam"]], ["المادة", b["subject"]], ["الصف", b["grade"]], ["الفصل", b["class"]],
                                                         ["المعلم", b["teacher"]], ["حالة الاعتماد", b["status_label"]], ["المتوسط", s["average"]]])
    bio = io.BytesIO()
    wb.save(bio)
    return bio.getvalue()


def rows_xlsx(headers, rows, title):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    wb = Workbook()
    ws = wb.active
    ws.title = title
    ws.sheet_view.rightToLeft = True
    ws.append(headers)
    for c in ws[1]:
        c.font, c.fill, c.alignment = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="0B4F6C"), Alignment(horizontal="center")
    for r in rows:
        ws.append(r)
    for col in ws.columns:
        ws.column_dimensions[col[0].column_letter].width = max(12, min(40, max(len(str(c.value or "")) for c in col) + 3))
    bio = io.BytesIO()
    wb.save(bio)
    return bio.getvalue()
