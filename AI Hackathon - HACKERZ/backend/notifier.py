"""Runtime email alerts for flagged & suspicious transactions.

Design:
  - Settings live in memory (recipient, severity, cooldown, on/off).
  - SMTP is optional. If not configured, alerts are written to data/email_alerts.log
    so you can still see exactly what would have been sent.
  - A single daemon worker thread drains a queue so the live stream is never
    blocked by slow SMTP servers.
  - Per-recipient cooldown prevents flooding.

Environment variables for SMTP:
  SMTP_HOST    e.g. smtp.gmail.com / smtp.office365.com
  SMTP_PORT    587 (STARTTLS) or 465 (SSL)
  SMTP_USER    SMTP login (usually your email)
  SMTP_PASS    app password / SMTP password
  SMTP_TLS     "true" (default) for STARTTLS, "false" for plain
  SMTP_SSL     "true" for SMTPS on port 465
  ALERT_FROM   From: address. Defaults to SMTP_USER.
"""
from __future__ import annotations

import logging
import os
import smtplib
import ssl
import threading
import time
from datetime import datetime
from email.message import EmailMessage
from pathlib import Path
from queue import Queue

DEFAULT_RECIPIENT = "rehan.ahmed@avanzasolutions.com"

# ---------- SMTP config (env-driven) ----------

def _smtp_config() -> dict:
    return {
        "host": os.getenv("SMTP_HOST", "").strip(),
        "port": int(os.getenv("SMTP_PORT", "587")),
        "user": os.getenv("SMTP_USER", "").strip(),
        "password": os.getenv("SMTP_PASS", ""),
        "tls": os.getenv("SMTP_TLS", "true").lower() == "true",
        "ssl_": os.getenv("SMTP_SSL", "false").lower() == "true",
        "from_addr": (os.getenv("ALERT_FROM", "").strip()
                      or os.getenv("SMTP_USER", "").strip()
                      or "fraudlens@localhost"),
        # Always-on Cc recipients (comma-separated). Copied on every alert.
        "cc": [a.strip() for a in os.getenv("ALERT_TO", "").split(",") if a.strip()],
    }


def _smtp_configured() -> bool:
    cfg = _smtp_config()
    return bool(cfg["host"] and cfg["user"] and cfg["password"])


# ---------- runtime settings ----------

_settings = {
    "enabled": True,
    "severity": "Flagged",          # "Flagged" or "Suspicious" (latter = both)
    "recipient": DEFAULT_RECIPIENT,
    "cooldown_seconds": 15,
    "min_amount_pkr": 0,            # 0 = no minimum
}
_last_sent = 0.0

LOG_PATH = Path("data/email_alerts.log")
log = logging.getLogger("fraudlens.notifier")


def get_settings() -> dict:
    cfg = _smtp_config()
    return {
        **_settings,
        "smtp_configured": _smtp_configured(),
        "smtp_host": cfg["host"] or None,
        "always_cc": cfg["cc"],
        "fallback_log": str(LOG_PATH),
    }


def update_settings(payload: dict) -> dict:
    if "enabled" in payload:          _settings["enabled"] = bool(payload["enabled"])
    if "severity" in payload:
        v = payload["severity"]
        if v in ("Flagged", "Suspicious"):
            _settings["severity"] = v
    if "recipient" in payload:
        v = (payload["recipient"] or "").strip()
        if v:
            _settings["recipient"] = v
    if "cooldown_seconds" in payload:
        _settings["cooldown_seconds"] = max(0, int(payload["cooldown_seconds"]))
    if "min_amount_pkr" in payload:
        _settings["min_amount_pkr"] = max(0, float(payload["min_amount_pkr"]))
    return get_settings()


