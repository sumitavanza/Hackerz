"""Score transactions: combine ML probability with rule engine for final classification."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from backend.data_generator import FEATURE_COLUMNS, CATEGORICAL_FEATURES
from backend import rules

MODEL_PATH = Path("models/fraud_model.pkl")


@lru_cache(maxsize=1)
def load_artifact() -> dict:
    if not MODEL_PATH.exists():
        raise FileNotFoundError(
            f"Model not found at {MODEL_PATH}. Run: python -m backend.setup"
        )
    return joblib.load(MODEL_PATH)


def _encode(df: pd.DataFrame, feature_columns: list[str]) -> pd.DataFrame:
    X = df[FEATURE_COLUMNS].copy()
    X = pd.get_dummies(X, columns=CATEGORICAL_FEATURES, prefix=CATEGORICAL_FEATURES)
    for col in feature_columns:
        if col not in X.columns:
            X[col] = 0
    return X[feature_columns]


def score_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    """Add risk_score, classification, flag_type, flag_label to df."""
    art = load_artifact()
    model = art["model"]
    X = _encode(df, art["feature_columns"])
    ml_probs = model.predict_proba(X)[:, 1]
    ml_scores = np.round(ml_probs * 100, 2)

    out = df.copy()
    out["ml_score"] = ml_scores

    classifications, flag_types, flag_labels, final_scores = [], [], [], []
    for i, (_, row) in enumerate(out.iterrows()):
        rule_hit = rules.evaluate(row.to_dict())
        score, cls = rules.combine_score(float(ml_scores[i]), rule_hit)
        final_scores.append(score)
        classifications.append(cls)
        flag_types.append(rule_hit.flag_type if rule_hit else ("ml_anomaly" if score >= 30 else "none"))
        flag_labels.append(rule_hit.label if rule_hit else (
            "ML model detected anomalous pattern" if score >= 30 else "Within normal range"
        ))

    out["risk_score"] = final_scores
    out["classification"] = classifications
    out["flag_type"] = flag_types
    out["flag_label"] = flag_labels
    return out


def top_contributing_features(row: pd.Series, k: int = 4) -> list[tuple[str, float]]:
    """Heuristic per-instance importance."""
    art = load_artifact()
    importance = art["feature_importance"]
    contrib: dict[str, float] = {}

    contrib["amount"] = importance.get("amount", 0) * min(float(row["amount"]) / 50000.0, 5.0)
    contrib["amount_vs_avg_ratio"] = importance.get("amount_vs_avg_ratio", 0) * min(
        float(row.get("amount_vs_avg_ratio", 1)) / 2.0, 6.0
    )
    contrib["hour"] = importance.get("hour", 0) * (2.0 if row.get("is_off_hours") else 0.3)
    contrib["is_international"] = importance.get("is_international", 0) * (3.0 if row.get("is_international") else 0.1)
    contrib["seconds_since_last_account_txn"] = importance.get("seconds_since_last_account_txn", 0) * (
        3.0 if float(row.get("seconds_since_last_account_txn", 99999)) < 60 else 0.3
    )
    contrib["city_changed_recently"] = importance.get("city_changed_recently", 0) * (
        3.0 if row.get("city_changed_recently") else 0.2
    )
    contrib["is_high_value"] = importance.get("is_high_value", 0) * (2.5 if row.get("is_high_value") else 0.2)

    channel_key = f"channel_{row.get('channel')}"
    contrib["channel"] = importance.get(channel_key, 0)

    return sorted(contrib.items(), key=lambda kv: kv[1], reverse=True)[:k]
