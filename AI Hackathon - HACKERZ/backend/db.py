"""SQLite persistence for the C-01 schema."""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterable

DB_PATH = Path("data/fraudlens.db")


@contextmanager
def connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with connect() as c:
        c.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                username      TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                salt          TEXT NOT NULL,
                role          TEXT NOT NULL DEFAULT 'analyst',
                full_name     TEXT,
                created_at    TEXT
            );
            DROP TABLE IF EXISTS transactions;
            CREATE TABLE transactions (
                transaction_id   TEXT PRIMARY KEY,
                timestamp        TEXT,
                account_id       TEXT,
                card_last4       TEXT,
                amount           REAL,
                channel          TEXT,
                channel_id       TEXT,
                device_id        TEXT,
                city             TEXT,
                is_international INTEGER,
                is_international_capable INTEGER,
                hour             INTEGER,
                day_of_week      INTEGER,
                is_off_hours     INTEGER,
                is_high_value    INTEGER,
                amount_vs_avg_ratio REAL,
                seconds_since_last_account_txn REAL,
                city_changed_recently INTEGER,
                avg_amount_30d   REAL,
                scenario         TEXT,
                is_fraud         INTEGER,
                ml_score         REAL,
                risk_score       REAL,
                classification   TEXT,
                flag_type        TEXT,
                flag_label       TEXT,
                explanation      TEXT,
                status           TEXT DEFAULT 'pending',
                reviewed_at      TEXT,
                ingested_at      TEXT
            );
            CREATE INDEX idx_classification ON transactions(classification);
            CREATE INDEX idx_status         ON transactions(status);
            CREATE INDEX idx_score          ON transactions(risk_score DESC);
            CREATE INDEX idx_ingested       ON transactions(ingested_at DESC);
            CREATE INDEX idx_channel        ON transactions(channel);
            CREATE INDEX idx_account        ON transactions(account_id);
            CREATE INDEX idx_flag_type      ON transactions(flag_type);
            """
        )


COLS = [
    "transaction_id", "timestamp", "account_id", "card_last4", "amount",
    "channel", "channel_id", "device_id", "city",
    "is_international", "is_international_capable",
    "hour", "day_of_week", "is_off_hours", "is_high_value",
    "amount_vs_avg_ratio", "seconds_since_last_account_txn",
    "city_changed_recently", "avg_amount_30d", "scenario", "is_fraud",
    "ml_score", "risk_score", "classification", "flag_type", "flag_label",
    "explanation", "ingested_at",
]


def insert_many(rows: Iterable[dict]) -> int:
    placeholders = ",".join(["?"] * len(COLS))
    sql = f"INSERT OR REPLACE INTO transactions ({','.join(COLS)}) VALUES ({placeholders})"
    count = 0
    with connect() as c:
        for r in rows:
            c.execute(sql, [r.get(col) for col in COLS])
            count += 1
    return count


def clear_all() -> None:
    with connect() as c:
        c.execute("DELETE FROM transactions")


def list_transactions(
    classification: str | None = None,
    channel: str | None = None,
    account_id: str | None = None,
    flag_type: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    search: str | None = None,
    status: str | None = None,
    limit: int = 200,
) -> list[dict]:
    sql = (
        "SELECT transaction_id, timestamp, account_id, card_last4, amount, "
        "channel, channel_id, device_id, city, is_international, "
        "risk_score, classification, flag_type, flag_label, status, ingested_at "
        "FROM transactions"
    )
    clauses, params = [], []

    if classification:
        clauses.append("classification = ?"); params.append(classification)
    if channel:
        clauses.append("channel = ?"); params.append(channel)
    if account_id:
        clauses.append("account_id = ?"); params.append(account_id)
    if flag_type:
        clauses.append("flag_type = ?"); params.append(flag_type)
    if date_from:
        clauses.append("timestamp >= ?"); params.append(date_from)
    if date_to:
        clauses.append("timestamp <= ?"); params.append(date_to)
    if status:
        clauses.append("status = ?"); params.append(status)
    if search:
        clauses.append(
            "(transaction_id LIKE ? OR account_id LIKE ? OR card_last4 LIKE ? OR city LIKE ?)"
        )
        like = f"%{search}%"
        params.extend([like, like, like, like])

    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += " ORDER BY risk_score DESC, ingested_at DESC LIMIT ?"
    params.append(limit)

    with connect() as c:
        cur = c.execute(sql, params)
        return [dict(row) for row in cur.fetchall()]


def get_transaction(txn_id: str) -> dict | None:
    with connect() as c:
        cur = c.execute("SELECT * FROM transactions WHERE transaction_id = ?", (txn_id,))
        row = cur.fetchone()
        if not row:
            return None
        data = dict(row)
        if data.get("explanation"):
            try:
                data["explanation"] = json.loads(data["explanation"])
            except Exception:
                pass
        return data


def set_status(txn_id: str, status: str, reviewed_at: str) -> bool:
    with connect() as c:
        cur = c.execute(
            "UPDATE transactions SET status = ?, reviewed_at = ? WHERE transaction_id = ?",
            (status, reviewed_at, txn_id),
        )
        return cur.rowcount > 0


def metrics() -> dict:
    with connect() as c:
        def scalar(q: str, p: tuple = ()) -> float:
            v = c.execute(q, p).fetchone()[0]
            return v if v is not None else 0

        total = scalar("SELECT COUNT(*) FROM transactions")
        normal = scalar("SELECT COUNT(*) FROM transactions WHERE classification = 'Normal'")
        suspicious = scalar("SELECT COUNT(*) FROM transactions WHERE classification = 'Suspicious'")
        flagged = scalar("SELECT COUNT(*) FROM transactions WHERE classification = 'Flagged'")

        risk_exposure = scalar(
            "SELECT COALESCE(SUM(amount),0) FROM transactions WHERE classification = 'Flagged'"
        )

        true_pos = scalar(
            "SELECT COUNT(*) FROM transactions WHERE classification IN ('Suspicious','Flagged') AND is_fraud = 1"
        )
        false_pos = scalar(
            "SELECT COUNT(*) FROM transactions WHERE classification IN ('Suspicious','Flagged') AND is_fraud = 0"
        )
        false_neg = scalar(
            "SELECT COUNT(*) FROM transactions WHERE classification = 'Normal' AND is_fraud = 1"
        )
        total_fraud = scalar("SELECT COUNT(*) FROM transactions WHERE is_fraud = 1")
        reviewed = scalar("SELECT COUNT(*) FROM transactions WHERE status != 'pending'")

        precision = true_pos / (true_pos + false_pos) if (true_pos + false_pos) else 0.0
        recall = true_pos / (true_pos + false_neg) if (true_pos + false_neg) else 0.0
        f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0
        reduction = 1 - ((suspicious + flagged) / total) if total else 0.0

        # Flag-type breakdown
        flag_types = []
        cur = c.execute(
            "SELECT flag_type, COUNT(*) AS n, COALESCE(SUM(amount),0) AS amt "
            "FROM transactions WHERE classification IN ('Suspicious','Flagged') "
            "GROUP BY flag_type ORDER BY n DESC"
        )
        for r in cur.fetchall():
            flag_types.append({"flag_type": r["flag_type"], "count": r["n"], "amount": r["amt"]})

        # Channel breakdown
        channels = []
        cur = c.execute(
            "SELECT channel, COUNT(*) AS n, "
            "SUM(CASE WHEN classification IN ('Suspicious','Flagged') THEN 1 ELSE 0 END) AS flagged "
            "FROM transactions GROUP BY channel ORDER BY n DESC"
        )
        for r in cur.fetchall():
            channels.append({"channel": r["channel"], "count": r["n"], "flagged": r["flagged"]})

        return {
            "total": int(total),
            "normal": int(normal),
            "suspicious": int(suspicious),
            "flagged": int(flagged),
            "reviewed": int(reviewed),
            "true_positive": int(true_pos),
            "false_positive": int(false_pos),
            "false_negative": int(false_neg),
            "total_fraud": int(total_fraud),
            "risk_exposure_pkr": round(risk_exposure, 2),
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1": round(f1, 4),
            "workload_reduction": round(reduction, 4),
            "flag_types": flag_types,
            "channels": channels,
        }


# ---------- users ----------

def create_user(username: str, password_hash: str, salt: str,
                role: str = "analyst", full_name: str = "") -> bool:
    from datetime import datetime
    try:
        with connect() as c:
            c.execute(
                "INSERT INTO users (username, password_hash, salt, role, full_name, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (username, password_hash, salt, role, full_name,
                 datetime.now().isoformat(timespec="seconds")),
            )
        return True
    except sqlite3.IntegrityError:
        return False


def find_user(username: str) -> dict | None:
    with connect() as c:
        cur = c.execute(
            "SELECT id, username, password_hash, salt, role, full_name "
            "FROM users WHERE username = ?",
            (username,),
        )
        row = cur.fetchone()
        return dict(row) if row else None


def filter_options() -> dict:
    """Distinct values for filter dropdowns."""
    with connect() as c:
        channels = [r[0] for r in c.execute(
            "SELECT DISTINCT channel FROM transactions ORDER BY channel"
        ).fetchall()]
        flag_types = [r[0] for r in c.execute(
            "SELECT DISTINCT flag_type FROM transactions WHERE flag_type IS NOT NULL "
            "AND flag_type != 'none' ORDER BY flag_type"
        ).fetchall()]
        return {"channels": channels, "flag_types": flag_types}
