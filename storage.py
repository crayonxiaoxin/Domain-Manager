"""SQLite 持久化层：域名台账、通知日志、检查日志、变更快照与异动事件。"""
from __future__ import annotations

import datetime as dt
import json
import sqlite3
import threading
from typing import Any, Dict, List, Optional

from config import DB_PATH, tzinfo

_lock = threading.RLock()

DOMAIN_FIELDS = {
    "domain", "registrar", "hosting_platform", "register_date", "expire_date",
    "ssl_expire_date", "ssl_issuer", "renewal_cost", "currency", "status",
    "group_name", "tags", "notes", "renew_url", "auto_check", "health_status",
    "last_checked", "cost_unknown", "expire_manual", "register_manual", "monitor_mode",
    "remind_days",
}
BOOL_FIELDS = ("auto_check", "cost_unknown", "expire_manual", "register_manual")


CURRENCY_ALIASES = {
    "¥": "CNY", "￥": "CNY", "人民币": "CNY", "元": "CNY", "rmb": "CNY",
    "$": "USD", "美元": "USD", "usd": "USD", "us$": "USD",
    "€": "EUR", "欧元": "EUR", "£": "GBP", "英镑": "GBP",
    "hk$": "HKD", "港币": "HKD", "jpy": "JPY", "日元": "JPY", "jp¥": "JPY",
}


def normalize_currency(value: Any) -> str:
    """币种统一为大写 ISO 代码；空值默认 CNY，未知值原样大写保留。"""
    text = str(value or "").strip()
    if not text:
        return "CNY"
    key = text.lower()
    if key in CURRENCY_ALIASES:
        return CURRENCY_ALIASES[key]
    code = "".join(ch for ch in text.upper() if ch.isalpha())
    return code[:8] or "CNY"


def normalize_monitor_mode(value: Any) -> str:
    """监控范围只保留 full / ssl_only 两种值。"""
    text = str(value or "").strip().lower().replace(" ", "")
    return "ssl_only" if text in ("ssl_only", "ssl", "仅ssl", "ssl证书", "仅证书") else "full"


def normalize_remind_days(value: Any) -> str:
    """域名级提醒天数：逗号分隔的正整数（1-3650），空串表示继承全局配置。"""
    if value is None:
        return ""
    if isinstance(value, (list, tuple, set)):
        parts = [str(x) for x in value]
    else:
        text = str(value).replace("，", ",").replace("、", ",").replace("；", ",").replace(";", ",")
        parts = text.split(",")
    days: List[int] = []
    for part in parts:
        part = str(part).strip()
        if not part:
            continue
        try:
            number = int(part)
        except (TypeError, ValueError):
            continue
        if 0 < number <= 3650:
            days.append(number)
    return ",".join(str(x) for x in sorted(set(days))[:12])



