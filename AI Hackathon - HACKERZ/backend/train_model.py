"""Train a RandomForest fraud classifier on the C-01 schema."""
from __future__ import annotations

from pathlib import Path

import joblib
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import classification_report, precision_recall_fscore_support
from sklearn.model_selection import train_test_split

from backend.data_generator import FEATURE_COLUMNS, NUMERIC_FEATURES, CATEGORICAL_FEATURES

MODEL_PATH = Path("models/fraud_model.pkl")


def _prepare_features(df: pd.DataFrame) -> pd.DataFrame:
    X = df[FEATURE_COLUMNS].copy()
    X = pd.get_dummies(X, columns=CATEGORICAL_FEATURES, prefix=CATEGORICAL_FEATURES)
    return X


def train(csv_path: Path = Path("data/transactions.csv")) -> dict:
    df = pd.read_csv(csv_path)
    y = df["is_fraud"].astype(int)
    X = _prepare_features(df)

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42, stratify=y
    )

    model = RandomForestClassifier(
        n_estimators=200,
        max_depth=14,
        class_weight="balanced",
        n_jobs=-1,
        random_state=42,
    )
    model.fit(X_train, y_train)

    preds = model.predict(X_test)
    precision, recall, f1, _ = precision_recall_fscore_support(
        y_test, preds, average="binary", zero_division=0
    )

    feature_importance = dict(zip(X.columns, model.feature_importances_))

    artifact = {
        "model": model,
        "feature_columns": list(X.columns),
        "feature_importance": feature_importance,
        "metrics": {
            "precision": round(float(precision), 4),
            "recall": round(float(recall), 4),
            "f1": round(float(f1), 4),
        },
    }

    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(artifact, MODEL_PATH)

    print(classification_report(y_test, preds, zero_division=0))
    print(f"Saved model to {MODEL_PATH}")
    return artifact["metrics"]


if __name__ == "__main__":
    train()
