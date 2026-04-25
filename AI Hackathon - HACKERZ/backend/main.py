"""FastAPI app — C-01 Smart Transaction Anomaly Detector."""
from __future__ import annotations

import csv
import io
import json
import os
from datetime import datetime
from pathlib import Path

import pandas as pd
from fastapi import (
    FastAPI, HTTPException, UploadFile, File, Query, Depends, Request,
)
from fastapi.responses import FileResponse, StreamingResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from starlette.middleware.sessions import SessionMiddleware

from backend import auth, db, notifier
from backend.data_generator import generate_transactions
from backend.explainer import detailed_explanation
from backend.scoring import score_dataframe
from backend.stream import event_stream

STATIC_DIR = Path("static")
SECRET_KEY = os.environ.get("FRAUDLENS_SECRET", "fraudlens-dev-secret-change-me")

app = FastAPI(title="FraudLens — C-01 Anomaly Detector", version="2.1.0")
app.add_middleware(SessionMiddleware, secret_key=SECRET_KEY,
                   max_age=8 * 60 * 60, same_site="lax", https_only=False)


# ---------- helpers ----------

def _score_and_store(df: pd.DataFrame) -> int:
    scored = score_dataframe(df)
    rows = []
    now = datetime.now().isoformat(timespec="seconds")
    for _, row in scored.iterrows():
        expl = detailed_explanation(row)
        rec = row.to_dict()
        rec["explanation"] = json.dumps(expl)
        rec["ingested_at"] = now
        rows.append(rec)
    return db.insert_many(rows)


# ---------- AUTH ----------

class LoginPayload(BaseModel):
    username: str
    password: str


@app.post("/api/auth/login")
def login(payload: LoginPayload, request: Request):
    user = db.find_user(payload.username.strip())
    if not user or not auth.verify_password(payload.password, user["password_hash"], user["salt"]):
        raise HTTPException(status_code=401, detail="Invalid username or password")
    session_user = {
        "id": user["id"],
        "username": user["username"],
        "role": user["role"],
        "full_name": user["full_name"] or user["username"],
    }
    request.session["user"] = session_user
    return session_user


@app.post("/api/auth/logout")
def logout(request: Request):
    request.session.clear()
    return {"ok": True}


@app.get("/api/auth/me")
def me(user: dict = Depends(auth.current_user)):
    return user


# ---------- public health ----------

@app.get("/api/health")
def health():
    return {"status": "ok"}


# ---------- DATA endpoints (all protected) ----------

class ActionPayload(BaseModel):
    action: str  # approve | reject | escalate


@app.post("/api/generate")
def generate_batch(n: int = 12000, user: dict = Depends(auth.current_user)):
    df = generate_transactions(n=n, seed=int(datetime.now().timestamp()) % 10000)
    db.clear_all()
    count = _score_and_store(df)
    return {"inserted": count}


@app.post("/api/upload")
async def upload_csv(file: UploadFile = File(...), user: dict = Depends(auth.current_user)):
    contents = await file.read()
    try:
        df = pd.read_csv(io.BytesIO(contents))
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Invalid CSV: {e}")

    required = {
        "transaction_id", "timestamp", "account_id", "card_last4", "amount",
        "channel", "device_id", "city", "is_international",
        "hour", "day_of_week", "is_off_hours", "is_high_value",
        "amount_vs_avg_ratio", "seconds_since_last_account_txn",
        "city_changed_recently", "avg_amount_30d",
    }
    missing = required - set(df.columns)
    if missing:
        raise HTTPException(status_code=400, detail=f"Missing columns: {sorted(missing)}")

    if "is_fraud" not in df.columns:
        df["is_fraud"] = 0
    if "scenario" not in df.columns:
        df["scenario"] = "unknown"
    if "is_international_capable" not in df.columns:
        df["is_international_capable"] = 0
    if "channel_id" not in df.columns:
        from backend.data_generator import CHANNEL_IDS
        df["channel_id"] = df["channel"].map(CHANNEL_IDS).fillna("CH999")

    db.clear_all()
    count = _score_and_store(df)
    return {"inserted": count}


