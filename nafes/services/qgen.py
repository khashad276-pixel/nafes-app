"""محرك توليد أسئلة محلي (دون ذكاء اصطناعي سحابي) يعتمد حصريًا على نصوص المصدر المعتمد.

كل سؤال يُولَّد من جملة موجودة فعلًا في صفحة المصدر، ويحمل رقم الصفحة والجملة الأصلية (excerpt).
لا يُضاف أي محتوى من خارج المصدر؛ وإذا لم يكفِ المحتوى يعيد المحرك أقل مما طُلب ويوضح السبب.
الأنواع: mcq (اختيار من متعدد: إكمال الفراغ)، truefalse (صح/خطأ بتبديل المصطلح)، blank (أكمل الفراغ كتابةً).
"""
import random
import re

from .textutil import STOP, fold, sentences, words

MIN_WORDS, MAX_WORDS = 6, 28
NUM_RE = re.compile(r"[0-9٠-٩]+(?:[.,٫][0-9٠-٩]+)?")


def _join_lines(text):
    t = (text or "").replace("\n\n", "¶").replace("\n", " ").replace("¶", "\n")
    return t


def _difficulty(sentence, answer):
    n = len(words(sentence))
    if NUM_RE.fullmatch(answer.strip()):
        return "easy" if n <= 14 else "medium"
    L = len(answer)
    if L <= 5 and n <= 14:
        return "easy"
    if L >= 8 and n >= 16:
        return "hard"
    return "medium"


def _content_words(sentence):
    out = []
    for w in words(sentence):
        f = fold(w)
        if len(f) >= 4 and f not in STOP and not f.isdigit():
            out.append(w)
    return out


def build_candidates(pages):
    """pages: [(page_no, text)] -> قائمة عناصر خام."""
    sents = []
    for pno, text in pages:
        for s in sentences(_join_lines(text)):
            wc = len(words(s))
            if MIN_WORDS <= wc <= MAX_WORDS and not s.strip().endswith("؟") and "?" not in s:
                sents.append((pno, s))
    pool_words = {}
    pool_nums = set()
    for _, s in sents:
        for w in _content_words(s):
            pool_words.setdefault(fold(w), w)
        for m in NUM_RE.findall(s):
            pool_nums.add(m)
    items = []
    for pno, s in sents:
        sent_fold = fold(s)
        keys = []
        for m in NUM_RE.finditer(s):
            keys.append(("num", m.group(0), m.start()))
        cw = [w for w in _content_words(s) if sent_fold.count(fold(w)) == 1]
        if cw:
            best = max(cw, key=lambda w: len(w))
            keys.append(("word", best, s.find(best)))
        for kind, ans, pos in keys[:2]:
            if pos < 0:
                continue
            stem = s[:pos] + "________" + s[pos + len(ans):]
            if kind == "num":
                distract = [n for n in pool_nums if fold(n) != fold(ans)]
            else:
                distract = [w for f, w in pool_words.items() if f != fold(ans) and f not in sent_fold and abs(len(f) - len(fold(ans))) <= 3]
            items.append({"page_no": pno, "excerpt": s, "stem": stem, "answer": ans, "kind": kind,
                          "distractors": sorted(set(distract)), "difficulty": _difficulty(s, ans)})
    return items


def _make_question(item, qtype, rng):
    d = item["distractors"]
    if qtype == "mcq":
        if len(d) < 3:
            return None
        opts = rng.sample(d, 3) + [item["answer"]]
        rng.shuffle(opts)
        return {"qtype": "mcq", "stem": "أكمل الفراغ:\n" + item["stem"], "options": opts, "answer": item["answer"]}
    if qtype == "truefalse":
        if not d:
            return None
        if rng.random() < 0.5:
            return {"qtype": "truefalse", "stem": "صح أم خطأ:\n" + item["excerpt"], "options": ["صح", "خطأ"], "answer": "صح"}
        wrong = rng.choice(d)
        stem = item["stem"].replace("________", wrong)
        return {"qtype": "truefalse", "stem": "صح أم خطأ:\n" + stem, "options": ["صح", "خطأ"], "answer": "خطأ"}
    if qtype == "blank":
        return {"qtype": "blank", "stem": "أكمل الفراغ:\n" + item["stem"], "options": None, "answer": item["answer"]}
    return None


def generate(pages, count=None, types=("mcq",), mix=None, seed=1, existing_stems=()):
    """يعيد (questions, report).
    count=None → كل ما يسمح به المحتوى. mix={'easy':40,'medium':40,'hard':20} يجب أن يجمع 100."""
    if mix:
        if set(mix) - {"easy", "medium", "hard"} or sum(mix.values()) != 100:
            raise ValueError("نسب الصعوبة يجب أن يكون مجموعها 100%")
    rng = random.Random(seed)
    seen = {fold(s) for s in existing_stems}
    made = []
    for item in build_candidates(pages):
        qtype = types[len(made) % len(types)]
        q = _make_question(item, qtype, rng)
        if q is None:  # جرّب نوعًا آخر مسموحًا به
            for alt in types:
                q = _make_question(item, alt, rng)
                if q:
                    break
        if q is None:
            continue
        key = fold(q["stem"])
        if key in seen:
            continue
        seen.add(key)
        q.update({"page_no": item["page_no"], "excerpt": item["excerpt"], "difficulty": item["difficulty"]})
        made.append(q)
    available = {k: sum(1 for q in made if q["difficulty"] == k) for k in ("easy", "medium", "hard")}
    report = {"available": len(made), "available_by_difficulty": available, "requested": count, "shortage": None}
    if count is None:
        return made, report
    if mix:
        chosen, short = [], {}
        for k, pct in mix.items():
            want = round(count * pct / 100)
            pool = [q for q in made if q["difficulty"] == k]
            chosen += pool[:want]
            if len(pool) < want:
                short[k] = want - len(pool)
        report["shortage"] = short or None
        return chosen, report
    if count > len(made):
        report["shortage"] = {"total": count - len(made)}
    return made[:count], report
