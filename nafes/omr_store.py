"""تخزين وإدارة نظام الاختبارات بالتظليل الإلكتروني (OMR) وبنك الأسئلة والخطط."""
import json
import sqlite3
import uuid
from datetime import datetime, timezone

# سلسلة الاعتماد التلقائية بناءً على دور المنشئ
APPROVAL_CHAINS = {
    "teacher": ["teacher", "counselor", "naafes_admin", "principal"],
    "counselor": ["counselor", "naafes_admin", "principal"],
    "naafes_admin": ["naafes_admin", "principal"],
    "principal": ["principal"],
}

ROLE_LABELS = {
    "teacher": "المعلم",
    "counselor": "الموجه الطلابي",
    "naafes_admin": "منسق نافس",
    "principal": "مدير المدرسة",
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def init_omr_tables(con: sqlite3.Connection) -> None:
    """إنشاء جداول نظام الاختبارات المستقل (آمن للتكرار)."""
    con.executescript(
        """
        CREATE TABLE IF NOT EXISTS omr_exams (
            id TEXT PRIMARY KEY,
            school_id TEXT NOT NULL,
            title TEXT NOT NULL,
            subject TEXT NOT NULL DEFAULT '',
            grade_name TEXT NOT NULL DEFAULT '',
            class_name TEXT NOT NULL DEFAULT '',
            creator_id TEXT NOT NULL,
            creator_role TEXT NOT NULL,
            images_json TEXT NOT NULL DEFAULT '[]',
            answer_key_json TEXT NOT NULL DEFAULT '{}',
            skills_map_json TEXT NOT NULL DEFAULT '{}',
            approval_chain_json TEXT NOT NULL,
            current_step INTEGER NOT NULL DEFAULT 0,
            status TEXT NOT NULL DEFAULT 'pending',
            approvals_log_json TEXT NOT NULL DEFAULT '[]',
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS omr_question_bank (
            id TEXT PRIMARY KEY,
            school_id TEXT NOT NULL,
            subject TEXT NOT NULL DEFAULT '',
            grade_name TEXT NOT NULL DEFAULT '',
            skill_name TEXT NOT NULL DEFAULT '',
            question_label TEXT NOT NULL DEFAULT '',
            image_url TEXT NOT NULL DEFAULT '',
            correct_option TEXT NOT NULL DEFAULT '',
            source_exam_id TEXT,
            created_by TEXT NOT NULL,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS omr_submissions (
            id TEXT PRIMARY KEY,
            exam_id TEXT NOT NULL,
            school_id TEXT NOT NULL,
            grade_name TEXT NOT NULL DEFAULT '',
            class_name TEXT NOT NULL DEFAULT '',
            student_id TEXT NOT NULL,
            student_name TEXT NOT NULL,
            answers_json TEXT NOT NULL DEFAULT '{}',
            score INTEGER NOT NULL DEFAULT 0,
            total INTEGER NOT NULL DEFAULT 0,
            percent REAL NOT NULL DEFAULT 0,
            skill_results_json TEXT NOT NULL DEFAULT '{}',
            submitted_at TEXT NOT NULL,
            UNIQUE(exam_id, class_name, student_id)
        );

        CREATE TABLE IF NOT EXISTS omr_plans (
            id TEXT PRIMARY KEY,
            exam_id TEXT NOT NULL,
            school_id TEXT NOT NULL,
            grade_name TEXT NOT NULL DEFAULT '',
            class_name TEXT NOT NULL DEFAULT '',
            student_id TEXT NOT NULL,
            student_name TEXT NOT NULL,
            plan_type TEXT NOT NULL,
            target_skills_json TEXT NOT NULL DEFAULT '[]',
            plan_text TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'draft',
            approved_by TEXT,
            approved_at TEXT,
            created_at TEXT NOT NULL
        );
        """
    )
    con.commit()


def create_omr_exam(
    con: sqlite3.Connection,
    *,
    school_id: str,
    title: str,
    subject: str,
    grade_name: str,
    class_name: str,
    creator_id: str,
    creator_role: str,
    images: list[str] | None = None,
    answer_key: dict[str, str] | None = None,
    skills_map: dict[str, str] | None = None,
) -> dict:
    """إنشاء اختبار جديد وضبط سلسلة الاعتماد التلقائية وحفظ الأسئلة في بنك المدرسة."""
    exam_id = uuid.uuid4().hex[:10]
    role = creator_role if creator_role in APPROVAL_CHAINS else "teacher"
    chain = list(APPROVAL_CHAINS[role])
    now = _now()

    # إذا كان المنشئ هو المدير يُعتمد مباشرةً
    if role == "principal":
        status = "approved"
        current_step = len(chain)
        approvals_log = [{"role": role, "by": creator_id, "at": now, "action": "approved"}]
    else:
        # الاعتماد الأول تلقائياً من المنشئ أو ينتظر ضغطة تأكيد (نبدأ بالخطوة التالية للمنشئ)
        status = "pending"
        current_step = 0
        approvals_log = []

    answer_key = answer_key or {}
    skills_map = skills_map or {}
    images = images or []

    con.execute(
        """
        INSERT INTO omr_exams (
            id, school_id, title, subject, grade_name, class_name,
            creator_id, creator_role, images_json, answer_key_json,
            skills_map_json, approval_chain_json, current_step, status,
            approvals_log_json, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            exam_id,
            school_id,
            title.strip(),
            subject.strip(),
            grade_name.strip(),
            class_name.strip(),
            creator_id,
            role,
            json.dumps(images, ensure_ascii=False),
            json.dumps(answer_key, ensure_ascii=False),
            json.dumps(skills_map, ensure_ascii=False),
            json.dumps(chain, ensure_ascii=False),
            current_step,
            status,
            json.dumps(approvals_log, ensure_ascii=False),
            now,
        ),
    )

    # حفظ الأسئلة تلقائياً في بنك المدرسة المرجعي
    for q_num, correct_opt in answer_key.items():
        con.execute(
            """
            INSERT INTO omr_question_bank (
                id, school_id, subject, grade_name, skill_name,
                question_label, image_url, correct_option,
                source_exam_id, created_by, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                uuid.uuid4().hex[:12],
                school_id,
                subject.strip(),
                grade_name.strip(),
                (skills_map.get(str(q_num)) or "").strip(),
                f"{title.strip()} - سؤال {q_num}",
                images[0] if images else "",
                str(correct_opt).strip(),
                exam_id,
                creator_id,
                now,
            ),
        )

    con.commit()
    return {
        "id": exam_id,
        "status": status,
        "approval_chain": chain,
        "current_step": current_step,
        "next_role": chain[current_step] if current_step < len(chain) else None,
    }


def approve_omr_exam(
    con: sqlite3.Connection,
    exam_id: str,
    approver_id: str,
    approver_role: str,
    school_id: str,
) -> dict:
    """اعتماد خطوة واحدة في سلسلة الاعتماد حسب الدور المطلوب حالياً."""
    row = con.execute(
        "SELECT * FROM omr_exams WHERE id = ? AND school_id = ?",
        (exam_id, school_id),
    ).fetchone()
    if not row:
        raise KeyError("الاختبار غير موجود لهذه المدرسة.")

    if row["status"] == "approved":
        return {"id": exam_id, "status": "approved", "message": "الاختبار معتمد مسبقاً."}

    chain = json.loads(row["approval_chain_json"])
    step = int(row["current_step"])
    required_role = chain[step] if step < len(chain) else None

    if approver_role != required_role:
        needed_label = ROLE_LABELS.get(required_role or "", required_role or "")
        raise PermissionError(f"الاعتماد الحالي مطلوب من: {needed_label}")

    log = json.loads(row["approvals_log_json"])
    log.append({"role": approver_role, "by": approver_id, "at": _now(), "action": "approved"})

    next_step = step + 1
    new_status = "approved" if next_step >= len(chain) else "pending"

    con.execute(
        """
        UPDATE omr_exams
        SET current_step = ?, status = ?, approvals_log_json = ?
        WHERE id = ? AND school_id = ?
        """,
        (next_step, new_status, json.dumps(log, ensure_ascii=False), exam_id, school_id),
    )
    con.commit()
    return {
        "id": exam_id,
        "status": new_status,
        "current_step": next_step,
        "next_role": chain[next_step] if next_step < len(chain) else None,
    }


def save_submission_and_draft_plan(
    con: sqlite3.Connection,
    *,
    exam_id: str,
    school_id: str,
    grade_name: str,
    class_name: str,
    student_id: str,
    student_name: str,
    answers: dict[str, str],
) -> dict:
    """تصحيح إجابة الطالب وحفظها معزولة بالفصل وإنشاء مسودة خطة علاجية أو إثرائية."""
    exam = con.execute(
        "SELECT * FROM omr_exams WHERE id = ? AND school_id = ?",
        (exam_id, school_id),
    ).fetchone()
    if not exam:
        raise KeyError("الاختبار غير موجود.")

    answer_key = json.loads(exam["answer_key_json"])
    skills_map = json.loads(exam["skills_map_json"])

    score = 0
    total = len(answer_key)
    skill_stats: dict[str, dict[str, int]] = {}

    for q_num, correct_opt in answer_key.items():
        skill = (skills_map.get(str(q_num)) or "مهارة عامة").strip()
        skill_stats.setdefault(skill, {"correct": 0, "total": 0})
        skill_stats[skill]["total"] += 1
        if str(answers.get(str(q_num), "")).strip() == str(correct_opt).strip():
            score += 1
            skill_stats[skill]["correct"] += 1

    percent = round((score / total) * 100, 1) if total > 0 else 0.0
    now = _now()

    sub_id = uuid.uuid4().hex[:12]
    con.execute(
        """
        INSERT INTO omr_submissions (
            id, exam_id, school_id, grade_name, class_name,
            student_id, student_name, answers_json, score, total,
            percent, skill_results_json, submitted_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(exam_id, class_name, student_id) DO UPDATE SET
            student_name = excluded.student_name,
            answers_json = excluded.answers_json,
            score = excluded.score,
            total = excluded.total,
            percent = excluded.percent,
            skill_results_json = excluded.skill_results_json,
            submitted_at = excluded.submitted_at
        """,
        (
            sub_id,
            exam_id,
            school_id,
            grade_name.strip(),
            class_name.strip(),
            student_id.strip(),
            student_name.strip(),
            json.dumps(answers, ensure_ascii=False),
            score,
            total,
            percent,
            json.dumps(skill_stats, ensure_ascii=False),
            now,
        ),
    )

    # تحديد المهارات الضعيفة (< 70%) أو القوية (>= 90%) لإنشاء مسودة خطة
    weak_skills = [
        s for s, st in skill_stats.items() if st["total"] > 0 and (st["correct"] / st["total"]) < 0.7
    ]
    strong_skills = [
        s for s, st in skill_stats.items() if st["total"] > 0 and (st["correct"] / st["total"]) >= 0.9
    ]

    plan_type = None
    target_skills: list[str] = []
    plan_text = ""

    if percent < 70 or weak_skills:
        plan_type = "remedial"
        target_skills = weak_skills or list(skill_stats.keys())
        plan_text = (
            f"خطة علاجية سريعة للطالب {student_name} في المهارات: "
            + "، ".join(target_skills)
            + ". مراجعة مركزة + تدريب مبسط من بنك أسئلة المدرسة ثم إعادة قياس."
        )
    elif percent >= 90:
        plan_type = "enrichment"
        target_skills = strong_skills or list(skill_stats.keys())
        plan_text = (
            f"خطة إثرائية للطالب المتميز {student_name} لتعزيز الإتقان في: "
            + "، ".join(target_skills)
            + ". تكليف بمسائل تحدٍ متقدمة ومهمة مشاركة زملائه."
        )

    if plan_type:
        con.execute(
            """
            INSERT INTO omr_plans (
                id, exam_id, school_id, grade_name, class_name,
                student_id, student_name, plan_type, target_skills_json,
                plan_text, status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'draft', ?)
            """,
            (
                uuid.uuid4().hex[:12],
                exam_id,
                school_id,
                grade_name.strip(),
                class_name.strip(),
                student_id.strip(),
                student_name.strip(),
                plan_type,
                json.dumps(target_skills, ensure_ascii=False),
                plan_text,
                now,
            ),
        )

    con.commit()
    return {
        "score": score,
        "total": total,
        "percent": percent,
        "skill_results": skill_stats,
        "plan_type": plan_type,
    }
