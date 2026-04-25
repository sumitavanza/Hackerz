"""Generate synthetic banking transactions in PKR with the 5 C-01 anomaly scenarios.

Channels: IBFT, Bill Payment, ATM, POS, Mobile Banking.
Accounts have profiles (avg_amount_30d, home city, international capability, primary device).

Injected anomaly scenarios:
  - duplicate_60s          : same account, same amount, < 60s apart
  - amount_5x_avg          : amount >= 5x the account's 30-day average
  - offhours_high_value    : 0:00-4:59 AM and amount >= 500,000 PKR
  - rapid_atm_geo          : >=2 ATM withdrawals across different cities within 30 min
  - first_international    : international transaction on a domestic-only account
"""
from __future__ import annotations

import random
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

# ---------- domain constants ----------

CHANNELS = ["IBFT", "Bill Payment", "ATM", "POS", "Mobile Banking"]
CHANNEL_IDS = {
    "IBFT":           "CH001",
    "Bill Payment":   "CH002",
    "ATM":            "CH003",
    "POS":            "CH004",
    "Mobile Banking": "CH005",
}


def channel_id_for(channel: str) -> str:
    return CHANNEL_IDS.get(channel, "CH999")
DOMESTIC_CITIES = ["Karachi", "Lahore", "Islamabad", "Rawalpindi", "Peshawar",
                   "Quetta", "Multan", "Faisalabad", "Hyderabad", "Sialkot"]
INTL_CITIES = ["London", "Dubai", "New York", "Singapore", "Bangkok",
               "Riyadh", "Toronto", "Manchester"]

SCENARIOS = [
    "normal",
    "duplicate_60s",
    "amount_5x_avg",
    "offhours_high_value",
    "rapid_atm_geo",
    "first_international",
]

# ---------- features used by the ML model ----------

NUMERIC_FEATURES = [
    "amount", "hour", "day_of_week", "amount_vs_avg_ratio",
    "seconds_since_last_account_txn", "is_international",
    "is_off_hours", "is_high_value", "city_changed_recently",
]
CATEGORICAL_FEATURES = ["channel"]
FEATURE_COLUMNS = NUMERIC_FEATURES + CATEGORICAL_FEATURES


# ---------- account population ----------

def _generate_accounts(n: int, rng: random.Random) -> list[dict]:
    accounts = []
    for i in range(n):
        avg_amt = round(rng.lognormvariate(8.5, 0.7), 2)  # ~ PKR 5k median
        accounts.append({
            "account_id": f"ACC{1000 + i:05d}",
            "card_last4": f"{rng.randint(1000, 9999)}",
            "avg_amount_30d": avg_amt,
            "is_international_capable": rng.random() < 0.20,
            "home_city": rng.choice(DOMESTIC_CITIES),
            "primary_device": f"DEV-{rng.randint(0xA000, 0xFFFF):04X}",
        })
    return accounts


# ---------- transaction builders ----------

def _legit_amount(account: dict, rng: random.Random) -> float:
    base = account["avg_amount_30d"]
    return round(max(50, rng.lognormvariate(np.log(base), 0.55)), 2)


def _normal_txn(account: dict, ts: datetime, rng: random.Random) -> dict:
    channel = rng.choices(CHANNELS, weights=[3, 3, 2, 4, 5])[0]
    return {
        "account_id": account["account_id"],
        "card_last4": account["card_last4"],
        "amount": _legit_amount(account, rng),
        "channel": channel,
        "device_id": account["primary_device"] if rng.random() < 0.92
                     else f"DEV-{rng.randint(0xA000, 0xFFFF):04X}",
        "city": account["home_city"],
        "is_international": 0,
        "timestamp": ts,
        "scenario": "normal",
        "is_fraud": 0,
    }


def _duplicate_60s(account: dict, ts: datetime, rng: random.Random) -> list[dict]:
    """Two near-identical txns on the same account within 60 seconds."""
    amt = round(rng.uniform(2_000, 60_000), 2)
    channel = rng.choice(["IBFT", "POS", "Mobile Banking"])
    base = {
        "account_id": account["account_id"],
        "card_last4": account["card_last4"],
        "amount": amt,
        "channel": channel,
        "device_id": account["primary_device"],
        "city": account["home_city"],
        "is_international": 0,
        "scenario": "duplicate_60s",
        "is_fraud": 1,
    }
    a = {**base, "timestamp": ts}
    b = {**base, "timestamp": ts + timedelta(seconds=rng.randint(5, 55))}
    return [a, b]


