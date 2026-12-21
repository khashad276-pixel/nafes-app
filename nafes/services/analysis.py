"""التصحيح، التقدير، إتقان المهارات، أنماط الأخطاء، وملف تحليل الطالب."""
import json

from .. import db as dbm
from .textutil import answers_equal, to_number

MASTERED = 80.0     # متقن
WEAK = 60.0         # دون هذه النسبة تُعدّ المهارة بحاجة إلى دعم وتُنشأ لها خطة علاجية

BANDS = [(95, "ممتاز +"), (90, "ممتاز"), (86, "جيد جدًا +"), (80, "جيد جدًا"), (76, "جيد +"),
         (70, "جيد"), (66, "مقبول +"), (50, "مقبول")]


def grade_label(pct):
    """يُقرَّب مجموع النسبة لأقرب عدد صحيح (النصف للأعلى) ثم يُطبَّق جدول التقدير المعتمد."""
    p = int(float(pct) + 0.5)
    for lo, label in BANDS:
        if p >= lo:
            return label
    return "ضعيف"


def mastery_level(pct):
    if pct >= MASTERED:
        return "متقن"
    if pct >= WEAK:
        return "قريب من الإتقان"
    return "يحتاج إلى دعم"


def pct(c, t):
    return round(100.0 * c / t, 2) if t else 0.0


# ---------------------------------------------------------------- التصحيح
def grade_submission(repo, attempt, given_map):
    """يصحح الإجابات في الخادم ويخزنها. لا يثق بأي نتيجة من العميل."""
    eqs = repo.where("exam_questions", "exam_id=?", (attempt["exam_id"],), order="ord")
    total = 0
    for eq in eqs:
        q = repo.get("questions", eq["question_id"])
        if not q:
            continue
        given = given_map.get(eq["question_id"])
        if isinstance(given, str):
            given = given.strip() or None
        ok = answers_equal(given, q["answer"], q["qtype"]) if given is not None else False
        repo.insert("answers", {"attempt_id": attempt["id"], "question_id": q["id"], "subject": eq["subject"],
                                "skill_id": q["skill_id"], "given": None if given is None else str(given), "correct": 1 if ok else 0})
        total += 1
    return total


def attempt_scores(repo, attempt_id):
    """نتائج كل مادة بشكل مستقل (لا تُخلط المواد)."""
    ans = repo.where("answers", "attempt_id=?", (attempt_id,))
    subj = {}
    for a in ans:
        d = subj.setdefault(a["subject"], {"correct": 0, "total": 0, "skills": {}})
        d["total"] += 1
        d["correct"] += a["correct"]
        sk = d["skills"].setdefault(a["skill_id"], {"correct": 0, "total": 0})
        sk["total"] += 1
        sk["correct"] += a["correct"]
    out = {}
    for s, d in subj.items():
        p = pct(d["correct"], d["total"])
        out[s] = {"correct": d["correct"], "total": d["total"], "pct": p, "grade": grade_label(p),
                  "skills": {k: {**v, "pct": pct(v["correct"], v["total"]), "level": mastery_level(pct(v["correct"], v["total"]))}
                             for k, v in d["skills"].items()}}
    return out


def error_pattern(q, given):
    if given is None or str(given).strip() == "":
        return "unanswered"
    if q["qtype"] == "numeric":
        a, b = to_number(str(given)), to_number(q["answer"])
        if a is None:
            return "invalid_number"
        if b is not None:
            if abs(abs(a - b) - 1) < 1e-9:
                return "off_by_one"
            if a == -b and b != 0:
                return "sign_error"
            if str(int(a)) == str(int(b))[::-1] and a == int(a) and b == int(b) and len(str(int(b))) > 1:
                return "reversed_digits"
    return "wrong_choice"


