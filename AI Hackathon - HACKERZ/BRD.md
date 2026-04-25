# Business Requirements Document (BRD)
## Project: FraudLens — AI-Powered Fraud Detection & Triage System

---

### 1. Document Control

| Field | Detail |
|---|---|
| Project Name | FraudLens |
| Document Version | 1.0 |
| Date | 2026-04-24 |
| Status | Draft — Proposal Stage |
| Prepared For | Hackathon Submission |

---

### 2. Executive Summary

Fraud analysts currently review ~12,000 transactions per day manually, despite less than 2% (~240) being genuinely fraudulent. This results in ~98% of analyst effort being spent on legitimate transactions, creating operational inefficiency, analyst fatigue, and delayed response to real fraud.

**FraudLens** is a lightweight web application that uses machine learning and AI-generated explanations to automatically score, triage, and prioritize transactions. Analysts focus only on high-risk cases, reducing review volume by an estimated **85–90%** while maintaining or improving fraud-catch rates.

---

### 3. Business Objectives

| # | Objective | Target KPI |
|---|---|---|
| O1 | Reduce manual review volume | >= 85% reduction (12,000 -> <= 1,800/day) |
| O2 | Maintain fraud detection accuracy | Recall >= 95% on known fraud |
| O3 | Improve analyst decision speed | Average review time down 50% per case |
| O4 | Increase trust via explainability | 100% of flagged cases carry a human-readable reason |
| O5 | Operate at zero infrastructure cost | Fully local deployment, no paid APIs |

---

### 4. Scope

#### 4.1 In Scope
- Ingestion of transaction data (CSV or simulated batch)
- ML-based fraud risk scoring (0-100)
- Automatic triage into three buckets: Auto-Clear / Review / Block
- Analyst dashboard with prioritized queue
- Transaction detail view with feature explanations
- Rule-based natural-language explanations (template engine)
- Analyst actions: Approve / Reject / Escalate
- Metrics dashboard showing workload reduction, precision, recall

#### 4.2 Out of Scope
- Real-time payment gateway integration
- Production deployment / cloud hosting
- User authentication & role management (single-user demo)
- Continuous model retraining pipeline
- Regulatory compliance (PCI-DSS, GDPR)
- Mobile application

---

### 5. Stakeholders

| Role | Responsibility |
|---|---|
| Fraud Analyst | Primary end-user - reviews flagged transactions |
| Fraud Operations Manager | Monitors team performance & KPIs |
| Data Science Team | Maintains ML model quality |
| Hackathon Judges | Evaluates solution viability |

---

### 6. Business Requirements

- **BR-01** The system shall accept transactions in batch (CSV upload or synthetic generation) and process them for scoring.
- **BR-02** The system shall assign each transaction a fraud risk score between 0 and 100 using a trained ML model.
- **BR-03** The system shall automatically categorize transactions: Auto-Clear (0-30), Review (31-75), Block (76-100).
- **BR-04** Analysts shall see pending transactions sorted by risk score (highest first).
- **BR-05** Each flagged transaction shall display top contributing features plus a human-readable reason.
- **BR-06** Analysts shall mark each transaction as Approved, Rejected (Fraud), or Escalated, with the decision persisted.
- **BR-07** The system shall display workload reduction, model precision, recall, F1, and analyst throughput.
- **BR-08** The system shall run entirely on a local machine without internet or paid API dependencies.

---

### 7. Functional Requirements Summary

| ID | Feature | Priority |
|---|---|---|
| FR-01 | CSV transaction upload / sample generator | Must |
| FR-02 | ML scoring engine | Must |
| FR-03 | Triage bucketing | Must |
| FR-04 | Queue view (sortable, filterable) | Must |
| FR-05 | Transaction detail view | Must |
| FR-06 | Template-based explanations | Must |
| FR-07 | Analyst action buttons | Must |
| FR-08 | Metrics dashboard | Must |
| FR-09 | Export reviewed cases (CSV) | Could |

---

### 8. Non-Functional Requirements

| Category | Requirement |
|---|---|
| Performance | Score 12,000 txns in < 30 seconds |
| Usability | Analyst can action a case in <= 3 clicks |
| Reliability | Handles malformed CSVs gracefully |
| Portability | Runs on Windows 10/11 with Python 3.10+ |
| Cost | $0 infrastructure, $0 API spend |
| Response time | Dashboard interactions < 500 ms |

---

### 9. Assumptions

- Synthetic dataset is representative enough for a demo.
- A single analyst uses the system (no concurrency needed).
- Transactions are provided in batch, not streaming.
- Template-based explanations are acceptable (no cloud AI required).

---

### 10. Constraints

- No paid cloud services or APIs.
- No deployment - local demo only.
- Hackathon timeframe limits scope to MVP features.
- Model trained on synthetic data, not live banking data.

---

### 11. Risks & Mitigation

| Risk | Impact | Mitigation |
|---|---|---|
| Model produces too many false positives | High | Tune thresholds; start conservative |
| Dataset imbalance affects training | High | Use class weights in RandomForest |
| Analysts distrust "black-box" scoring | High | Feature attributions + plain-text reasons |

---

### 12. Success Criteria

1. End-to-end demo scores 12,000 transactions and surfaces the top-risk cases in under a minute.
2. >= 85% of transactions are auto-cleared without analyst touch.
3. Each flagged case has a clear, analyst-readable explanation.
4. Metrics dashboard visibly proves workload reduction.
5. Entire system runs locally at zero cost.