def _amount_5x_avg(account: dict, ts: datetime, rng: random.Random) -> dict:
    multiplier = rng.uniform(5.0, 12.0)
    return {
        "account_id": account["account_id"],
        "card_last4": account["card_last4"],
        "amount": round(account["avg_amount_30d"] * multiplier, 2),
        "channel": rng.choice(["IBFT", "Mobile Banking", "POS"]),
        "device_id": account["primary_device"] if rng.random() < 0.6
                     else f"DEV-{rng.randint(0xA000, 0xFFFF):04X}",
        "city": account["home_city"],
        "is_international": 0,
        "timestamp": ts,
        "scenario": "amount_5x_avg",
        "is_fraud": 1,
    }


def _offhours_high_value(account: dict, ts: datetime, rng: random.Random) -> dict:
    odd_ts = ts.replace(hour=rng.choice([0, 1, 2, 3, 4]),
                        minute=rng.randint(0, 59),
                        second=rng.randint(0, 59))
    return {
        "account_id": account["account_id"],
        "card_last4": account["card_last4"],
        "amount": round(rng.uniform(500_000, 3_500_000), 2),
        "channel": rng.choice(["IBFT", "Mobile Banking"]),
        "device_id": f"DEV-{rng.randint(0xA000, 0xFFFF):04X}",
        "city": rng.choice(DOMESTIC_CITIES),
        "is_international": 0,
        "timestamp": odd_ts,
        "scenario": "offhours_high_value",
        "is_fraud": 1,
    }


def _rapid_atm_geo(account: dict, ts: datetime, rng: random.Random) -> list[dict]:
    """Two ATM withdrawals in different cities within 30 minutes."""
    cities = rng.sample(DOMESTIC_CITIES, 2)
    rows = []
    for i, city in enumerate(cities):
        rows.append({
            "account_id": account["account_id"],
            "card_last4": account["card_last4"],
            "amount": round(rng.uniform(20_000, 80_000), 2),
            "channel": "ATM",
            "device_id": f"DEV-{rng.randint(0xA000, 0xFFFF):04X}",
            "city": city,
            "is_international": 0,
            "timestamp": ts + timedelta(minutes=i * rng.randint(5, 25)),
            "scenario": "rapid_atm_geo",
            "is_fraud": 1,
        })
    return rows


def _first_international(account: dict, ts: datetime, rng: random.Random) -> dict:
    """International txn on a domestic-only account."""
    return {
        "account_id": account["account_id"],
        "card_last4": account["card_last4"],
        "amount": round(rng.uniform(40_000, 800_000), 2),
        "channel": rng.choice(["POS", "Mobile Banking", "IBFT"]),
        "device_id": f"DEV-{rng.randint(0xA000, 0xFFFF):04X}",
        "city": rng.choice(INTL_CITIES),
        "is_international": 1,
        "timestamp": ts,
        "scenario": "first_international",
        "is_fraud": 1,
    }


# ---------- main generator ----------