PATTERN_LABELS = {"unanswered": "ترك السؤال دون إجابة", "invalid_number": "إجابة غير رقمية",
                  "off_by_one": "خطأ بفارق واحد (غالبًا خطأ حسابي بسيط)", "sign_error": "خلط في الإشارة",
                  "reversed_digits": "قلب ترتيب الأرقام", "wrong_choice": "اختيار/كتابة إجابة غير صحيحة"}


# ---------------------------------------------------------------- الدُفعات والاعتماد
def stage_for(repo, exam, class_row):
    from ..scope import stage_of_grade
    g_ = (class_row or {}).get("grade") or exam.get("grade")
    return stage_of_grade(repo.con, g_) if g_ else None


def ensure_batches(repo, exam, student):
    """ينشئ دفعة نتائج لكل (مادة × فصل) عند أول تسليم. للاختبارات القبلية فقط."""
    cls = repo.get("classes", student["class_id"]) if student["class_id"] else None
    subjects = sorted({eq["subject"] for eq in repo.where("exam_questions", "exam_id=?", (exam["id"],))})
    out = []
    for sub in subjects:
        found = repo.where("result_batches", "exam_id=? AND subject=? AND class_id IS ?", (exam["id"], sub, student["class_id"]))
        if found:
            out.append(found[0])
            continue
        teacher_id = None
        if exam["kind"] == "subject":
            teacher_id = exam["owner_id"]
        elif cls:
            asg = repo.where("teacher_assignments", "class_id=? AND subject=?", (cls["id"], sub))
            teacher_id = asg[0]["teacher_id"] if asg else None
        bid = repo.insert("result_batches", {"exam_id": exam["id"], "subject": sub, "class_id": student["class_id"],
                                             "teacher_id": teacher_id, "status": "review", "stage": stage_for(repo, exam, cls)})
        out.append(repo.get("result_batches", bid))
    return out


def revert_if_approved(repo, batches, reason):
    for b in batches:
        if b["status"] in ("teacher_approved", "complete"):
            repo.update("result_batches", b["id"], {"status": "review", "teacher_approved_by": None, "teacher_approved_at": None,
                                                    "counselor_confirmed_by": None, "counselor_confirmed_at": None})
            repo.audit(None, "approval_revoked", "result_batches", b["id"], {"reason": reason})


def batch_for_attempt(repo, attempt, subject):
    st = repo.get("students", attempt["student_id"])
    r = repo.where("result_batches", "exam_id=? AND subject=? AND class_id IS ?", (attempt["exam_id"], subject, st["class_id"] if st else None))
    return r[0] if r else None


