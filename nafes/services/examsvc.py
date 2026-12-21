"""اختيار أسئلة الاختبار من البنك المعتمد فقط، دون تجاوز المتاح."""
import json
import random

DIFFS = ("easy", "medium", "hard")


def pick(repo, flt, count=None, mix=None, mode=None, seed=7):
    """flt: skill_ids / lesson_ids / unit_ids / subject / grade. يعيد (questions, report)."""
    pool = repo.where("questions", "status='approved'", order="rowid")
    pool = [q for q in pool if (not flt.get("subject") or q["subject"] == flt["subject"]) and (not flt.get("grade") or q["grade"] == flt["grade"])]
    for key, col in (("skill_ids", "skill_id"), ("lesson_ids", "lesson_id"), ("unit_ids", "unit_id")):
        if flt.get(key):
            pool = [q for q in pool if q[col] in set(flt[key])]
    rng = random.Random(seed)
    by = {d: [q for q in pool if q["difficulty"] == d] for d in DIFFS}
    for d in DIFFS:
        rng.shuffle(by[d])
    report = {"available": len(pool), "available_by_difficulty": {d: len(by[d]) for d in DIFFS}, "requested": count, "shortage": None}
    if not pool:
        return [], report
    if mix:
        if set(mix) - set(DIFFS) or sum(mix.values()) != 100:
            raise ValueError("نسب الصعوبة يجب أن يكون مجموعها 100%")
        if count is None:
            raise ValueError("حدّد عدد الأسئلة عند استخدام نسب الصعوبة")
        chosen, short = [], {}
        for d, p in mix.items():
            want = round(count * p / 100)
            chosen += by[d][:want]
            if len(by[d]) < want:
                short[d] = want - len(by[d])
        report["shortage"] = short or None
        return chosen, report
    if mode in DIFFS:
        chosen = by[mode]
    elif mode == "graded":  # متدرج: سهل ثم متوسط ثم صعب بتوزيع متساوٍ تقريبًا
        n = count if count is not None else len(pool)
        per = [n // 3 + (1 if i < n % 3 else 0) for i in range(3)]
        chosen = []
        short = {}
        for d, want in zip(DIFFS, per):
            chosen += by[d][:want]
            if len(by[d]) < want:
                short[d] = want - len(by[d])
        report["shortage"] = short or None
        return chosen, report
    else:
        chosen = by["easy"] + by["medium"] + by["hard"]
        chosen.sort(key=lambda q: pool.index(q))
    if count is not None:
        if count > len(chosen):
            report["shortage"] = {"total": count - len(chosen)}
        chosen = chosen[:count]
    return chosen, report


def order_for_display(qs):
    rank = {d: i for i, d in enumerate(DIFFS)}
    return sorted(qs, key=lambda q: rank[q["difficulty"]])