def generate_transactions(
    n: int = 12000,
    accounts: int = 250,
    fraud_rate: float = 0.05,
    seed: int = 42,
    end_time: datetime | None = None,
) -> pd.DataFrame:
    """Generate ~n transactions across `accounts` accounts spanning the last 7 days."""
    rng = random.Random(seed)
    np.random.seed(seed)
    end_time = end_time or datetime.now()

    accts = _generate_accounts(accounts, rng)
    domestic_only_accts = [a for a in accts if not a["is_international_capable"]]

    rows: list[dict] = []
    n_fraud = int(n * fraud_rate)
    n_normal = n - n_fraud

    # --- Normal transactions ---
    for _ in range(n_normal):
        a = rng.choice(accts)
        ts = end_time - timedelta(seconds=rng.randint(0, 7 * 24 * 3600))
        ts = ts.replace(hour=rng.choices(range(24),
                                         weights=[1, 1, 1, 1, 1, 2, 4, 6, 7, 8, 8, 9,
                                                  9, 9, 8, 8, 7, 7, 6, 5, 4, 3, 2, 2])[0])
        rows.append(_normal_txn(a, ts, rng))

    # --- Anomaly scenarios (~equal distribution) ---
    per_scenario = n_fraud // 5
    remaining = n_fraud - per_scenario * 5

    def rand_ts():
        return end_time - timedelta(seconds=rng.randint(0, 7 * 24 * 3600))

    for _ in range(per_scenario):
        rows.extend(_duplicate_60s(rng.choice(accts), rand_ts(), rng))
    for _ in range(per_scenario):
        rows.append(_amount_5x_avg(rng.choice(accts), rand_ts(), rng))
    for _ in range(per_scenario):
        rows.append(_offhours_high_value(rng.choice(accts), rand_ts(), rng))
    for _ in range(per_scenario):
        rows.extend(_rapid_atm_geo(rng.choice(accts), rand_ts(), rng))
    for _ in range(per_scenario + remaining):
        if domestic_only_accts:
            rows.append(_first_international(rng.choice(domestic_only_accts), rand_ts(), rng))

    rng.shuffle(rows)

    # Sort by timestamp so derived features (time since last txn) make sense
    rows.sort(key=lambda r: r["timestamp"])

    # IDs + derived features
    df = pd.DataFrame(rows)
    df["transaction_id"] = [f"TXN{200_000 + i:07d}" for i in range(len(df))]

    # Lookup avg_amount_30d and account capability flags
    avg_lookup = {a["account_id"]: a["avg_amount_30d"] for a in accts}
    intl_lookup = {a["account_id"]: int(a["is_international_capable"]) for a in accts}
    df["avg_amount_30d"] = df["account_id"].map(avg_lookup)
    df["is_international_capable"] = df["account_id"].map(intl_lookup)
    df["amount_vs_avg_ratio"] = (df["amount"] / df["avg_amount_30d"]).round(3)
    # Derive numeric channel_id from channel name
    df["channel_id"] = df["channel"].map(CHANNEL_IDS).fillna("CH999")

    # Time-derived
    df["hour"] = df["timestamp"].apply(lambda t: t.hour)
    df["day_of_week"] = df["timestamp"].apply(lambda t: t.weekday())
    df["is_off_hours"] = df["hour"].apply(lambda h: 1 if 0 <= h <= 4 else 0)
    df["is_high_value"] = (df["amount"] >= 500_000).astype(int)

    # Per-account temporal features
    df = df.sort_values(["account_id", "timestamp"]).reset_index(drop=True)
    df["seconds_since_last_account_txn"] = df.groupby("account_id")["timestamp"].diff().dt.total_seconds().fillna(99999)
    df["prev_city"] = df.groupby("account_id")["city"].shift(1)
    df["city_changed_recently"] = ((df["city"] != df["prev_city"])
                                   & (df["seconds_since_last_account_txn"] < 1800)).astype(int)
    df = df.drop(columns=["prev_city"])

    # ISO timestamp for storage
    df["timestamp"] = df["timestamp"].apply(lambda t: t.isoformat(timespec="seconds"))

    cols = [
        "transaction_id", "timestamp", "account_id", "card_last4",
        "amount", "channel", "channel_id", "device_id", "city", "is_international",
        "is_international_capable",
        "hour", "day_of_week", "is_off_hours", "is_high_value",
        "amount_vs_avg_ratio", "seconds_since_last_account_txn",
        "city_changed_recently", "avg_amount_30d", "scenario", "is_fraud",
    ]
    return df[cols]


def save_sample(path: Path, n: int = 12000) -> Path:
    df = generate_transactions(n=n)
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False)
    return path


def generate_one(account: dict | None = None, seed: int | None = None) -> dict:
    """Generate a single transaction for live-stream simulation."""
    rng = random.Random(seed)
    if account is None:
        account = _generate_accounts(1, rng)[0]
    ts = datetime.now()
    pattern = rng.choices(
        ["normal", "duplicate_60s", "amount_5x_avg", "offhours_high_value",
         "rapid_atm_geo", "first_international"],
        weights=[88, 2, 3, 2, 3, 2],
    )[0]
    if pattern == "normal":
        txn = _normal_txn(account, ts, rng)
    elif pattern == "duplicate_60s":
        txn = _duplicate_60s(account, ts, rng)[0]
    elif pattern == "amount_5x_avg":
        txn = _amount_5x_avg(account, ts, rng)
    elif pattern == "offhours_high_value":
        txn = _offhours_high_value(account, ts, rng)
    elif pattern == "rapid_atm_geo":
        txn = _rapid_atm_geo(account, ts, rng)[0]
    else:
        txn = _first_international(account, ts, rng)
    txn["channel_id"] = channel_id_for(txn["channel"])
    return txn


if __name__ == "__main__":
    out = save_sample(Path("data/transactions.csv"))
    print(f"Generated: {out}")
