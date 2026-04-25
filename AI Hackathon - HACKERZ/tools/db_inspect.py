r"""Quick CLI to inspect the FraudLens SQLite database.

Usage from project root:

  python tools\db_inspect.py recent          # last 20 ingested
  python tools\db_inspect.py recent 50       # last 50 ingested
  python tools\db_inspect.py flagged         # last 20 flagged or suspicious
  python tools\db_inspect.py today           # everything ingested today
  python tools\db_inspect.py last-hour       # everything ingested in the last hour
  python tools\db_inspect.py count           # totals
  python tools\db_inspect.py channels        # per-channel volume
  python tools\db_inspect.py show TXN0200748 # full row + parsed explanation
  python tools\db_inspect.py sql "SELECT ..."   # arbitrary SQL
"""
from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

DB = Path("data/fraudlens.db")


def conn() -> sqlite3.Connection:
    if not DB.exists():
        print(f"!! Database not found at {DB.resolve()} — run: python -m backend.setup")
        sys.exit(1)
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    return c


def _fmt(value, col: str) -> str:
    if value is None:
        return "-"
    if col == "amount":
        try:
            return f"PKR {float(value):>12,.0f}"
        except Exception:
            return str(value)
    if col == "risk_score":
        try:
            return f"{float(value):>5.1f}"
        except Exception:
            return str(value)
    return str(value)


def print_table(rows, fields):
    if not rows:
        print("  (no rows)")
        return
    formatted = [{f: _fmt(r[f], f) for f in fields} for r in rows]
    widths = {f: max(len(f), max(len(row[f]) for row in formatted)) for f in fields}
    header = "  ".join(f"{f:<{widths[f]}}" for f in fields)
    print(header)
    print("-" * len(header))
    for row in formatted:
        print("  ".join(f"{row[f]:<{widths[f]}}" for f in fields))


# ---------- commands ----------

def cmd_recent(n: int = 20):
    print(f"Most recent {n} transactions by ingested_at:\n")
    with conn() as c:
        rows = c.execute(
            """
            SELECT ingested_at, transaction_id, account_id, channel, channel_id,
                   amount, classification, flag_type, risk_score, city
            FROM transactions
            ORDER BY ingested_at DESC, transaction_id DESC
            LIMIT ?
            """, (n,)
        ).fetchall()
    print_table(rows, ["ingested_at", "transaction_id", "account_id", "channel",
                       "channel_id", "amount", "classification", "flag_type",
                       "risk_score", "city"])


def cmd_flagged(n: int = 20):
    print(f"Most recent {n} FLAGGED / SUSPICIOUS transactions:\n")
    with conn() as c:
        rows = c.execute(
            """
            SELECT ingested_at, transaction_id, account_id, channel, amount,
                   classification, flag_type, flag_label, risk_score
            FROM transactions
            WHERE classification IN ('Flagged','Suspicious')
            ORDER BY ingested_at DESC
            LIMIT ?
            """, (n,)
        ).fetchall()
    print_table(rows, ["ingested_at", "transaction_id", "account_id", "channel",
                       "amount", "classification", "flag_type", "risk_score"])


def cmd_today():
    print("Everything ingested today:\n")
    with conn() as c:
        rows = c.execute(
            """
            SELECT ingested_at, transaction_id, account_id, channel, amount,
                   classification, flag_type
            FROM transactions
            WHERE ingested_at >= date('now')
            ORDER BY ingested_at DESC
            """
        ).fetchall()
    print_table(rows, ["ingested_at", "transaction_id", "account_id", "channel",
                       "amount", "classification", "flag_type"])
    print(f"\n  total: {len(rows)}")


def cmd_last_hour():
    print("Everything ingested in the last hour:\n")
    with conn() as c:
        rows = c.execute(
            """
            SELECT ingested_at, transaction_id, account_id, channel, amount,
                   classification, flag_type
            FROM transactions
            WHERE ingested_at >= datetime('now','-1 hour')
            ORDER BY ingested_at DESC
            """
        ).fetchall()
    print_table(rows, ["ingested_at", "transaction_id", "account_id", "channel",
                       "amount", "classification", "flag_type"])
    print(f"\n  total: {len(rows)}")


