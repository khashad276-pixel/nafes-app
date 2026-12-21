"""أدوات الاختبار: كتاب تجريبي (ملف اختبار فقط، ليس منهجًا حقيقيًا) يُولَّد PDF عبر Chrome."""
import html
import os
import subprocess

NUMS = [12, 15, 23, 31, 44, 52, 17, 28, 36, 41, 59, 63, 74, 85, 96, 18, 27, 33, 45, 56]
WORDS_ADD = ["المجموع", "الجمع", "الإضافة", "المضافات", "الحاصل", "الزيادة"]


def book_sentences(topic, start, n):
    out = []
    for i in range(n):
        a, b = NUMS[(start + i) % 20], NUMS[(start + i * 3 + 5) % 20]
        if topic == "add":
            out.append(f"عند جمع العدد {a} مع العدد {b} نحصل على المجموع {a + b} في دفتر التدريب رقم {start + i}.")
        else:
            hi, lo = max(a, b), min(a, b)
            out.append(f"عند طرح العدد {lo} من العدد {hi} نحصل على الفرق {hi - lo} في كراسة التمارين رقم {start + i}.")
    return out


def make_book_pdf(path, pages=8, per_page=8):
    body = []
    for p in range(pages):
        topic = "add" if p < pages // 2 else "sub"
        title = "الدرس الأول: الجمع" if topic == "add" else "الدرس الثاني: الطرح"
        sents = book_sentences(topic, p * per_page, per_page)
        body.append(f"<section style='page-break-after:always'><h2>{html.escape(title)}</h2><p>{' '.join(html.escape(s) for s in sents)}</p>"
                    f"<p>تدريب مختبر الصفحة {p + 1} من الكتاب التجريبي المخصص للاختبار الآلي فقط.</p></section>")
    doc = ("<html dir='rtl' lang='ar'><head><meta charset='utf-8'></head><body style=\"font-family:'DejaVu Sans';font-size:14px\">"
           + "".join(body) + "</body></html>")
    hp = path + ".html"
    with open(hp, "w", encoding="utf-8") as f:
        f.write(doc)
    subprocess.run(["google-chrome", "--headless=new", "--no-sandbox", "--disable-gpu", f"--print-to-pdf={path}",
                    "--no-pdf-header-footer", "file://" + hp], capture_output=True, timeout=120)
    assert os.path.exists(path) and os.path.getsize(path) > 1000
    return path
