"""مكتبة المناهج: استيراد الملفات واستخراج كل الصفحات وفهرستها والتحقق من الاكتمال.

جودة النص العربي من PDF:
  طبقة النص في ملفات PDF العربية كثيرًا ما تُستخرج بعيوب منهجية (عكس ترتيب «لا/لأ»، ضياع مسافات الأرقام، تبعثر
  ترتيب الكلمات). لذلك تُقارَن كل صفحة بنتيجة OCR (Tesseract عربي) التي تطابق ما يُرى على الصفحة؛ فإذا تطابقت طبقة
  النص مع OCR بنسبة ≥ 98٪ كلمةً بكلمة اعتُمدت طبقة النص (أدق للرموز)، وإلا اعتُمد نص OCR. وتُحفظ طريقة الاستخراج لكل صفحة،
  ويمكن للمراجع فتح صورة الصفحة للمطابقة البصرية قبل اعتماد أي سؤال.
"""
import hashlib
import os
import re
import shutil
import subprocess
import tempfile
import threading
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

from .. import db as dbm
from .textutil import clean_extracted, fold

MIN_CHARS = 20           # أقل عدد أحرف ليُعدّ نص الصفحة مستخرجًا
AGREE = 0.98             # حد التطابق الصارم (كلمة بكلمة) بين طبقة النص وOCR لاعتماد طبقة النص
KINDS = {"textbook": "كتاب مدرسي", "edu_file": "ملف إدارة تعليم", "worksheet": "ورقة عمل",
         "presentation": "عرض تقديمي", "guide": "دليل تعليمي", "resource": "مورد معتمد"}


def _run(cmd, timeout=120, env=None):
    return subprocess.run(cmd, capture_output=True, timeout=timeout, env=env)


def has_ocr():
    return bool(shutil.which("tesseract") and shutil.which("pdftoppm"))


def pdf_page_count(path):
    out = _run(["pdfinfo", path]).stdout.decode("utf-8", "ignore")
    m = re.search(r"^Pages:\s+(\d+)", out, re.M)
    if m and int(m.group(1)) > 0:
        return int(m.group(1))
    import pypdf
    n = len(pypdf.PdfReader(path).pages)
    if n < 1:
        raise ValueError("لا صفحات")
    return n


def _pdftotext(path, n):
    r = _run(["pdftotext", "-f", str(n), "-l", str(n), "-layout", path, "-"])
    if r.returncode != 0:
        raise RuntimeError(r.stderr.decode("utf-8", "ignore")[:200] or "فشل pdftotext")
    return clean_extracted(r.stdout.decode("utf-8", "ignore"))


def _pypdf_text(path, n):
    import pypdf
    return clean_extracted(pypdf.PdfReader(path).pages[n - 1].extract_text() or "")


def _ocr(path, n):
    with tempfile.TemporaryDirectory() as d:
        base = os.path.join(d, "p")
        r = _run(["pdftoppm", "-f", str(n), "-l", str(n), "-r", "200", "-png", path, base], timeout=180)
        pngs = [f for f in os.listdir(d) if f.endswith(".png")]
        if r.returncode != 0 or not pngs:
            raise RuntimeError("تعذر تحويل الصفحة إلى صورة")
        env = dict(os.environ, OMP_THREAD_LIMIT="1")
        t = _run(["tesseract", os.path.join(d, pngs[0]), "-", "-l", "ara+eng"], timeout=240, env=env)
        if t.returncode != 0:
            raise RuntimeError("فشل OCR")
        return clean_extracted(t.stdout.decode("utf-8", "ignore"))


def _tokens(s):
    return re.findall(r"[^\W_]+", fold(s))


def agreement(a, b):
    """F1 صارم على مستوى الكلمات (بلا فصل للأرقام) بين نصين: يكشف عكس «لا/لأ» وضياع المسافات."""
    ta, tb = Counter(_tokens(a)), Counter(_tokens(b))
    if not ta or not tb:
        return 0.0
    common = sum((ta & tb).values())
    if not common:
        return 0.0
    p, r = common / sum(ta.values()), common / sum(tb.values())
    return 2 * p * r / (p + r)


def page_image(path, n, dpi=110):
    r = _run(["pdftoppm", "-f", str(n), "-l", str(n), "-r", str(dpi), "-png", "-singlefile", path, "-"], timeout=120)
    if r.returncode != 0 or not r.stdout:
        raise RuntimeError("تعذر عرض الصفحة")
    return r.stdout


