"""Deterministic rule engine for the 5 C-01 anomaly scenarios.

Each rule is evaluated in priority order — the first matching rule sets the
flag_type. Rules complement the ML model (they catch obvious cases, the model
catches subtler ones).
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class RuleHit:
    flag_type: str       # e.g. "duplicate_60s"
    label: str           # human-readable label
    confidence: int      # 0-100, contribution to the final score


# ---------- individual rules ----------

def rule_duplicate_60s(row: dict) -> RuleHit | None:
    """Same account, transaction within 60 seconds of the previous one."""
    if row.get("seconds_since_last_account_txn", 99999) < 60:
        return RuleHit("duplicate_60s",
                       "Duplicate transaction within 60 seconds", 88)
    return None


def rule_amount_5x_avg(row: dict) -> RuleHit | None:
    if row.get("amount_vs_avg_ratio", 0) >= 5.0:
        return RuleHit("amount_5x_avg",
                       "Amount 5x above account's 30-day average", 82)
    return None


def rule_offhours_high_value(row: dict) -> RuleHit | None:
    if row.get("is_off_hours") and row.get("amount", 0) >= 500_000:
        return RuleHit("offhours_high_value",
                       "Off-hours high-value transfer (>= PKR 500,000)", 92)
    return None


def rule_rapid_atm_geo(row: dict) -> RuleHit | None:
    if (row.get("channel") == "ATM"
            and row.get("city_changed_recently")
            and row.get("seconds_since_last_account_txn", 99999) < 1800):
        return RuleHit("rapid_atm_geo",
                       "Rapid ATM withdrawals across different cities", 90)
    return None


def rule_first_international(row: dict) -> RuleHit | None:
    if row.get("is_international") and not row.get("is_international_capable", True):
        return RuleHit("first_international",
                       "First international transaction on a domestic-only account", 85)
    return None


RULES = [
    rule_offhours_high_value,
    rule_rapid_atm_geo,
    rule_duplicate_60s,
    rule_amount_5x_avg,
    rule_first_international,
]


def evaluate(row: dict) -> RuleHit | None:
    """Return the first matching rule, or None."""
    for r in RULES:
        hit = r(row)
        if hit:
            return hit
    return None


# ---------- classification ----------

def classify(confidence: float) -> str:
    """Map a 0-100 confidence to a tri-state label."""
    if confidence >= 70:
        return "Flagged"
    if confidence >= 30:
        return "Suspicious"
    return "Normal"


def combine_score(ml_score: float, rule_hit: RuleHit | None) -> tuple[float, str]:
    """Final confidence is the max of ML score and rule confidence."""
    rule_conf = rule_hit.confidence if rule_hit else 0
    final = max(ml_score, rule_conf)
    return round(final, 2), classify(final)
