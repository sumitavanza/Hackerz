"""One-shot bootstrap: generate data, train model, init DB, load initial batch."""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import pandas as pd

from backend import auth, db
from backend.data_generator import save_sample
from backend.explainer import detailed_explanation
from backend.scoring import score_dataframe
from backend.train_model import train


DEFAULT_USERS = [
    ("admin",   "admin123",   "admin",   "Administrator"),
    ("analyst", "analyst123", "analyst", "Fraud Analyst"),
]


def _seed_users() -> None:
    for username, password, role, full_name in DEFAULT_USERS:
        if db.find_user(username):
            continue
        h, salt = auth.hash_password(password)
        if db.create_user(username, h, salt, role, full_name):
            print(f"      seeded user: {username} / {password}  (role: {role})")


def run() -> None:
    print("[1/4] Generating synthetic banking transactions (PKR, with C-01 scenarios)...")
    csv_path = save_sample(Path("data/transactions.csv"), n=12000)

    print("[2/4] Training model...")
    metrics = train(csv_path)
    print(f"      metrics: {metrics}")

    print("[3/4] Initializing database + seeding users...")
    db.init_db()
    db.clear_all()
    _seed_users()

    print("[4/4] Scoring + loading initial batch...")
    df = pd.read_csv(csv_path)
    scored = score_dataframe(df)
    rows = []
    now = datetime.now().isoformat(timespec="seconds")
    for _, row in scored.iterrows():
        expl = detailed_explanation(row)
        rec = row.to_dict()
        rec["explanation"] = json.dumps(expl)
        rec["ingested_at"] = now
        rows.append(rec)
    inserted = db.insert_many(rows)
    print(f"      inserted {inserted} transactions")

    print("Done. Start the server with:")
    print("  python -m uvicorn backend.main:app --reload")


if __name__ == "__main__":
    run()
