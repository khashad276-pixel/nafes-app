"""المزامنة (Local-First): سجل تغييرات، دفع/سحب بدفعات، معالجة التعارض، استئناف بعد الانقطاع.

القواعد:
  * كل صف له id فريد (UUID) وversion وupdated_at وorigin_node. تطبيق الصف نفسه مرتين لا يكرره.
  * التعارض: الأعلى version يفوز؛ عند التساوي مع اختلاف المحتوى يفوز الأحدث updated_at ثم الأكبر origin_node
    (حتمي على الطرفين فيتقاربان)، ويُحفظ الصف الخاسر في sync_conflicts.
  * لا يُعدّ الصف متزامنًا إلا بعد ack من الخادم؛ مؤشر الدفع لا يتقدم إلا بعد التأكيد.
  * البيانات المحلية لا تُحذف بعد الرفع.
  * عزل المدارس: رمز المزامنة مرتبط بمدرسة؛ يُرفض أي صف لمدرسة أخرى ولا يُسلَّم صف من مدرسة أخرى.
"""
import hashlib
import json
import os
import urllib.error
import urllib.request

from .. import db as dbm

BATCH = 200
META = {"id", "school_id", "version", "updated_at", "deleted", "origin_node"}
SHARED_TABLES = {"curriculum_matrix"}     # مشتركة بين المدارس (قراءة فقط لغير مسؤول نافس)


class SyncError(Exception):
    pass


def _cols(con, table, cache={}):  # noqa: B006
    key = (id(con), table)
    if key not in cache:
        cache[key] = set(dbm.table_columns(con, table))
    return cache[key]


def _row_content(row):
    return json.dumps({k: v for k, v in row.items() if k not in ("updated_at", "origin_node")}, sort_keys=True, ensure_ascii=False)


def apply_row(con, table, row, node_role, local_node):
    """يطبق صفًا واردًا. يعيد 'applied' | 'ignored' | 'conflict_won' | 'conflict_lost'."""
    cols = dbm.table_columns(con, table)
    row = {k: v for k, v in row.items() if k in cols}
    cur = con.execute(f"SELECT * FROM {table} WHERE id=?", (row["id"],)).fetchone()
    result = "applied"
    if cur:
        cur = dict(cur)
        if row["version"] < cur["version"]:
            if _row_content(row) != _row_content(cur) and row.get("origin_node") != cur.get("origin_node"):
                _conflict(con, table, row, cur["version"])
                return "conflict_lost"
            return "ignored"
        if row["version"] == cur["version"]:
            if _row_content(row) == _row_content(cur):
                return "ignored"
            incoming_wins = (row["updated_at"], row.get("origin_node") or "") > (cur["updated_at"], cur.get("origin_node") or "")
            if not incoming_wins:
                _conflict(con, table, row, cur["version"])
                return "conflict_lost"
            _conflict(con, table, cur, row["version"])   # القديم المحلي خسر
            result = "conflict_won"
        con.execute(f"DELETE FROM {table} WHERE id=?", (row["id"],))
    names = ",".join(row)
    con.execute(f"INSERT INTO {table}({names}) VALUES({','.join('?' * len(row))})", list(row.values()))
    con.execute("INSERT INTO sync_log(tbl,row_id,version,ts) VALUES(?,?,?,?)", (table, row["id"], row["version"], dbm.now_iso()))
    if node_role == "central" and table == "exams" and row.get("status") == "pending_publish":
        r_ = dbm.Repo(con, row["school_id"])
        r_.update("exams", row["id"], {"status": "published"})
    return result


def _conflict(con, table, losing, winning_version):
    con.execute("INSERT INTO sync_conflicts(id,tbl,row_id,losing_row,winning_version,ts) VALUES(?,?,?,?,?,?)",
                (dbm.new_id(), table, losing["id"], json.dumps(losing, ensure_ascii=False, default=str), winning_version, dbm.now_iso()))