def cmd_count():
    queries = [
        ("Total rows",        "SELECT COUNT(*) FROM transactions"),
        ("Normal",            "SELECT COUNT(*) FROM transactions WHERE classification='Normal'"),
        ("Suspicious",        "SELECT COUNT(*) FROM transactions WHERE classification='Suspicious'"),
        ("Flagged",           "SELECT COUNT(*) FROM transactions WHERE classification='Flagged'"),
        ("Ingested today",    "SELECT COUNT(*) FROM transactions WHERE ingested_at >= date('now')"),
        ("Ingested last hr",  "SELECT COUNT(*) FROM transactions WHERE ingested_at >= datetime('now','-1 hour')"),
        ("Reviewed (action)", "SELECT COUNT(*) FROM transactions WHERE status != 'pending'"),
        ("Risk exposure PKR", "SELECT COALESCE(SUM(amount),0) FROM transactions WHERE classification='Flagged'"),
    ]
    with conn() as c:
        for label, q in queries:
            v = c.execute(q).fetchone()[0]
            if "PKR" in label:
                print(f"  {label:<22}: PKR {v:,.0f}")
            else:
                print(f"  {label:<22}: {v:>10,}")


def cmd_channels():
    print("Per-channel volume + flag rate:\n")
    with conn() as c:
        rows = c.execute(
            """
            SELECT channel, channel_id, COUNT(*) AS n,
                   SUM(CASE WHEN classification IN ('Flagged','Suspicious') THEN 1 ELSE 0 END) AS flagged,
                   ROUND(SUM(amount), 0) AS total_pkr
            FROM transactions
            GROUP BY channel, channel_id
            ORDER BY n DESC
            """
        ).fetchall()
    print_table(rows, ["channel_id", "channel", "n", "flagged", "total_pkr"])


def cmd_show(txn_id: str):
    if not txn_id:
        print("Usage: python tools/db_inspect.py show TXN0200748")
        return
    with conn() as c:
        r = c.execute("SELECT * FROM transactions WHERE transaction_id=?", (txn_id,)).fetchone()
    if not r:
        print(f"  no row with transaction_id={txn_id}")
        return
    print(f"Transaction {txn_id}\n")
    for k in r.keys():
        v = r[k]
        if k == "explanation" and v:
            try:
                v = json.dumps(json.loads(v), indent=2)
            except Exception:
                pass
        print(f"  {k:<32}  {v}")


def cmd_sql(query: str):
    if not query:
        print("Usage: python tools/db_inspect.py sql \"SELECT ...\"")
        return
    with conn() as c:
        cur = c.execute(query)
        rows = cur.fetchall()
        if not rows:
            print("  (no rows)")
            return
        fields = list(rows[0].keys())
        print_table(rows, fields)
        print(f"\n  rows: {len(rows)}")


COMMANDS = {
    "recent":    lambda *a: cmd_recent(int(a[0]) if a else 20),
    "flagged":   lambda *a: cmd_flagged(int(a[0]) if a else 20),
    "today":     lambda *a: cmd_today(),
    "last-hour": lambda *a: cmd_last_hour(),
    "count":     lambda *a: cmd_count(),
    "channels":  lambda *a: cmd_channels(),
    "show":      lambda *a: cmd_show(a[0] if a else ""),
    "sql":       lambda *a: cmd_sql(" ".join(a) if a else ""),
}


def main():
    args = sys.argv[1:]
    if not args or args[0] in ("-h", "--help", "help"):
        print(__doc__)
        return
    cmd, *rest = args
    fn = COMMANDS.get(cmd)
    if not fn:
        print(f"unknown command: {cmd!r}\n")
        print(__doc__)
        return
    fn(*rest)


if __name__ == "__main__":
    main()