def extract_pdf_page(path, n, ocr_ok=None):
    """يعيد dict: page_no, text, status, error, method, confidence."""
    ocr_ok = has_ocr() if ocr_ok is None else ocr_ok
    err = None
    layer = ""
    try:
        layer = _pdftotext(path, n)
    except Exception as e:  # noqa: BLE001
        err = str(e)
    ocr = ""
    if ocr_ok:
        try:
            ocr = _ocr(path, n)
        except Exception as e:  # noqa: BLE001
            err = err or f"OCR: {e}"
    cands = {"pdftotext": layer}
    if ocr and len(ocr) >= MIN_CHARS:
        best_name, best_f = "pdftotext", agreement(layer, ocr) if layer else 0.0
        if best_f < AGREE:
            try:
                alt = _pypdf_text(path, n)
                cands["pypdf"] = alt
                f = agreement(alt, ocr) if alt else 0.0
                if f > best_f:
                    best_name, best_f = "pypdf", f
            except Exception:  # noqa: BLE001
                pass
        if best_f >= AGREE:
            text, method, conf = cands[best_name], best_name, round(best_f, 3)
        else:
            text, method, conf = ocr, "ocr", None
    else:
        text = max(cands.values(), key=len)
        method = "pdftotext"
        conf = None
        if len(text) < MIN_CHARS:
            try:
                alt = _pypdf_text(path, n)
                if len(alt) > len(text):
                    text, method = alt, "pypdf"
            except Exception:  # noqa: BLE001
                pass
    if len(text) >= MIN_CHARS:
        return {"page_no": n, "text": text, "status": "ok", "error": None, "method": method, "confidence": conf}
    if err:
        return {"page_no": n, "text": text, "status": "error", "error": err, "method": method, "confidence": None}
    return {"page_no": n, "text": text, "status": "empty", "method": method, "confidence": None,
            "error": "لا يوجد نص قابل للاستخراج (صفحة فارغة أو صورة بلا نص مقروء)"}


def extract_docx(path):
    import docx
    d = docx.Document(path)
    paras = [p.text for p in d.paragraphs if p.text.strip()]
    for t in d.tables:
        for row in t.rows:
            paras.append(" | ".join(c.text.strip() for c in row.cells))
    return _chunks(paras, 25, "docx")


def extract_pptx(path):
    import pptx
    prs = pptx.Presentation(path)
    out = []
    for i, slide in enumerate(prs.slides, 1):
        parts = []
        for sh in slide.shapes:
            if sh.has_text_frame:
                parts.append(sh.text_frame.text)
            if getattr(sh, "has_table", False) and sh.has_table:
                for row in sh.table.rows:
                    parts.append(" | ".join(c.text for c in row.cells))
        if slide.has_notes_slide:
            parts.append(slide.notes_slide.notes_text_frame.text)
        out.append(_page(i, clean_extracted("\n".join(parts)), "pptx", "شريحة بلا نص كافٍ"))
    return out


def extract_txt(path):
    with open(path, "rb") as f:
        raw = f.read()
    try:
        s = raw.decode("utf-8")
    except UnicodeDecodeError:
        s = raw.decode("cp1256", "ignore")
    blocks = [b for b in re.split(r"\n\s*\n", s) if b.strip()]
    return _chunks(blocks, 8, "txt", sep="\n\n")


def _page(n, text, method, why):
    ok = len(text) >= MIN_CHARS
    return {"page_no": n, "text": text, "status": "ok" if ok else "empty", "error": None if ok else why, "method": method, "confidence": 1.0 if ok else None}


