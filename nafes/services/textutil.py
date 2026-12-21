"""أدوات النص العربي: تطبيع، إزالة التشكيل، تحويل الأرقام، أدوات المطابقة."""
import re
import unicodedata

_BIDI = dict.fromkeys(list(range(0x200E, 0x2010)) + list(range(0x202A, 0x202F)) + list(range(0x2066, 0x206A)) + [0xFEFF, 0x200B, 0x200C, 0x200D])
_TASHKEEL = re.compile("[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED\u0640]")
_AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")


def clean_extracted(text):
    """تنظيف نص مستخرج من PDF: إزالة محارف الاتجاه، NFKC (يفك أشكال العرض)، توحيد المسافات."""
    if not text:
        return ""
    t = unicodedata.normalize("NFKC", text).translate(_BIDI)
    t = t.replace("\r", "\n").replace("\f", "\n")
    t = re.sub(r"[ \t\u00a0]+", " ", t)
    t = re.sub(r"\n{3,}", "\n\n", t)
    return t.strip()


def fold(text):
    """تطبيع للمطابقة: بدون تشكيل، توحيد الألف والياء والهاء، أرقام لاتينية، مسافات مفردة."""
    t = unicodedata.normalize("NFKC", text or "").translate(_BIDI)
    t = _TASHKEEL.sub("", t)
    t = t.translate(_AR_DIGITS)
    t = t.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا").replace("ى", "ي").replace("ة", "ه")
    t = re.sub(r"\s+", " ", t)
    return t.strip().lower()


def contains_excerpt(page_text, excerpt):
    ex = fold(excerpt)
    return len(ex) >= 8 and ex in fold(page_text)


STOP = set(fold(w) for w in """في من على الى إلى عن ان أن إن اذا إذا هو هي هذا هذه ذلك تلك التي الذي الذين كان كانت يكون
 ما لا لم لن قد كل بين مع او أو ثم حتى عند بعد قبل هناك هنا و ب ك ل ثم كما لكن اي أي ماذا كيف لماذا هل يمكن""".split())


def sentences(text):
    parts = re.split(r"(?<=[.!؟?!۔])\s+|\n+", text or "")
    return [p.strip() for p in parts if p and p.strip()]


def words(text):
    return re.findall(r"[\w\u0600-\u06FF]+", text or "")


def to_number(s):
    t = (s or "").strip().translate(_AR_DIGITS).replace("٫", ".").replace("٬", "").replace(",", "")
    try:
        return float(t)
    except ValueError:
        return None


def answers_equal(given, expected, qtype):
    if given is None:
        return False
    if qtype == "numeric":
        a, b = to_number(str(given)), to_number(str(expected))
        return a is not None and b is not None and abs(a - b) < 1e-9
    if qtype in ("mcq", "truefalse"):
        return str(given).strip() == str(expected).strip()
    return fold(str(given)) == fold(str(expected))
