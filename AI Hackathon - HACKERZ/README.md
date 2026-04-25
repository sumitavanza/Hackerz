# FraudLens — C-01 Smart Transaction Anomaly Detector

Real-time AI monitoring of banking transaction streams with explainable fraud signals.

## What it does

- **Live transaction stream** (Server-Sent Events) — simulates an incoming banking feed
- **AI engine** classifies each transaction as **Normal**, **Suspicious**, or **Flagged** with a confidence score
- **Explainable alert cards** — every flagged transaction shows *why*: unusual amount, off-hours, new device, rapid sequence, etc.
- **Filter & search** — by date range, channel, account ID, flag type, or free-text search
- **Summary KPI bar** — total transactions, flagged count, suspicious count, estimated risk exposure (PKR), detection recall

## Anomaly scenarios detected

The hybrid engine combines a **RandomForest classifier** with a **deterministic rule engine** for the five required scenarios:

| Scenario | Rule |
|---|---|
| Duplicate transaction | Same account, < 60 seconds apart |
| Amount anomaly | Amount ≥ 5x the account's 30-day average |
| Off-hours high-value | Hour 0:00–4:59 AND amount ≥ PKR 500,000 |
| Rapid ATM withdrawals | ATM channel, different city, < 30 minutes apart |
| First international | International transaction on a domestic-only account |

Anything not caught by a rule is still scored by the ML model — caught as `ml_anomaly`.

## Channels

IBFT · Bill Payment · ATM · POS · Mobile Banking

## Quick Start (Windows)

```bash
# 1. Create virtual environment
python -m venv .venv
.venv\Scripts\activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. One-time setup: generate synthetic data, train model, init DB
python -m backend.setup

# 4. Run the server
python -m uvicorn backend.main:app --reload

# 5. Open your browser
# http://localhost:8000
```

## Project Structure

```
.
├── BRD.md                      # Business Requirements Document
├── presentation/               # PPT, PDF and BRD diagram
├── backend/
│   ├── main.py                 # FastAPI app + routes (incl. /api/stream SSE)
│   ├── data_generator.py       # PKR txns w/ channels, accounts, geo, scenarios
│   ├── rules.py                # Deterministic 5-scenario rule engine
│   ├── scoring.py              # ML scoring + rule fusion
│   ├── explainer.py            # Plain-English explanations
│   ├── stream.py               # SSE live-stream simulator
│   ├── train_model.py          # RandomForest training
│   ├── db.py                   # SQLite + filters + metrics
│   └── setup.py                # One-shot bootstrap
├── static/
│   ├── index.html              # SPA — Live / Queue / Metrics / Tools
│   ├── app.js                  # SSE client, filters, charts
│   └── style.css               # Hyper blockchain theme (dark)
├── data/                       # Generated CSV + SQLite (gitignored)
└── models/                     # Trained model artifacts (gitignored)
```

## Dashboard tabs

| Tab | Purpose |
|---|---|
| **Live Feed** | Toggle `Start Stream` to ingest a synthetic live feed (one txn / 1.5s). New rows flash in. |
| **Queue** | Paginated, filterable view over all transactions. Click any row for full detail. |
| **Metrics** | Classification donut, flag-type breakdown, per-channel volume, confusion matrix, KPIs. |
| **Tools** | Regenerate synthetic batch (configurable size) or upload your own CSV. |

## API

| Endpoint | Description |
|---|---|
| `GET /api/stream?interval=1.5` | Server-Sent Events stream of newly-scored transactions |
| `GET /api/transactions` | Filtered list (`classification`, `channel`, `account_id`, `flag_type`, `date_from`, `date_to`, `search`, `limit`) |
| `GET /api/transactions/{id}` | Full detail with explanation |
| `POST /api/transactions/{id}/action` | Mark `approve` / `reject` / `escalate` |
| `GET /api/metrics` | KPIs incl. risk exposure, channel breakdown, flag-type counts |
| `GET /api/filters` | Distinct values for filter dropdowns |
| `POST /api/generate?n=12000` | Regenerate a batch |
| `POST /api/upload` | Upload a CSV with the C-01 schema |

## Cost

$0 — fully local, no paid APIs.