# ---------------------------------------------------------------- ملف تحليل الطالب
def student_profile(repo, student_id, allowed_statuses=None):
    """allowed_statuses=None → كل الحالات (للمعلم صاحب الفصل). وإلا تُعرض الدفعات بتلك الحالات فقط."""
    st = repo.get("students", student_id)
    if not st:
        return None
    attempts = [a for a in repo.where("attempts", "student_id=? AND status='submitted'", (student_id,), order="submitted_at")]
    exams = {e["id"]: e for e in repo.list("exams")}
    questions = {q["id"]: q for q in repo.list("questions")}
    skills = {s["id"]: s for s in repo.list("skills")}
    timeline, subjects, wrong, patterns = [], {}, [], {}
    for a in attempts:
        ex = exams.get(a["exam_id"])
        if not ex or ex["phase"] != "pre":
            continue
        scores = attempt_scores(repo, a["id"])
        ans = repo.where("answers", "attempt_id=?", (a["id"],))
        for sub, sc in scores.items():
            b = batch_for_attempt(repo, a, sub)
            status = b["status"] if b else "review"
            if allowed_statuses is not None and status not in allowed_statuses:
                continue
            timeline.append({"exam_id": ex["id"], "exam": ex["title"], "subject": sub, "date": a["submitted_at"],
                             "pct": sc["pct"], "grade": sc["grade"], "approval": status})
            sd = subjects.setdefault(sub, {"skills": {}})
            for sk_id, v in sc["skills"].items():
                sk = skills.get(sk_id)
                sd["skills"][sk_id] = {"skill": sk["name"] if sk else sk_id, "pct": v["pct"], "level": v["level"],
                                       "correct": v["correct"], "total": v["total"], "exam": ex["title"]}
            for x in ans:
                if x["subject"] != sub or x["correct"]:
                    continue
                q = questions.get(x["question_id"])
                if not q:
                    continue
                pat = error_pattern(q, x["given"])
                patterns.setdefault(sub, {}).setdefault(pat, 0)
                patterns[sub][pat] += 1
                wrong.append({"subject": sub, "exam": ex["title"], "question": q["stem"], "given": x["given"], "correct": q["answer"],
                              "skill": skills.get(x["skill_id"], {}).get("name"), "page_no": q["page_no"], "pattern": pat,
                              "pattern_label": PATTERN_LABELS[pat]})
    plans = []
    for p in repo.where("remediation_plans", "student_id=?", (student_id,)):
        sk = skills.get(p["skill_id"], {})
        plans.append({"id": p["id"], "skill": sk.get("name"), "status": p["status"], "pre_pct": p["pre_pct"], "post_pct": p["post_pct"],
                      "followup_pct": p["followup_pct"],
                      "improvement_points": None if p["post_pct"] is None else round(p["post_pct"] - p["pre_pct"], 2),
                      "recommendation": p["recommendation"]})
    for sub, d in subjects.items():
        vals = list(d["skills"].values())
        d["mastered"] = [v["skill"] for v in vals if v["level"] == "متقن"]
        d["needs_support"] = [v["skill"] for v in vals if v["level"] != "متقن"]
        d["skills"] = vals
    return {"student": {"id": st["id"], "full_name": st["full_name"], "class_id": st["class_id"]}, "timeline": timeline,
            "subjects": subjects, "wrong_questions": wrong, "error_patterns": {s: {PATTERN_LABELS[k]: v for k, v in d.items()} for s, d in patterns.items()},
            "plans": plans}


def class_summary(repo, exam_id, subject, class_id):
    students = [s for s in repo.where("students", "class_id=?", (class_id,), order="full_name")]
    rows = []
    for s in students:
        att = repo.where("attempts", "exam_id=? AND student_id=? AND status='submitted'", (exam_id, s["id"]))
        if not att:
            rows.append({"student_id": s["id"], "name": s["full_name"], "submitted": False})
            continue
        sc = attempt_scores(repo, att[0]["id"]).get(subject)
        if sc:
            rows.append({"student_id": s["id"], "name": s["full_name"], "submitted": True, "pct": sc["pct"], "grade": sc["grade"],
                         "correct": sc["correct"], "total": sc["total"], "skills": sc["skills"]})
    done = sorted([r for r in rows if r["submitted"]], key=lambda r: -r["pct"])
    rank, last, pos = {}, None, 0
    for i, r in enumerate(done, 1):
        if r["pct"] != last:
            pos, last = i, r["pct"]
        r["rank"] = pos
    skills = {}
    for r in done:
        for k, v in r["skills"].items():
            d = skills.setdefault(k, [0, 0])
            d[0] += v["correct"]
            d[1] += v["total"]
    skill_names = {s["id"]: s["name"] for s in repo.list("skills")}
    skill_rows = [{"skill_id": k, "skill": skill_names.get(k, k), "pct": pct(c, t), "level": mastery_level(pct(c, t))} for k, (c, t) in skills.items()]
    avg = round(sum(r["pct"] for r in done) / len(done), 2) if done else None
    for r in rows:
        r.pop("skills", None)
    return {"students": done + [r for r in rows if not r["submitted"]], "average": avg, "submitted": len(done),
            "total_students": len(students), "skills": sorted(skill_rows, key=lambda x: x["pct"])}