def apply_changes(con, changes, node_role, local_node, school_id=None):
    """يطبق قائمة {tbl,row}. school_id غير None → يفرض العزل ويرفض صفوف مدارس أخرى."""
    acked, rejected, stats = [], [], {"applied": 0, "ignored": 0, "conflicts": 0}
    needs_blobs = []
    for ch in changes:
        t, row = ch.get("tbl"), ch.get("row") or {}
        if t not in dbm.SYNC_TABLES or not row.get("id"):
            rejected.append({"tbl": t, "id": row.get("id"), "reason": "جدول أو معرّف غير صالح"})
            continue
        if school_id is not None:
            ok = (row.get("school_id") == school_id) or (t in SHARED_TABLES and False)
            if not ok:
                rejected.append({"tbl": t, "id": row.get("id"), "reason": "صف لمدرسة غير مصرّح بها"})
                continue
            if t == "users" and row.get("role") == "naafes_admin":
                rejected.append({"tbl": t, "id": row.get("id"), "reason": "لا يُرفع مسؤول المنصة من نسخة مدرسة"})
                continue
        try:
            res = apply_row(con, t, row, node_role, local_node)
        except Exception as e:  # noqa: BLE001
            rejected.append({"tbl": t, "id": row.get("id"), "reason": f"{type(e).__name__}: {e}"})
            continue
        stats["applied" if res in ("applied", "conflict_won") else "ignored"] += 1
        if res.startswith("conflict"):
            stats["conflicts"] += 1
        acked.append({"tbl": t, "id": row["id"], "version": row["version"]})
        if t == "sources" and row.get("file_path"):
            needs_blobs.append({"kind": "sources", "school_id": row["school_id"], "name": row["file_path"]})
        if t == "schools" and row.get("logo_path"):
            needs_blobs.append({"kind": "logos", "school_id": row["id"], "name": row["logo_path"]})
    return {"acked": acked, "rejected": rejected, "stats": stats, "blobs": needs_blobs}


def pending_rows(con, last_seq, node):
    """الصفوف المحلية المعلّقة: آخر تعديل لكل صف كتبته هذه العقدة بعد المؤشر."""
    rows = con.execute("SELECT MAX(seq) seq, tbl, row_id FROM sync_log WHERE seq>? GROUP BY tbl,row_id ORDER BY seq", (last_seq,)).fetchall()
    out = []
    for r in rows:
        if r["tbl"] in SHARED_TABLES:
            continue
        row = con.execute(f"SELECT * FROM {r['tbl']} WHERE id=?", (r["row_id"],)).fetchone()
        if row and row["origin_node"] == node:
            out.append({"seq": r["seq"], "tbl": r["tbl"], "row": dict(row)})
    return out


def state_get(con, k, default=None):
    r = con.execute("SELECT v FROM sync_state WHERE k=?", (k,)).fetchone()
    return r["v"] if r else default


def state_set(con, k, v):
    con.execute("INSERT INTO sync_state(k,v) VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", (k, str(v)))


def pending_count(con):
    node = dbm.node_id(con)
    return len(pending_rows(con, int(state_get(con, "last_push_seq", 0)), node))


def pull_rows(con, school_id, cursor, node_id, limit=BATCH):
    """الصفوف التي تخص مدرسة الرمز بعد المؤشر، دون ما كتبته العقدة الطالبة نفسها."""
    out, last = [], cursor
    q = con.execute("SELECT seq,tbl,row_id FROM sync_log WHERE seq>? ORDER BY seq LIMIT 5000", (cursor,)).fetchall()
    seen = set()
    for r in q:
        last = r["seq"]
        key = (r["tbl"], r["row_id"])
        if key in seen:
            continue
        row = con.execute(f"SELECT * FROM {r['tbl']} WHERE id=?", (r["row_id"],)).fetchone()
        if not row:
            continue
        row = dict(row)
        if row["origin_node"] == node_id:
            continue
        if row["school_id"] != school_id and not (r["tbl"] in SHARED_TABLES):
            continue
        if r["tbl"] == "users" and row["role"] == "naafes_admin":
            continue
        seen.add(key)
        out.append({"tbl": r["tbl"], "row": row})
        if len(out) >= limit:
            break
    more = len(out) >= limit or (last < (con.execute("SELECT COALESCE(MAX(seq),0) m FROM sync_log").fetchone()["m"]))
    return out, last, more


# ------------------------------------------------------------------ عميل المزامنة (العقدة المحلية)
class HttpTransport:
    def __init__(self, base_url, token, timeout=30):
        self.base, self.token, self.timeout = base_url.rstrip("/"), token, timeout

    def request(self, method, path, payload=None, raw=None, headers=None):
        data = raw if raw is not None else (json.dumps(payload).encode("utf-8") if payload is not None else None)
        h = {"X-Sync-Token": self.token, "Content-Type": "application/json" if raw is None else "application/octet-stream"}
        h.update(headers or {})
        req = urllib.request.Request(self.base + path, data=data, method=method, headers=h)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                body = r.read()
                return r.status, body
        except urllib.error.HTTPError as e:
            return e.code, e.read()
        except (urllib.error.URLError, OSError) as e:
            raise SyncError(f"تعذر الاتصال بالخادم المركزي: {e}")


def _json(resp):
    status, body = resp
    try:
        return status, json.loads(body.decode("utf-8")) if body else {}
    except ValueError:
        return status, {}