def should_alert(txn: dict) -> bool:
    """Apply settings + cooldown to decide if this txn deserves an alert."""
    global _last_sent
    if not _settings["enabled"]:
        return False
    cls = txn.get("classification")
    if _settings["severity"] == "Flagged":
        if cls != "Flagged":
            return False
    else:  # "Suspicious" mode includes both
        if cls not in ("Flagged", "Suspicious"):
            return False
    if float(txn.get("amount", 0)) < _settings["min_amount_pkr"]:
        return False

    now = time.time()
    if now - _last_sent < _settings["cooldown_seconds"]:
        return False
    _last_sent = now
    return True


# ---------- email building ----------

CLS_COLORS = {
    "Flagged":    {"bg": "#fee2e2", "border": "#ef4444", "text": "#991b1b", "label": "FLAGGED"},
    "Suspicious": {"bg": "#fef3c7", "border": "#f59e0b", "text": "#92400e", "label": "SUSPICIOUS"},
    "Normal":     {"bg": "#dcfce7", "border": "#10b981", "text": "#166534", "label": "NORMAL"},
}


def _money(n) -> str:
    try:
        return f"PKR {float(n):,.2f}"
    except Exception:
        return f"PKR {n}"


def build_email(txn: dict) -> tuple[str, str, str]:
    """Return (subject, plain_body, html_body)."""
    cls = txn.get("classification", "Normal")
    color = CLS_COLORS.get(cls, CLS_COLORS["Normal"])
    subject = (
        f"[FraudLens] {color['label']} — {txn.get('channel','?')} "
        f"{_money(txn.get('amount'))} on {txn.get('account_id','?')}"
    )

    summary = (txn.get("summary") or txn.get("flag_label")
               or f"Risk score {int(txn.get('risk_score', 0))}")

    plain = (
        f"[ HACKERZ ]  FraudLens runtime alert\n"
        f"=====================================\n\n"
        f"Classification : {cls}\n"
        f"Risk score     : {int(txn.get('risk_score', 0))}\n"
        f"Flag type      : {txn.get('flag_type', 'n/a')}\n"
        f"Reason         : {summary}\n\n"
        f"Transaction    : {txn.get('transaction_id')}\n"
        f"Time           : {txn.get('timestamp')}\n"
        f"Account        : {txn.get('account_id')}  (•••• {txn.get('card_last4', '')})\n"
        f"Amount         : {_money(txn.get('amount'))}\n"
        f"Channel        : {txn.get('channel')}\n"
        f"City           : {txn.get('city')}{'  (international)' if txn.get('is_international') else ''}\n"
        f"Device         : {txn.get('device_id')}\n\n"
        f"-- FraudLens (automated alert)\n"
    )

    intl_badge = (
        '<span style="background:#dbeafe;color:#1e40af;padding:2px 8px;'
        'border-radius:999px;font-size:11px;font-weight:600;margin-left:6px;">INTL</span>'
        if txn.get("is_international") else ""
    )

    html = f"""\
<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>FraudLens Alert</title></head>
<body style="margin:0;padding:24px;background:#f1f5f9;font-family:'Segoe UI',Helvetica,Arial,sans-serif;color:#1e293b;">
  <div style="max-width:560px;margin:0 auto;background:#ffffff;border-radius:14px;overflow:hidden;box-shadow:0 8px 24px rgba(15,23,42,0.08);">
    <div style="background:linear-gradient(135deg,#8b5cf6,#3b82f6);padding:18px 24px;color:#fff;">
      <div style="display:flex;align-items:center;gap:10px;font-size:11px;letter-spacing:0.16em;text-transform:uppercase;opacity:0.95;">
        <span style="background:rgba(255,255,255,0.22);padding:3px 10px;border-radius:6px;font-weight:800;letter-spacing:0.22em;">HACKERZ</span>
        <span style="opacity:0.85;">FraudLens · Runtime Alert</span>
      </div>
      <div style="font-size:22px;font-weight:700;margin-top:8px;">{cls} transaction detected</div>
    </div>
    <div style="padding:22px 24px;">
      <div style="display:inline-block;background:{color['bg']};color:{color['text']};border:1px solid {color['border']};
                  padding:4px 12px;border-radius:999px;font-size:12px;font-weight:700;letter-spacing:0.06em;">
        {color['label']} · Risk {int(txn.get('risk_score', 0))}/100
      </div>
      <p style="margin:14px 0 18px;font-size:15px;line-height:1.5;color:#334155;">{summary}</p>

      <table cellpadding="0" cellspacing="0" style="width:100%;font-size:14px;border-collapse:collapse;">
        <tr><td style="padding:8px 0;color:#64748b;width:140px;">Transaction</td>
            <td style="padding:8px 0;font-family:ui-monospace,Menlo,Consolas,monospace;">{txn.get('transaction_id','')}</td></tr>
        <tr><td style="padding:8px 0;color:#64748b;border-top:1px solid #e2e8f0;">Time</td>
            <td style="padding:8px 0;border-top:1px solid #e2e8f0;">{txn.get('timestamp','')}</td></tr>
        <tr><td style="padding:8px 0;color:#64748b;border-top:1px solid #e2e8f0;">Account</td>
            <td style="padding:8px 0;border-top:1px solid #e2e8f0;font-family:ui-monospace,Menlo,Consolas,monospace;">
              {txn.get('account_id','')} &nbsp; <span style="color:#64748b;">•••• {txn.get('card_last4','')}</span></td></tr>
        <tr><td style="padding:8px 0;color:#64748b;border-top:1px solid #e2e8f0;">Amount</td>
            <td style="padding:8px 0;border-top:1px solid #e2e8f0;font-weight:700;">{_money(txn.get('amount'))}</td></tr>
        <tr><td style="padding:8px 0;color:#64748b;border-top:1px solid #e2e8f0;">Channel</td>
            <td style="padding:8px 0;border-top:1px solid #e2e8f0;">{txn.get('channel','')}</td></tr>
        <tr><td style="padding:8px 0;color:#64748b;border-top:1px solid #e2e8f0;">City</td>
            <td style="padding:8px 0;border-top:1px solid #e2e8f0;">{txn.get('city','')}{intl_badge}</td></tr>
        <tr><td style="padding:8px 0;color:#64748b;border-top:1px solid #e2e8f0;">Device</td>
            <td style="padding:8px 0;border-top:1px solid #e2e8f0;font-family:ui-monospace,Menlo,Consolas,monospace;">{txn.get('device_id','')}</td></tr>
        <tr><td style="padding:8px 0;color:#64748b;border-top:1px solid #e2e8f0;">Flag type</td>
            <td style="padding:8px 0;border-top:1px solid #e2e8f0;">{txn.get('flag_type','—')}</td></tr>
      </table>
    </div>
    <div style="background:#f8fafc;padding:14px 24px;color:#94a3b8;font-size:12px;text-align:center;border-top:1px solid #e2e8f0;">
      You received this because you are subscribed to FraudLens runtime alerts.<br/>
      <span style="font-weight:700;letter-spacing:0.18em;color:#6366f1;">HACKERZ</span>
      &nbsp;·&nbsp; AI Fraud Intelligence Team
    </div>
  </div>
</body></html>
"""
    return subject, plain, html


