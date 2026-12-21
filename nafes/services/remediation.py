"""الخطط العلاجية وقياس الأثر.

المحتوى كله من المصدر المعتمد وبنك الأسئلة المعتمد فقط:
  - الشرح: مقتطفات من صفحات الدرس في الكتاب (بأرقامها) دون تأليف نص من خارجه.
  - الأمثلة المحلولة: أسئلة معتمدة لم تُستخدم في الاختبار القبلي، مع إجابتها ومقتطف المصدر.
  - التدريب + أسئلة قياس التقدم (≤5) + البعدي + المتابعة: أسئلة جديدة لا تتكرر بين المراحل ولا مع القبلي.
إذا لم تكفِ الأسئلة المعتمدة تُسجَّل النواقص صراحةً في الخطة ولا يُختلق شيء.
"""
import json

from .. import db as dbm
from ..share import make_token
from .analysis import MASTERED, WEAK, pct
from .textutil import sentences

MAX_SET = 5


def _used_question_ids(repo, student_id, skill_id):
    """أسئلة المهارة التي رآها الطالب سابقًا (في أي اختبار أُجري) أو حُجزت في خطط سابقة."""
    used = set()
    for a in repo.where("attempts", "student_id=?", (student_id,)):
        for x in repo.where("answers", "attempt_id=?", (a["id"],)):
            if x["skill_id"] == skill_id:
                used.add(x["question_id"])
    for p in repo.where("remediation_plans", "student_id=? AND skill_id=?", (student_id, skill_id)):
        c = json.loads(p["content"])
        for k in ("examples", "training", "check", "post", "followup"):
            used.update(c.get(k, []))
    return used


def _explanation(repo, skill_id):
    sk = repo.get("skills", skill_id)
    lesson = repo.get("lessons", sk["lesson_id"]) if sk else None
    if not lesson or not lesson["source_id"] or not lesson["page_from"]:
        return {"passages": [], "note": "لم تُحدَّد صفحات الدرس في المكتبة؛ لا يمكن اقتباس شرح من الكتاب."}
    pages = repo.where("source_pages", "source_id=? AND status='ok' AND page_no BETWEEN ? AND ?",
                       (lesson["source_id"], lesson["page_from"], lesson["page_to"] or lesson["page_from"]), order="page_no")
    passages = []
    for p in pages:
        t = " ".join((p["text"] or "").split())
        ss = sentences(t)
        # الجمل التي تحوي اسم المهارة أولًا ثم أول جمل الصفحة
        key = (sk["name"] or "").strip()
        hits = [s for s in ss if key and key in s][:2] or ss[:2]
        for s in hits:
            passages.append({"page_no": p["page_no"], "text": s})
        if len(passages) >= 6:
            break
    return {"passages": passages[:6], "note": None}


def _pick(pool, n):
    out, pool[:] = pool[:n], pool[n:]
    return out


def create_plan(repo, user_id, student, skill_id, pre_exam, pre_pct, node_role="central"):
    existing = repo.where("remediation_plans", "student_id=? AND skill_id=? AND pre_exam_id=?", (student["id"], skill_id, pre_exam["id"]))
    if existing:
        return existing[0]["id"]
    sk = repo.get("skills", skill_id)
    lesson = repo.get("lessons", sk["lesson_id"])
    unit = repo.get("units", lesson["unit_id"])
    used = _used_question_ids(repo, student["id"], skill_id)
    cand = [q for q in repo.where("questions", "skill_id=? AND status='approved'", (skill_id,), order="rowid") if q["id"] not in used]
    by = {"easy": [], "medium": [], "hard": []}
    for q in cand:
        by[q["difficulty"]].append(q)
    # أولوية التخصيص: البعدي ثم المتابعة (لسلامة القياس)، ثم قياس التقدم، فالتدريب، فالأمثلة
    ordered = by["easy"] + by["medium"] + by["hard"]
    pool = ordered[:]
    post = _pick(pool, MAX_SET)
    followup = _pick(pool, MAX_SET)
    check = _pick(pool, MAX_SET)
    training = _pick(pool, MAX_SET)
    examples = []
    for d in ("easy", "medium", "hard"):
        for q in list(pool):
            if q["difficulty"] == d:
                examples.append(q)
                pool.remove(q)
                break
    need = {"post": MAX_SET - len(post), "followup": MAX_SET - len(followup), "check": MAX_SET - len(check),
            "training": MAX_SET - len(training), "examples": 3 - len(examples)}
    shortage = {k: v for k, v in need.items() if v > 0}
    content = {
        "skill": sk["name"], "lesson": lesson["name"], "unit": unit["name"], "grade": unit["grade"], "subject": unit["subject"],
        "explanation": _explanation(repo, skill_id),
        "examples": [q["id"] for q in examples], "training": [q["id"] for q in training], "check": [q["id"] for q in check],
        "post": [q["id"] for q in post], "followup": [q["id"] for q in followup],
        "shortage": shortage or None,
        "shortage_note": ("عدد الأسئلة المعتمدة الجديدة لهذه المهارة لا يكفي لإكمال كل مراحل الخطة؛ أضف/اعتمد أسئلة إضافية من المصدر. "
                          "لم تُختلق أسئلة بديلة.") if shortage else None,
    }
    pid = repo.insert("remediation_plans", {"student_id": student["id"], "skill_id": skill_id, "pre_exam_id": pre_exam["id"],
                                            "pre_pct": pre_pct, "content": json.dumps(content, ensure_ascii=False),
                                            "status": "active", "created_by": user_id})
    # اختبارات الخطة: تدريب/قياس، بعدي، متابعة — مقيدة بالطالب نفسه
    for phase, key in (("training", "training"), ("post", "post"), ("followup", "followup")):
        qids = (content["training"] + content["check"]) if phase == "training" else content[key]
        if not qids:
            continue
        eid = repo.insert("exams", {"title": f"{ {'training':'تدريب علاجي','post':'اختبار بعدي','followup':'اختبار متابعة'}[phase] } – {sk['name']}",
                                    "kind": "subject", "grade": unit["grade"], "term": unit["term"], "subject": unit["subject"],
                                    "owner_id": user_id, "status": "published" if node_role == "central" else "pending_publish",
                                    "share_token": make_token(), "published_at": dbm.now_iso(), "phase": phase, "plan_id": pid,
                                    "class_id": student["class_id"]})
        for i, qid in enumerate(qids):
            q = repo.get("questions", qid)
            src = repo.get("sources", q["source_id"])
            repo.insert("exam_questions", {"exam_id": eid, "question_id": qid, "subject": unit["subject"], "ord": i,
                                           "source_id": q["source_id"], "source_version": src["source_version"]})
        content[f"{phase}_exam_id"] = eid
    repo.update("remediation_plans", pid, {"content": json.dumps(content, ensure_ascii=False)})
    repo.audit(user_id, "create_plan", "remediation_plans", pid, {"student": student["id"], "skill": skill_id, "shortage": shortage or None})
    return pid


