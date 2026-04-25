"""Build explanations for flagged transactions."""
from __future__ import annotations

import pandas as pd

from backend.scoring import top_contributing_features


def _money(amt: float) -> str:
    return f"PKR {amt:,.0f}"


def _amount_phrase(row: pd.Series) -> str | None:
    amt = float(row["amount"])
    ratio = float(row.get("amount_vs_avg_ratio", 1))
    if ratio >= 5:
        return f"amount {ratio:.1f}x the account's 30-day average ({_money(amt)})"
    if amt >= 500_000:
        return f"high-value transaction ({_money(amt)})"
    return None


def _hour_phrase(row: pd.Series) -> str | None:
    if int(row.get("is_off_hours", 0)):
        return f"off-hours activity ({int(row['hour']):02d}:00)"
    return None


def _velocity_phrase(row: pd.Series) -> str | None:
    s = float(row.get("seconds_since_last_account_txn", 99999))
    if s < 60:
        return f"second transaction within {int(s)}s on the same account"
    if s < 600 and row.get("city_changed_recently"):
        return "rapid sequence in different cities"
    return None


def _geo_phrase(row: pd.Series) -> str | None:
    if int(row.get("is_international", 0)):
        return f"international transaction in {row['city']}"
    return None


def _channel_phrase(row: pd.Series) -> str | None:
    ch = row.get("channel")
    if ch == "ATM" and row.get("city_changed_recently"):
        return f"ATM withdrawal in {row['city']} (different from previous location)"
    return None


def build_reasons(row: pd.Series) -> list[str]:
    reasons = []
    if row.get("flag_label") and row.get("flag_type") not in {"ml_anomaly", "none"}:
        reasons.append(row["flag_label"])
    for phrase in (
        _amount_phrase(row),
        _hour_phrase(row),
        _velocity_phrase(row),
        _geo_phrase(row),
        _channel_phrase(row),
    ):
        if phrase and phrase not in reasons:
            reasons.append(phrase)
    return reasons


def one_line_explanation(row: pd.Series) -> str:
    cls = row.get("classification", "Normal")
    if cls == "Normal":
        return "Within normal range — no anomaly detected."
    reasons = build_reasons(row)
    head = "Flagged" if cls == "Flagged" else "Suspicious"
    if not reasons:
        return f"{head}: combined weak signals raised the risk score."
    return f"{head}: " + "; ".join(reasons[:3]) + "."


def detailed_explanation(row: pd.Series) -> dict:
    return {
        "summary": one_line_explanation(row),
        "reasons": build_reasons(row),
        "flag_type": row.get("flag_type"),
        "flag_label": row.get("flag_label"),
        "top_features": [
            {"feature": name, "weight": round(float(weight), 4)}
            for name, weight in top_contributing_features(row)
        ],
    }