# ---------- delivery ----------

def _log_alert(recipient: str, subject: str, plain: str, cc: list[str] | None = None) -> None:
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    cc_line = f"Cc: {', '.join(cc)}\n" if cc else ""
    with LOG_PATH.open("a", encoding="utf-8") as f:
        f.write("=" * 78 + "\n")
        f.write(f"[{datetime.now().isoformat(timespec='seconds')}] To: {recipient}\n")
        if cc_line:
            f.write(cc_line)
        f.write(f"Subject: {subject}\n\n")
        f.write(plain)
        f.write("\n")


def _smtp_send(recipient: str, subject: str, plain: str, html: str,
               cc: list[str] | None = None) -> None:
    cfg = _smtp_config()
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = cfg["from_addr"]
    msg["To"] = recipient
    if cc:
        msg["Cc"] = ", ".join(cc)
    msg.set_content(plain)
    msg.add_alternative(html, subtype="html")

    # All envelope recipients = primary To + Ccs (de-duplicated)
    all_recipients = list({r for r in [recipient, *(cc or [])] if r})

    if cfg["ssl_"]:
        ctx = ssl.create_default_context()
        with smtplib.SMTP_SSL(cfg["host"], cfg["port"], context=ctx, timeout=15) as smtp:
            smtp.login(cfg["user"], cfg["password"])
            smtp.send_message(msg, to_addrs=all_recipients)
    else:
        with smtplib.SMTP(cfg["host"], cfg["port"], timeout=15) as smtp:
            smtp.ehlo()
            if cfg["tls"]:
                smtp.starttls(context=ssl.create_default_context())
                smtp.ehlo()
            smtp.login(cfg["user"], cfg["password"])
            smtp.send_message(msg, to_addrs=all_recipients)