def plan_public(repo, plan, include_answers=False):
    c = json.loads(plan["content"])
    qs = {}

    def q_out(qid, answers):
        q = repo.get("questions", qid)
        d = {"id": q["id"], "stem": q["stem"], "qtype": q["qtype"], "difficulty": q["difficulty"],
             "options": json.loads(q["options"]) if q["options"] else None}
        if answers:
            d.update({"answer": q["answer"], "page_no": q["page_no"], "excerpt": q["excerpt"]})
        return d
    out = dict(c)
    out["examples"] = [q_out(x, True) for x in c["examples"]]
    out["training"] = [q_out(x, include_answers) for x in c["training"]]
    out["check"] = [q_out(x, include_answers) for x in c["check"]]
    out.pop("post", None)
    out.pop("followup", None)  # لا تُكشف أسئلة القياس
    return out


def update_impact(repo, attempt, exam, final_pct):
    """يُستدعى عند تسليم اختبار بعدي أو متابعة: يحسب الأثر والتوصية."""
    plan = repo.get("remediation_plans", exam["plan_id"])
    if not plan:
        return
    data = {}
    if exam["phase"] == "post":
        data["post_pct"] = final_pct
    elif exam["phase"] == "followup":
        data["followup_pct"] = final_pct
    else:
        return
    post = data.get("post_pct", plan["post_pct"])
    follow = data.get("followup_pct", plan["followup_pct"])
    data["recommendation"] = recommend(plan["pre_pct"], post, follow)
    if post is not None and follow is not None:
        data["status"] = "completed"
    repo.update("remediation_plans", plan["id"], data)
    repo.audit(None, "impact_update", "remediation_plans", plan["id"], {"phase": exam["phase"], "pct": final_pct})


def recommend(pre, post, follow):
    if post is None:
        return None
    gain = round(post - pre, 2)
    if gain <= 0:
        r = f"لم يحدث تحسن (التغير {gain} نقطة مئوية): يُوصى بإعادة التدريب مع دعم مباشر من المعلم، ومراجعة طريقة الشرح، قبل الانتقال."
    elif post >= MASTERED:
        r = f"تحسن بمقدار {gain} نقطة مئوية وبلغ مستوى الإتقان: يُوصى بالانتقال إلى المهارة التالية."
    elif post >= WEAK:
        r = f"تحسن بمقدار {gain} نقطة مئوية لكنه لم يبلغ الإتقان بعد: يُوصى بإعادة تدريب قصيرة ثم قياس آخر."
    else:
        r = f"تحسن محدود ({gain} نقطة مئوية) والمستوى ما زال دون المطلوب: يُوصى بإعادة التدريب ودعم فردي."
    if follow is not None:
        drop = round(post - follow, 2)
        if drop >= 10:
            r += f" اختبار المتابعة أظهر تراجعًا قدره {drop} نقطة عن البعدي: يُوصى بمراجعة دورية للمهارة."
        else:
            r += f" اختبار المتابعة المؤجل ({follow}٪) يؤكد ثبات التعلم."
    return r


def impact_table(repo, plan):
    return {"pre_pct": plan["pre_pct"], "post_pct": plan["post_pct"], "followup_pct": plan["followup_pct"],
            "improvement_points": None if plan["post_pct"] is None else round(plan["post_pct"] - plan["pre_pct"], 2),
            "followup_change_points": None if plan["followup_pct"] is None or plan["post_pct"] is None else round(plan["followup_pct"] - plan["post_pct"], 2),
            "recommendation": plan["recommendation"]}