def _chunks(items, size, method, sep="\n"):
    return [_page(i // size + 1, clean_extracted(sep.join(items[i:i + size])), method, "مقطع قصير") for i in range(0, len(items), size)]


SYNC_EXTRACTORS = {".docx": extract_docx, ".pptx": extract_pptx, ".txt": extract_txt}
SUPPORTED = {".pdf"} | set(SYNC_EXTRACTORS)


# ---------------------------------------------------------------- التسجيل والمعالجة
def _insert_page(repo, sid, pg):
    repo.insert("source_pages", {"source_id": sid, "page_no": pg["page_no"], "text": pg["text"], "status": pg["status"], "error": pg.get("error"),
                                 "char_count": len(pg["text"] or ""), "method": pg.get("method"), "confidence": pg.get("confidence")})


def register_source(repo, user_id, data_dir, filename, data, meta):
    """يتحقق ويحفظ الملف وينشئ سجل المصدر. غير PDF يُفهرس فورًا؛ PDF يُعاد لمعالجته (فوريًا أو في الخلفية)."""
    ext = os.path.splitext(filename or "")[1].lower()
    if ext not in SUPPORTED:
        raise ValueError("صيغة الملف غير مدعومة (PDF/DOCX/PPTX/TXT)")
    if meta.get("kind") not in KINDS:
        raise ValueError("نوع المصدر غير صالح")
    sha = hashlib.sha256(data).hexdigest()
    prev = None
    if meta.get("supersedes"):
        prev = repo.get("sources", meta["supersedes"])
        if not prev:
            raise ValueError("المصدر السابق غير موجود")
        if (prev["grade"], prev["subject"]) != (meta["grade"], meta["subject"]):
            raise ValueError("النسخة الجديدة يجب أن تطابق صف ومادة النسخة السابقة")
    elif repo.where("sources", "title=? AND grade=? AND subject=? AND kind=? AND status!='superseded'",
                    (meta["title"], meta["grade"], meta["subject"], meta["kind"])):
        raise ValueError("يوجد مصدر بنفس البيانات؛ استخدم خيار «تحديث نسخة» لإضافة نسخة جديدة")
    if repo.where("sources", "file_sha256=? AND grade=? AND subject=? AND status!='superseded'", (sha, meta["grade"], meta["subject"])):
        raise ValueError("هذا الملف مضاف مسبقًا")
    ddir = os.path.join(data_dir, "sources", repo.school_id)
    os.makedirs(ddir, exist_ok=True)
    stored = f"{sha}{ext}"
    path = os.path.join(ddir, stored)
    existed = os.path.exists(path)
    if not existed:
        with open(path, "wb") as f:
            f.write(data)

    def _fail(msg):
        if not existed and not repo.where("sources", "file_sha256=?", (sha,)):
            try:
                os.remove(path)
            except OSError:
                pass
        raise ValueError(msg)

    pages = None
    try:
        if ext == ".pdf":
            total = pdf_page_count(path)
        else:
            pages = SYNC_EXTRACTORS[ext](path)
            total = len(pages)
            if not total:
                raise ValueError("لا صفحات")
    except Exception as e:  # noqa: BLE001
        _fail(f"تعذرت قراءة الملف (تالف أو محمي أو غير صالح): {type(e).__name__}")
    version = (prev["source_version"] + 1) if prev else 1
    with dbm.transaction(repo.con):
        sid = repo.insert("sources", {
            "title": meta["title"], "kind": meta["kind"], "grade": meta["grade"], "subject": meta["subject"],
            "term": meta.get("term"), "source_version": version, "supersedes": prev["id"] if prev else None,
            "file_path": stored, "file_sha256": sha, "pages_total": total, "pages_extracted": 0,
            "status": "importing", "added_by": user_id})
        if pages is not None:
            for pg in pages:
                _insert_page(repo, sid, pg)
    if pages is not None:
        finalize_source(repo, user_id, sid)
    return sid, (ext == ".pdf")


def finalize_source(repo, user_id, sid):
    s = repo.get("sources", sid)
    pages = repo.where("source_pages", "source_id=?", (sid,))
    ok = sum(1 for p in pages if p["status"] == "ok")
    status = "complete" if pages and ok == s["pages_total"] and len(pages) == s["pages_total"] else ("partial" if ok else "failed")
    with dbm.transaction(repo.con):
        repo.update("sources", sid, {"pages_extracted": ok, "status": status})
        if s["supersedes"] and status in ("complete", "partial"):
            old = repo.get("sources", s["supersedes"])
            if old and old["status"] != "superseded":
                repo.update("sources", old["id"], {"status": "superseded"})
        repo.audit(user_id, "import_source", "sources", sid, {"pages": s["pages_total"], "ok": ok, "version": s["source_version"], "status": status})
        repo.activity(user_id, "library", f"إضافة مصدر «{s['title']}» ({ok}/{s['pages_total']} صفحة)")


def process_pdf(db_path, school_id, source_id, data_dir, user_id, workers=2):
    """يستخرج صفحات PDF الناقصة (قابل للاستئناف إذا انقطعت العملية)."""
    con = dbm.connect(db_path)
    try:
        repo = dbm.Repo(con, school_id)
        s = repo.get("sources", source_id)
        path = os.path.join(data_dir, "sources", school_id, s["file_path"])
        done = {p["page_no"] for p in repo.where("source_pages", "source_id=?", (source_id,))}
        todo = [n for n in range(1, s["pages_total"] + 1) if n not in done]
        ocr_ok = has_ocr()

        def work(n):
            try:
                return extract_pdf_page(path, n, ocr_ok)
            except Exception as e:  # noqa: BLE001
                return {"page_no": n, "text": "", "status": "error", "error": str(e)[:200], "method": None, "confidence": None}
        with ThreadPoolExecutor(max_workers=workers) as ex:
            for i, pg in enumerate(ex.map(work, todo), 1):
                _insert_page(repo, source_id, pg)
        finalize_source(repo, user_id, source_id)
    finally:
        con.close()


def start_pdf_processing(app_config, school_id, source_id, user_id, background):
    args = (app_config["DB_PATH"], school_id, source_id, app_config["DATA_DIR"], user_id)
    if background:
        threading.Thread(target=process_pdf, args=args, daemon=True).start()
    else:
        process_pdf(*args)


def source_report(repo, source_id):
    s = repo.get("sources", source_id)
    if not s:
        return None
    pages = repo.where("source_pages", "source_id=?", (source_id,), order="page_no")
    failed = [{"page_no": p["page_no"], "status": p["status"], "error": p["error"]} for p in pages if p["status"] != "ok"]
    methods = Counter(p["method"] for p in pages if p["status"] == "ok")
    return {"source": s, "pages_total": s["pages_total"], "pages_processed": len(pages), "pages_ok": len(pages) - len(failed),
            "complete": s["status"] == "complete" and not failed, "importing": s["status"] == "importing", "failed_pages": failed,
            "methods": dict(methods), "ocr_pages": [p["page_no"] for p in pages if p["method"] == "ocr"],
            "visual_review_note": ("بعض الصفحات نُصّت عبر OCR لأن طبقة النص غير موثوقة؛ قارن النص بصورة الصفحة قبل اعتماد الأسئلة."
                                   if any(p["method"] == "ocr" for p in pages) else None)}


def reextract_failed(repo, user_id, data_dir, source_id, db_path=None):
    """إعادة محاولة الصفحات الفاشلة/الفارغة (PDF) مع OCR."""
    s = repo.get("sources", source_id)
    if not s or not s["file_path"].endswith(".pdf"):
        raise ValueError("إعادة الاستخراج متاحة لملفات PDF فقط")
    path = os.path.join(data_dir, "sources", repo.school_id, s["file_path"])
    fixed = 0
    for p in repo.where("source_pages", "source_id=? AND status!='ok'", (source_id,)):
        pg = extract_pdf_page(path, p["page_no"])
        if pg["status"] == "ok":
            repo.update("source_pages", p["id"], {"text": pg["text"], "status": "ok", "error": None, "char_count": len(pg["text"]),
                                                  "method": pg["method"], "confidence": pg["confidence"]})
            fixed += 1
        else:
            repo.update("source_pages", p["id"], {"error": pg["error"]})
    # صفحات لم تُنشأ أصلًا (انقطاع الاستيراد)
    have = {p["page_no"] for p in repo.where("source_pages", "source_id=?", (source_id,))}
    for n in range(1, s["pages_total"] + 1):
        if n not in have:
            pg = extract_pdf_page(path, n)
            _insert_page(repo, source_id, pg)
            fixed += 1 if pg["status"] == "ok" else 0
    finalize_source(repo, user_id, source_id)
    repo.audit(user_id, "reextract", "sources", source_id, {"fixed": fixed})
    return fixed


def search_pages(repo, query, source_id=None, limit=30):
    q = fold(query)
    if len(q) < 2:
        return []
    out = []
    rows = repo.where("source_pages", "status='ok'" + (" AND source_id=?" if source_id else ""), (source_id,) if source_id else ())
    for p in rows:
        ft = fold(p["text"])
        i = ft.find(q)
        if i >= 0:
            out.append({"source_id": p["source_id"], "page_no": p["page_no"], "snippet": ft[max(0, i - 60): i + 120]})
            if len(out) >= limit:
                break
    return out