def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=15, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db() -> None:
    with _lock, connect() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS domains (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                domain TEXT NOT NULL UNIQUE,
                registrar TEXT NOT NULL DEFAULT '',
                hosting_platform TEXT NOT NULL DEFAULT '',
                register_date TEXT NOT NULL DEFAULT '',
                expire_date TEXT NOT NULL DEFAULT '',
                ssl_expire_date TEXT NOT NULL DEFAULT '',
                ssl_issuer TEXT NOT NULL DEFAULT '',
                renewal_cost REAL NOT NULL DEFAULT 0,
                currency TEXT NOT NULL DEFAULT 'CNY',
                cost_unknown INTEGER NOT NULL DEFAULT 0,
                status TEXT NOT NULL DEFAULT 'active',
                monitor_mode TEXT NOT NULL DEFAULT 'full',
                remind_days TEXT NOT NULL DEFAULT '',
                group_name TEXT NOT NULL DEFAULT '',
                tags TEXT NOT NULL DEFAULT '',
                notes TEXT NOT NULL DEFAULT '',
                renew_url TEXT NOT NULL DEFAULT '',
                auto_check INTEGER NOT NULL DEFAULT 1,
                expire_manual INTEGER NOT NULL DEFAULT 0,
                register_manual INTEGER NOT NULL DEFAULT 0,
                health_status TEXT NOT NULL DEFAULT '',
                last_checked TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE INDEX IF NOT EXISTS idx_domains_expire ON domains(expire_date);
            CREATE INDEX IF NOT EXISTS idx_domains_registrar ON domains(registrar);

            CREATE TABLE IF NOT EXISTS notification_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                domain_id INTEGER,
                domain TEXT NOT NULL DEFAULT '',
                channel TEXT NOT NULL DEFAULT '',
                reason TEXT NOT NULL DEFAULT '',
                title TEXT NOT NULL DEFAULT '',
                message TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT '',
                error TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE INDEX IF NOT EXISTS idx_notify_dedupe
                ON notification_log(domain_id, reason, status, created_at);

            CREATE TABLE IF NOT EXISTS notification_once (
                domain_id INTEGER NOT NULL,
                reason TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (domain_id, reason)
            );

            CREATE TABLE IF NOT EXISTS check_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                domain_id INTEGER,
                domain TEXT NOT NULL DEFAULT '',
                kind TEXT NOT NULL DEFAULT '',
                detail TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            -- 每次检查保存一份关键字段快照，用于回溯历史与检测异动
            CREATE TABLE IF NOT EXISTS domain_snapshot (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                domain_id INTEGER NOT NULL,
                domain TEXT NOT NULL DEFAULT '',
                registrar TEXT NOT NULL DEFAULT '',
                expire_date TEXT NOT NULL DEFAULT '',
                register_date TEXT NOT NULL DEFAULT '',
                whois_owner TEXT NOT NULL DEFAULT '',
                nameservers TEXT NOT NULL DEFAULT '',
                ips TEXT NOT NULL DEFAULT '',
                ssl_issuer TEXT NOT NULL DEFAULT '',
                ssl_expire_date TEXT NOT NULL DEFAULT '',
                health_status TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE INDEX IF NOT EXISTS idx_snapshot_domain
                ON domain_snapshot(domain_id, created_at);

            -- 异动事件：检测到关键字段变化时记录一条，供前端时间线展示与去重告警
            CREATE TABLE IF NOT EXISTS change_event (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                domain_id INTEGER NOT NULL,
                domain TEXT NOT NULL DEFAULT '',
                field TEXT NOT NULL DEFAULT '',
                field_label TEXT NOT NULL DEFAULT '',
                old_value TEXT NOT NULL DEFAULT '',
                new_value TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE INDEX IF NOT EXISTS idx_change_domain
                ON change_event(domain_id, created_at);

            -- 操作审计：记录增删改、设置变更与备份恢复等操作
            CREATE TABLE IF NOT EXISTS audit_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                action TEXT NOT NULL DEFAULT '',
                target_type TEXT NOT NULL DEFAULT '',
                target_id INTEGER NOT NULL DEFAULT 0,
                target_name TEXT NOT NULL DEFAULT '',
                detail TEXT NOT NULL DEFAULT ''
            );
            CREATE INDEX IF NOT EXISTS idx_audit_created ON audit_log(created_at);
            """
        )
        # 老数据库平滑升级：缺哪一列补哪一列。
        for column, definition in (
            ("group_name", "TEXT NOT NULL DEFAULT ''"),
            ("cost_unknown", "INTEGER NOT NULL DEFAULT 0"),
            ("expire_manual", "INTEGER NOT NULL DEFAULT 0"),
            ("register_manual", "INTEGER NOT NULL DEFAULT 0"),
            ("monitor_mode", "TEXT NOT NULL DEFAULT 'full'"),
            ("remind_days", "TEXT NOT NULL DEFAULT ''"),
        ):
            try:
                conn.execute(f"ALTER TABLE domains ADD COLUMN {column} {definition}")
            except sqlite3.OperationalError as exc:
                if "duplicate column" not in str(exc).lower():
                    raise


def _row_to_dict(row: sqlite3.Row) -> Dict[str, Any]:
    return dict(row)


def list_domains() -> List[Dict[str, Any]]:
    with _lock, connect() as conn:
        rows = conn.execute("SELECT * FROM domains ORDER BY expire_date = '' , expire_date, domain").fetchall()
    return [_row_to_dict(r) for r in rows]


def get_domain(domain_id: int) -> Optional[Dict[str, Any]]:
    with _lock, connect() as conn:
        row = conn.execute("SELECT * FROM domains WHERE id = ?", (domain_id,)).fetchone()
    return _row_to_dict(row) if row else None


def get_domain_by_name(name: str) -> Optional[Dict[str, Any]]:
    with _lock, connect() as conn:
        row = conn.execute("SELECT * FROM domains WHERE domain = ?", (name,)).fetchone()
    return _row_to_dict(row) if row else None


def create_domain(data: Dict[str, Any]) -> Dict[str, Any]:
    fields = {k: v for k, v in data.items() if k in DOMAIN_FIELDS}
    if "monitor_mode" in fields:
        fields["monitor_mode"] = normalize_monitor_mode(fields["monitor_mode"])
    if "currency" in fields:
        fields["currency"] = normalize_currency(fields["currency"])
    if "remind_days" in fields:
        fields["remind_days"] = normalize_remind_days(fields["remind_days"])
    fields["auto_check"] = int(bool(data.get("auto_check", True)))
    for key in BOOL_FIELDS:
        if key != "auto_check":
            fields[key] = int(bool(fields.get(key, False)))
    columns = list(fields.keys())
    sql = "INSERT INTO domains ({}) VALUES ({})".format(
        ", ".join(columns), ", ".join("?" for _ in columns)
    )
    with _lock, connect() as conn:
        cur = conn.execute(sql, [fields[c] for c in columns])
        domain_id = cur.lastrowid
    return get_domain(domain_id)  # type: ignore[return-value]


def update_domain(domain_id: int, data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    fields = {k: v for k, v in data.items() if k in DOMAIN_FIELDS}
    if "monitor_mode" in fields:
        fields["monitor_mode"] = normalize_monitor_mode(fields["monitor_mode"])
    if "currency" in fields:
        fields["currency"] = normalize_currency(fields["currency"])
    if "remind_days" in fields:
        fields["remind_days"] = normalize_remind_days(fields["remind_days"])
    for key in BOOL_FIELDS:
        if key in fields:
            fields[key] = int(bool(fields[key]))
    if not fields:
        return get_domain(domain_id)
    fields["updated_at"] = "CURRENT_TIMESTAMP"
    assignments = []
    values: List[Any] = []
    for key, value in fields.items():
        if value == "CURRENT_TIMESTAMP":
            assignments.append(f"{key} = CURRENT_TIMESTAMP")
        else:
            assignments.append(f"{key} = ?")
            values.append(value)
    values.append(domain_id)
    with _lock, connect() as conn:
        conn.execute("UPDATE domains SET {} WHERE id = ?".format(", ".join(assignments)), values)
    return get_domain(domain_id)


def upsert_domain(data: Dict[str, Any]) -> Dict[str, Any]:
    """导入/API 同步使用：已存在则合并非空字段，不覆盖人工填写的值。"""
    name = str(data.get("domain", "")).strip().lower()
    if not name:
        raise ValueError("域名不能为空")
    existing = get_domain_by_name(name)
    if not existing:
        return create_domain(data)
    merge: Dict[str, Any] = {}
    for key, value in data.items():
        if key not in DOMAIN_FIELDS or value in (None, ""):
            continue
        # 手动锁定的日期不再被自动采集覆盖。
        if key == "expire_date" and existing.get("expire_manual"):
            continue
        if key == "register_date" and existing.get("register_manual"):
            continue
        if not existing.get(key) or key in ("expire_date", "registrar", "hosting_platform", "last_checked", "monitor_mode"):
            merge[key] = value
    return update_domain(existing["id"], merge)  # type: ignore[return-value]


def delete_domain(domain_id: int) -> bool:
    with _lock, connect() as conn:
        cur = conn.execute("DELETE FROM domains WHERE id = ?", (domain_id,))
        return cur.rowcount > 0


def log_notification(entry: Dict[str, Any]) -> None:
    allowed = {"domain_id", "domain", "channel", "reason", "title", "message", "status", "error"}
    fields = {k: v for k, v in entry.items() if k in allowed}
    columns = list(fields.keys())
    with _lock, connect() as conn:
        conn.execute(
            "INSERT INTO notification_log ({}) VALUES ({})".format(
                ", ".join(columns), ", ".join("?" for _ in columns)
            ),
            [fields[c] for c in columns],
        )


def list_notifications(limit: int = 100) -> List[Dict[str, Any]]:
    with _lock, connect() as conn:
        rows = conn.execute(
            "SELECT * FROM notification_log ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    return [_row_to_dict(r) for r in rows]


def _utc_date_text(value: str) -> str:
    """把 UTC 日志时间换算成配置时区的 YYYY-MM-DD，兼容历史字符串。"""
    try:
        moment = dt.datetime.strptime(str(value)[:19], "%Y-%m-%d %H:%M:%S").replace(tzinfo=dt.timezone.utc)
        return moment.astimezone(tzinfo()).date().isoformat()
    except (ValueError, TypeError):
        return str(value)[:10]


def notification_sent_today(domain_id: int, reason: str, day: str) -> bool:
    # 日志统一存 UTC，而 day 是用户时区的日期，需换算后再比较
    since = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=2)).strftime("%Y-%m-%d %H:%M:%S")
    with _lock, connect() as conn:
        rows = conn.execute(
            """SELECT created_at FROM notification_log
               WHERE domain_id = ? AND reason = ? AND status = 'ok' AND created_at >= ?
               ORDER BY created_at DESC LIMIT 100""",
            (domain_id, reason, since),
        ).fetchall()
    return any(_utc_date_text(row[0]) == day for row in rows)


def notification_once_claim(domain_id: int, reason: str) -> bool:
    """原子占位：首次返回 True 并记录，之后返回 False。用于「只提醒一次」。"""
    with _lock, connect() as conn:
        try:
            conn.execute(
                "INSERT INTO notification_once (domain_id, reason) VALUES (?, ?)",
                (domain_id, reason),
            )
            return True
        except sqlite3.IntegrityError:
            return False


def log_check(domain_id: int, domain: str, kind: str, detail: str) -> None:
    with _lock, connect() as conn:
        conn.execute(
            "INSERT INTO check_log (domain_id, domain, kind, detail) VALUES (?, ?, ?, ?)",
            (domain_id, domain, kind, detail),
        )


def list_checks(limit: int = 200) -> List[Dict[str, Any]]:
    with _lock, connect() as conn:
        rows = conn.execute(
            "SELECT * FROM check_log ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    return [_row_to_dict(r) for r in rows]


# ---------------- 变更历史 / 异动事件 ----------------

SNAPSHOT_FIELDS = (
    "registrar", "expire_date", "register_date", "whois_owner",
    "nameservers", "ips", "ssl_issuer", "ssl_expire_date", "health_status",
)


def save_snapshot(domain_id: int, domain: str, values: Dict[str, Any]) -> int:
    """保存一份快照，返回快照 id。调用方负责构造 values。"""
    fields = {key: str(values.get(key) or "") for key in SNAPSHOT_FIELDS}
    columns = ["domain_id", "domain"] + list(fields.keys())
    placeholders = ", ".join("?" for _ in columns)
    with _lock, connect() as conn:
        cur = conn.execute(
            f"INSERT INTO domain_snapshot ({', '.join(columns)}) VALUES ({placeholders})",
            [domain_id, domain] + list(fields.values()),
        )
        return int(cur.lastrowid)


def latest_snapshot(domain_id: int) -> Optional[Dict[str, Any]]:
    with _lock, connect() as conn:
        row = conn.execute(
            "SELECT * FROM domain_snapshot WHERE domain_id = ? ORDER BY id DESC LIMIT 1",
            (domain_id,),
        ).fetchone()
    return _row_to_dict(row) if row else None


def list_snapshots(domain_id: int, limit: int = 50) -> List[Dict[str, Any]]:
    with _lock, connect() as conn:
        rows = conn.execute(
            "SELECT * FROM domain_snapshot WHERE domain_id = ? ORDER BY id DESC LIMIT ?",
            (domain_id, limit),
        ).fetchall()
    return [_row_to_dict(r) for r in rows]


def list_all_snapshots(limit: int = 200) -> List[Dict[str, Any]]:
    with _lock, connect() as conn:
        rows = conn.execute(
            "SELECT * FROM domain_snapshot ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    return [_row_to_dict(r) for r in rows]


def log_change(domain_id: int, domain: str, field: str, field_label: str,
               old_value: str, new_value: str) -> None:
    with _lock, connect() as conn:
        conn.execute(
            """INSERT INTO change_event
               (domain_id, domain, field, field_label, old_value, new_value)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (domain_id, domain, field, field_label, str(old_value or ""), str(new_value or "")),
        )


def list_changes(limit: int = 200, domain_id: Optional[int] = None) -> List[Dict[str, Any]]:
    with _lock, connect() as conn:
        if domain_id is not None:
            rows = conn.execute(
                "SELECT * FROM change_event WHERE domain_id = ? ORDER BY id DESC LIMIT ?",
                (domain_id, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM change_event ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
    return [_row_to_dict(r) for r in rows]


def change_already_logged(domain_id: int, field: str, old_value: str,
                          new_value: str, within_seconds: int = 3600) -> bool:
    """避免同一变更在短时间内重复记录（采集抖动去重）。"""
    cutoff = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(seconds=within_seconds)).strftime("%Y-%m-%d %H:%M:%S")
    with _lock, connect() as conn:
        row = conn.execute(
            """SELECT 1 FROM change_event
               WHERE domain_id = ? AND field = ? AND old_value = ? AND new_value = ?
                 AND created_at >= ? LIMIT 1""",
            (domain_id, field, str(old_value or ""), str(new_value or ""), cutoff),
        ).fetchone()
    return row is not None


def delete_changes_for_domain(domain_id: int) -> None:
    with _lock, connect() as conn:
        conn.execute("DELETE FROM change_event WHERE domain_id = ?", (domain_id,))
        conn.execute("DELETE FROM domain_snapshot WHERE domain_id = ?", (domain_id,))


# ---------- 操作审计 ----------

def log_audit(action: str, target_type: str = "", target_id: int = 0,
              target_name: str = "", detail: Any = None) -> None:
    payload = json.dumps(detail, ensure_ascii=False) if detail is not None else ""
    with _lock, connect() as conn:
        conn.execute(
            """INSERT INTO audit_log
               (created_at, action, target_type, target_id, target_name, detail)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
             str(action or "")[:80], str(target_type or "")[:40], int(target_id or 0),
             str(target_name or "")[:200], payload[:4000]),
        )


def list_audit(limit: int = 200) -> List[Dict[str, Any]]:
    with _lock, connect() as conn:
        rows = conn.execute(
            "SELECT * FROM audit_log ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    return [_row_to_dict(r) for r in rows]


# ---------- 批量操作 ----------

def batch_update_domains(ids: List[Any], patch: Dict[str, Any]) -> int:
    clean_ids = [int(i) for i in ids if str(i).isdigit()]
    fields = {k: v for k, v in (patch or {}).items() if k in DOMAIN_FIELDS}
    if "monitor_mode" in fields:
        fields["monitor_mode"] = normalize_monitor_mode(fields["monitor_mode"])
    if "currency" in fields:
        fields["currency"] = normalize_currency(fields["currency"])
    if "remind_days" in fields:
        fields["remind_days"] = normalize_remind_days(fields["remind_days"])
    for key in BOOL_FIELDS:
        if key in fields:
            fields[key] = int(bool(fields[key]))
    if not clean_ids or not fields:
        return 0
    fields["updated_at"] = "CURRENT_TIMESTAMP"
    assignments: List[str] = []
    values: List[Any] = []
    for key, value in fields.items():
        if value == "CURRENT_TIMESTAMP":
            assignments.append(f"{key} = CURRENT_TIMESTAMP")
        else:
            assignments.append(f"{key} = ?")
            values.append(value)
    marks = ",".join("?" for _ in clean_ids)
    with _lock, connect() as conn:
        cur = conn.execute(
            f"UPDATE domains SET {', '.join(assignments)} WHERE id IN ({marks})",
            values + clean_ids,
        )
        return cur.rowcount


def batch_delete_domains(ids: List[Any]) -> List[str]:
    clean_ids = [int(i) for i in ids if str(i).isdigit()]
    if not clean_ids:
        return []
    marks = ",".join("?" for _ in clean_ids)
    with _lock, connect() as conn:
        names = [str(r[0]) for r in conn.execute(
            f"SELECT domain FROM domains WHERE id IN ({marks})", clean_ids
        ).fetchall()]
        if not names:
            return []
        conn.execute(f"DELETE FROM domains WHERE id IN ({marks})", clean_ids)
        conn.execute(f"DELETE FROM domain_snapshot WHERE domain_id IN ({marks})", clean_ids)
        conn.execute(f"DELETE FROM change_event WHERE domain_id IN ({marks})", clean_ids)
    return names


# ---------- 完整备份与恢复 ----------

BACKUP_TABLES = ("domains", "notification_log", "notification_once", "check_log", "domain_snapshot", "change_event")


def export_all() -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    with _lock, connect() as conn:
        for table in BACKUP_TABLES:
            has_id = any(r[1] == "id" for r in conn.execute(f"PRAGMA table_info({table})").fetchall())
            order = " ORDER BY id" if has_id else " ORDER BY domain_id, reason"
            out[table] = [_row_to_dict(r) for r in conn.execute(
                f"SELECT * FROM {table}{order}"
            ).fetchall()]
    return out


def restore_all(data: Dict[str, Any]) -> Dict[str, int]:
    """事务性恢复；保留主键以维持 domain_id 关联，未知字段一律丢弃。"""
    if not isinstance(data, dict):
        raise ValueError("备份数据格式无效")
    with _lock, connect() as conn:
        columns = {
            t: [r[1] for r in conn.execute(f"PRAGMA table_info({t})").fetchall()]
            for t in BACKUP_TABLES
        }
        cleaned: Dict[str, List[Dict[str, Any]]] = {}
        for table, rows in data.items():
            if table not in BACKUP_TABLES or not isinstance(rows, list):
                continue
            safe_rows: List[Dict[str, Any]] = []
            for row in rows:
                if not isinstance(row, dict):
                    continue
                item = {k: v for k, v in row.items() if k in columns[table]}
                if "id" in item:
                    try:
                        item["id"] = int(item["id"])
                    except (ValueError, TypeError):
                        item.pop("id", None)
                safe_rows.append(item)
            cleaned[table] = safe_rows
        conn.execute("BEGIN")
        try:
            for table in BACKUP_TABLES:
                conn.execute(f"DELETE FROM {table}")
            for table, rows in cleaned.items():
                if not rows:
                    continue
                cols = columns[table]
                sql = f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({','.join('?' for _ in cols)})"
                conn.executemany(sql, [[row.get(c) for c in cols] for row in rows])
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
    return {table: len(rows) for table, rows in cleaned.items()}
