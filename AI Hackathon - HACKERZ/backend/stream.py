"""Live stream simulator: emits scored transactions one by one over SSE."""
from __future__ import annotations

import asyncio
import json
import random
from datetime import datetime
from typing import AsyncGenerator

import pandas as pd

from backend import db, notifier
from backend.data_generator import _generate_accounts, generate_one
from backend.explainer import detailed_explanation
from backend.scoring import score_dataframe


# A small pool of pre-generated accounts so transactions look realistic
# (consistent account ids, devices, baselines).
_ACCOUNTS = _generate_accounts(40, random.Random(7))
# Track last txn per account for derived features
_LAST_TXN: dict[str, dict] = {}

# Bias the stream toward normal transactions, but ensure occasional anomalies
# so demos are visually interesting.
_DEMO_PATTERNS = [
    ("normal",) * 14
    + ("amount_5x_avg",)
    + ("offhours_high_value",)
    + ("duplicate_60s",)
    + ("rapid_atm_geo",)
    + ("first_international",)
]


def _new_demo_transaction() -> dict:
    """Create one transaction (with derived features) ready for scoring."""
    account = random.choice(_ACCOUNTS)
    txn = generate_one(account=account, seed=random.randint(0, 1_000_000))

    last = _LAST_TXN.get(account["account_id"])
    now = datetime.now()
    if last:
        delta = (now - last["_when"]).total_seconds()
    else:
        delta = 99999.0

    txn["timestamp"] = now.isoformat(timespec="seconds")
    txn["transaction_id"] = f"TXN{int(now.timestamp() * 1000) % 10**8:08d}"
    txn["hour"] = now.hour
    txn["day_of_week"] = now.weekday()
    txn["is_off_hours"] = 1 if 0 <= txn["hour"] <= 4 else 0
    txn["is_high_value"] = 1 if txn["amount"] >= 500_000 else 0
    txn["amount_vs_avg_ratio"] = round(txn["amount"] / account["avg_amount_30d"], 3)
    txn["seconds_since_last_account_txn"] = delta
    txn["city_changed_recently"] = (
        1 if last and last["city"] != txn["city"] and delta < 1800 else 0
    )
    txn["avg_amount_30d"] = account["avg_amount_30d"]
    txn["is_international_capable"] = account["is_international_capable"]

    _LAST_TXN[account["account_id"]] = {"_when": now, "city": txn["city"]}
    return txn


def _score_and_persist(txn: dict) -> dict:
    df = pd.DataFrame([txn])
    scored = score_dataframe(df)
    row = scored.iloc[0]
    expl = detailed_explanation(row)
    rec = row.to_dict()
    rec["explanation"] = json.dumps(expl)
    rec["ingested_at"] = datetime.now().isoformat(timespec="seconds")
    db.insert_many([rec])

    # Trim to whitelist returned to clients
    keep = [
        "transaction_id", "timestamp", "account_id", "card_last4", "amount",
        "channel", "channel_id", "device_id", "city", "is_international",
        "risk_score", "classification", "flag_type", "flag_label",
        "ingested_at",
    ]
    payload = {k: rec.get(k) for k in keep}
    payload["summary"] = expl["summary"]

    # Fire-and-forget runtime alert (non-blocking; throttled in notifier)
    try:
        alerted = notifier.maybe_alert(payload)
        payload["alerted"] = alerted
    except Exception:
        payload["alerted"] = False
    return payload


async def event_stream(interval_seconds: float = 1.5) -> AsyncGenerator[bytes, None]:
    """Async generator emitting one SSE event per transaction."""
    while True:
        try:
            txn = _new_demo_transaction()
            payload = _score_and_persist(txn)
            yield f"data: {json.dumps(payload)}\n\n".encode("utf-8")
        except Exception as e:  # never let a single bad event kill the stream
            yield f"event: error\ndata: {json.dumps({'error': str(e)})}\n\n".encode("utf-8")
        await asyncio.sleep(interval_seconds)