@app.get("/api/transactions")
def list_txns(
    classification: str | None = None,
    channel: str | None = None,
    account_id: str | None = None,
    flag_type: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    search: str | None = None,
    limit: int = Query(default=200, le=2000),
    user: dict = Depends(auth.current_user),
):
    return db.list_transactions(
        classification=classification, channel=channel,
        account_id=account_id, flag_type=flag_type,
        date_from=date_from, date_to=date_to,
        search=search, limit=limit,
    )


@app.get("/api/transactions/export")
def export_transactions(
    classification: str | None = None,
    channel: str | None = None,
    account_id: str | None = None,
    flag_type: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    search: str | None = None,
    limit: int = Query(default=10000, le=50000),
    user: dict = Depends(auth.current_user),
):
    """Export the current filtered queue as CSV — same filters as /api/transactions."""
    rows = db.list_transactions(
        classification=classification, channel=channel,
        account_id=account_id, flag_type=flag_type,
        date_from=date_from, date_to=date_to,
        search=search, limit=limit,
    )

    fields = [
        "transaction_id", "timestamp", "account_id", "card_last4", "amount",
        "channel", "channel_id", "device_id", "city", "is_international",
        "risk_score", "classification", "flag_type", "flag_label", "status",
        "ingested_at",
    ]

    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=fields, extrasaction="ignore")
    writer.writeheader()
    for r in rows:
        writer.writerow(r)

    filename = f"transactions_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
    return Response(
        content=buf.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Row-Count": str(len(rows)),
        },
    )


@app.get("/api/transactions/{txn_id}")
def get_txn(txn_id: str, user: dict = Depends(auth.current_user)):
    txn = db.get_transaction(txn_id)
    if not txn:
        raise HTTPException(status_code=404, detail="Transaction not found")
    return txn


@app.post("/api/transactions/{txn_id}/action")
def action_txn(txn_id: str, payload: ActionPayload, user: dict = Depends(auth.current_user)):
    action = payload.action.lower()
    if action not in {"approve", "reject", "escalate"}:
        raise HTTPException(status_code=400, detail="action must be approve|reject|escalate")
    ok = db.set_status(txn_id, action, datetime.now().isoformat(timespec="seconds"))
    if not ok:
        raise HTTPException(status_code=404, detail="Transaction not found")
    return {"ok": True, "status": action}


@app.get("/api/metrics")
def get_metrics(user: dict = Depends(auth.current_user)):
    return db.metrics()


@app.get("/api/filters")
def get_filters(user: dict = Depends(auth.current_user)):
    return db.filter_options()


# ---------- ALERTS ----------

class AlertSettings(BaseModel):
    enabled: bool | None = None
    severity: str | None = None              # "Flagged" | "Suspicious"
    recipient: str | None = None
    cooldown_seconds: int | None = None
    min_amount_pkr: float | None = None


class TestAlert(BaseModel):
    recipient: str | None = None


@app.get("/api/alerts/settings")
def alert_settings(user: dict = Depends(auth.current_user)):
    return notifier.get_settings()


@app.post("/api/alerts/settings")
def update_alert_settings(payload: AlertSettings, user: dict = Depends(auth.current_user)):
    return notifier.update_settings(payload.model_dump(exclude_none=True))


@app.post("/api/alerts/test")
def test_alert(payload: TestAlert | None = None, user: dict = Depends(auth.current_user)):
    return notifier.send_test((payload.recipient if payload else None))


@app.get("/api/alerts/log")
def alert_log(n: int = 30, user: dict = Depends(auth.current_user)):
    return {"entries": notifier.recent_log(n)}


@app.get("/api/stream")
async def stream(request: Request, interval: float = 1.5):
    """SSE stream of newly-scored transactions (session-protected)."""
    if not request.session.get("user"):
        return JSONResponse({"detail": "Not authenticated"}, status_code=401)
    headers = {
        "Cache-Control": "no-cache",
        "Connection": "keep-alive",
        "X-Accel-Buffering": "no",
    }
    return StreamingResponse(
        event_stream(interval_seconds=interval),
        media_type="text/event-stream",
        headers=headers,
    )


# ---------- static SPA ----------

if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/login")
def login_page():
    return FileResponse(STATIC_DIR / "login.html")


@app.get("/")
def index(request: Request):
    if not request.session.get("user"):
        # Browser navigates to /login client-side, but we also redirect server-side.
        return FileResponse(STATIC_DIR / "login.html")
    return FileResponse(STATIC_DIR / "index.html")