# ---------- async worker ----------

_queue: "Queue[dict]" = Queue()
_worker_started = False
_worker_lock = threading.Lock()


def _worker_loop() -> None:
    while True:
        item = _queue.get()
        try:
            recipient = item["recipient"]
            cc = _smtp_config()["cc"]            # always-on Cc from ALERT_TO
            subject, plain, html = build_email(item["txn"])
            # Always log so the operator can verify what was sent
            _log_alert(recipient, subject, plain, cc=cc)
            if _smtp_configured():
                try:
                    _smtp_send(recipient, subject, plain, html, cc=cc)
                    log.info("alert sent to %s (cc=%s) for %s",
                             recipient, cc, item["txn"].get("transaction_id"))
                except Exception as e:
                    log.warning("SMTP send failed: %s", e)
                    _log_alert(recipient, "[SMTP FAILED] " + subject,
                               f"SMTP error: {e}\n\n{plain}", cc=cc)
        except Exception as e:
            log.exception("notifier worker error: %s", e)
        finally:
            _queue.task_done()


def _ensure_worker() -> None:
    global _worker_started
    if _worker_started:
        return
    with _worker_lock:
        if _worker_started:
            return
        t = threading.Thread(target=_worker_loop, daemon=True, name="fraudlens-mailer")
        t.start()
        _worker_started = True


# ---------- public API ----------

def maybe_alert(txn: dict) -> bool:
    """Called from the live stream; respects settings + cooldown."""
    if not should_alert(txn):
        return False
    _ensure_worker()
    _queue.put({"txn": dict(txn), "recipient": _settings["recipient"]})
    return True


def send_test(recipient: str | None = None) -> dict:
    """Force-send a test email regardless of throttling."""
    sample = {
        "transaction_id": "TXN-TEST-0001",
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "account_id": "ACC01234",
        "card_last4": "4242",
        "amount": 750_000,
        "channel": "IBFT",
        "device_id": "DEV-TEST",
        "city": "Karachi",
        "is_international": 0,
        "classification": "Flagged",
        "flag_type": "offhours_high_value",
        "risk_score": 95,
        "summary": "Test alert from FraudLens — confirms your alert pipeline is wired up.",
    }
    target = (recipient or _settings["recipient"]).strip()
    _ensure_worker()
    _queue.put({"txn": sample, "recipient": target})
    return {"queued": True, "recipient": target, "smtp_configured": _smtp_configured()}


def recent_log(n: int = 50) -> list[str]:
    if not LOG_PATH.exists():
        return []
    text = LOG_PATH.read_text(encoding="utf-8", errors="replace")
    blocks = text.split("=" * 78 + "\n")
    blocks = [b for b in blocks if b.strip()]
    return blocks[-n:][::-1]