def sync_once(con, transport, data_dir, node_role="local", school_id=None, max_batches=1000):
    """دورة مزامنة كاملة: رفع المعلّق ثم سحب الجديد. آمنة للتكرار والاستئناف."""
    node = dbm.node_id(con)
    report = {"pushed": 0, "pulled": 0, "conflicts": 0, "rejected": [], "blobs_up": 0, "blobs_down": 0}
    # ---- رفع
    for _ in range(max_batches):
        last = int(state_get(con, "last_push_seq", 0))
        pend = pending_rows(con, last, node)
        if not pend:
            top = con.execute("SELECT COALESCE(MAX(seq),0) m FROM sync_log").fetchone()["m"]
            state_set(con, "last_push_seq", max(last, top))  # لا شيء معلّق (كلها واردة): تقدّم آمن
            break
        batch = pend[:BATCH]
        status, res = _json(transport.request("POST", "/api/sync/push", {"node_id": node, "changes": [{"tbl": b["tbl"], "row": b["row"]} for b in batch]}))
        if status != 200:
            raise SyncError(res.get("error") or f"رفض الخادم الطلب ({status})")
        ack = {(a["tbl"], a["id"], a["version"]) for a in res["acked"]}
        if res["rejected"]:
            report["rejected"] += res["rejected"]
            state_set(con, "last_rejected", json.dumps(res["rejected"], ensure_ascii=False))
            raise SyncError("رفض الخادم بعض السجلات: " + "; ".join(r["reason"] for r in res["rejected"][:3]))
        for b in batch:  # لا نتقدم إلا إذا أُكّد كل صف
            if (b["tbl"], b["row"]["id"], b["row"]["version"]) not in ack:
                raise SyncError("لم يؤكد الخادم كل السجلات")
        report["pushed"] += len(batch)
        report["conflicts"] += res["stats"]["conflicts"]
        for bl in res.get("blobs", []):
            report["blobs_up"] += _upload_blob(transport, data_dir, bl)
        state_set(con, "last_push_seq", max(b["seq"] for b in batch))
    # ---- سحب
    for _ in range(max_batches):
        cur = int(state_get(con, "pull_cursor", 0))
        status, res = _json(transport.request("POST", "/api/sync/pull", {"node_id": node, "cursor": cur}))
        if status != 200:
            raise SyncError(res.get("error") or f"رفض الخادم الطلب ({status})")
        out = apply_changes(con, res["changes"], node_role, node)
        if out["rejected"]:
            raise SyncError("تعذر تطبيق سجلات واردة: " + "; ".join(r["reason"] for r in out["rejected"][:3]))
        report["pulled"] += out["stats"]["applied"]
        report["conflicts"] += out["stats"]["conflicts"]
        for bl in out["blobs"]:
            report["blobs_down"] += _download_blob(transport, data_dir, bl)
        state_set(con, "pull_cursor", res["cursor"])
        if not res["more"]:
            break
    # ما استُلم من الخادم لا يُدفع ثانية
    top = con.execute("SELECT COALESCE(MAX(seq),0) m FROM sync_log").fetchone()["m"]
    if not pending_rows(con, int(state_get(con, "last_push_seq", 0)), node):
        state_set(con, "last_push_seq", top)
    state_set(con, "last_sync_at", dbm.now_iso())
    return report


def _blob_path(data_dir, bl):
    return os.path.join(data_dir, bl["kind"], *( [bl["school_id"]] if bl["kind"] == "sources" else []), os.path.basename(bl["name"]))


def _upload_blob(transport, data_dir, bl):
    p = _blob_path(data_dir, bl)
    if not os.path.exists(p):
        return 0
    status, _ = _json(transport.request("GET", f"/api/sync/blob/{bl['kind']}/{bl['school_id']}/{os.path.basename(bl['name'])}?exists=1"))
    if status == 200:
        return 0
    with open(p, "rb") as f:
        status, res = _json(transport.request("PUT", f"/api/sync/blob/{bl['kind']}/{bl['school_id']}/{os.path.basename(bl['name'])}", raw=f.read()))
    if status != 200:
        raise SyncError("تعذر رفع ملف المصدر")
    return 1


def _download_blob(transport, data_dir, bl):
    p = _blob_path(data_dir, bl)
    if os.path.exists(p):
        return 0
    status, body = transport.request("GET", f"/api/sync/blob/{bl['kind']}/{bl['school_id']}/{os.path.basename(bl['name'])}")
    if status != 200:
        return 0
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "wb") as f:
        f.write(body)
    return 1


def blob_ok(kind, name, data):
    """ملفات المصادر تُسمّى sha256+ext؛ نتحقق أن المحتوى يطابق الاسم."""
    if kind == "sources":
        return hashlib.sha256(data).hexdigest() == os.path.splitext(name)[0]
    return True
