// FraudLens — C-01 Smart Transaction Anomaly Detector

const state = {
  filters: {},
  charts: { cls: null, channel: null },
  sse: null,
  liveOn: false,
  liveCount: 0,
};

// ---------- utils ----------
const $ = (sel) => document.querySelector(sel);
const $$ = (sel) => document.querySelectorAll(sel);

const fmtMoney = (n) => "PKR " + new Intl.NumberFormat("en-PK").format(Math.round(n || 0));
const fmtMoneyShort = (n) => {
  n = n || 0;
  if (n >= 1e9) return "PKR " + (n / 1e9).toFixed(2) + "B";
  if (n >= 1e6) return "PKR " + (n / 1e6).toFixed(2) + "M";
  if (n >= 1e3) return "PKR " + (n / 1e3).toFixed(1) + "k";
  return "PKR " + Math.round(n);
};
const fmtTime = (iso) => (iso ? new Date(iso).toLocaleString() : "—");
const fmtPct = (n) => (n * 100).toFixed(1) + "%";

function riskStyle(score) {
  if (score >= 70)
    return { bar: "linear-gradient(90deg, #ef4444, #ec4899)", glow: "rgba(239,68,68,0.55)", text: "#fca5a5" };
  if (score >= 30)
    return { bar: "linear-gradient(90deg, #f59e0b, #ec4899)", glow: "rgba(245,158,11,0.55)", text: "#fbbf24" };
  return { bar: "linear-gradient(90deg, #10b981, #06b6d4)", glow: "rgba(16,185,129,0.45)", text: "#6ee7b7" };
}

function classBadge(c) {
  const k = (c || "Normal").toLowerCase();
  return `<span class="badge badge-${k}">${c || "Normal"}</span>`;
}
function statusBadge(s) {
  if (!s || s === "pending") return `<span class="badge badge-pending">Pending</span>`;
  return `<span class="badge badge-${s}">${s}</span>`;
}
function flagBadge(t, label) {
  if (!t || t === "none") return "—";
  return `<span class="badge badge-flag" title="${(label || t).replace(/"/g, "")}">${t.replaceAll("_", " ")}</span>`;
}

// ---------- tabs ----------
function animateTabSwitch(tabEl) {
  if (typeof gsap === "undefined") return;
  gsap.fromTo(tabEl,
    { opacity: 0, y: 18, filter: "blur(6px)" },
    { opacity: 1, y: 0, filter: "blur(0px)", duration: 0.45, ease: "power3.out" });
  // Stagger inner cards/rows for extra depth
  const children = tabEl.querySelectorAll(".glass, .table-wrap, .stat-card, .panels > *, .hero");
  if (children.length) {
    gsap.fromTo(children,
      { opacity: 0, y: 20 },
      { opacity: 1, y: 0, duration: 0.45, ease: "power3.out", stagger: 0.06, delay: 0.05 });
  }
}

$$(".nav-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    const tab = btn.dataset.tab;
    $$(".nav-btn").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    $$(".tab").forEach((t) => t.classList.add("hidden"));
    const target = $(`#tab-${tab}`);
    target.classList.remove("hidden");
    if (tab === "metrics") loadMetrics();
    if (tab === "queue") loadQueue();
    if (tab === "live") refreshKpis();
    animateTabSwitch(target);
  });
});

// ---------- KPI bar (with GSAP count-up) ----------
function setKpiText(el, text) { if (el) el.textContent = text; }

function countUp(el, target, formatter) {
  if (typeof gsap === "undefined" || !el) {
    setKpiText(el, formatter(target));
    return;
  }
  const start = parseFloat((el.dataset.value || "0")) || 0;
  const obj = { v: start };
  gsap.to(obj, {
    v: target,
    duration: 1.0,
    ease: "power2.out",
    onUpdate: () => { el.textContent = formatter(obj.v); },
    onComplete: () => { el.textContent = formatter(target); el.dataset.value = String(target); },
  });
}

async function refreshKpis() {
  const m = await fetch("/api/metrics").then((r) => r.json());
  countUp($("#kpiTotal"),       m.total,             (v) => Math.round(v).toLocaleString());
  countUp($("#kpiFlagged"),     m.flagged,           (v) => Math.round(v).toLocaleString());
  countUp($("#kpiSuspicious"),  m.suspicious,        (v) => Math.round(v).toLocaleString());
  countUp($("#kpiRiskExposure"),m.risk_exposure_pkr, (v) => fmtMoneyShort(v));
  countUp($("#kpiRecall"),      m.recall,            (v) => (v * 100).toFixed(1) + "%");
}

// ---------- queue (filtered) ----------
async function loadFilters() {
  const f = await fetch("/api/filters").then((r) => r.json());
  const ch = $("#fChannel");
  const ft = $("#fFlagType");
  ch.innerHTML = `<option value="">All</option>` +
    f.channels.map((c) => `<option value="${c}">${c}</option>`).join("");
  ft.innerHTML = `<option value="">All</option>` +
    f.flag_types.map((c) => `<option value="${c}">${c.replaceAll("_", " ")}</option>`).join("");
}

function buildQueueQuery() {
  const params = new URLSearchParams();
  const f = {
    classification: $("#fClassification").value,
    channel: $("#fChannel").value,
    flag_type: $("#fFlagType").value,
    date_from: $("#fDateFrom").value,
    date_to: $("#fDateTo").value,
    search: $("#fSearch").value.trim(),
  };
  Object.entries(f).forEach(([k, v]) => { if (v) params.append(k, v); });
  params.append("limit", "500");
  return params.toString();
}

async function loadQueue() {
  const url = `/api/transactions?${buildQueueQuery()}`;
  const rows = await fetch(url).then((r) => r.json());
  renderQueue(rows);
}

function renderQueue(rows) {
  const tbody = $("#queueBody");
  if (!rows.length) {
    tbody.innerHTML = `<tr><td colspan="11" class="text-center py-6 muted">No transactions match the current filters.</td></tr>`;
    $("#queueSummary").textContent = "";
    return;
  }
  $("#queueSummary").textContent = `${rows.length} transactions`;
  tbody.innerHTML = rows.map(rowHtml).join("");
  bindRowClicks($("#queueBody"));
}

function rowHtml(r, opts = {}) {
  const score = r.risk_score || 0;
  const rs = riskStyle(score);
  const intl = r.is_international ? `<span class="badge badge-intl">INTL</span>` : "";
  const flashCls = opts.flash ? "row-flash" : "";
  const compact = opts.compact;

  if (compact) {
    return `
      <tr class="row-clickable ${flashCls}" data-id="${r.transaction_id}">
        <td>
          <div class="risk">
            <span class="risk-bar" style="--w:${Math.min(100, score)}%;--c:${rs.bar};--glow:${rs.glow}"></span>
            <span class="risk-num" style="color:${rs.text}">${score.toFixed(0)}</span>
          </div>
        </td>
        <td>${classBadge(r.classification)}</td>
        <td><span class="mono">${fmtTime(r.timestamp)}</span></td>
        <td><span class="mono">${r.account_id}</span></td>
        <td class="right" style="font-weight:600;">${fmtMoney(r.amount)}</td>
        <td><span class="channel-cell"><span class="badge badge-channel">${r.channel}</span><span class="chan-id">${r.channel_id || ""}</span></span></td>
        <td>${r.city || "—"} ${intl}</td>
        <td>${flagBadge(r.flag_type, r.flag_label)}</td>
        <td class="muted">›</td>
      </tr>`;
  }

  return `
    <tr class="row-clickable ${flashCls}" data-id="${r.transaction_id}">
      <td>
        <div class="risk">
          <span class="risk-bar" style="--w:${Math.min(100, score)}%;--c:${rs.bar};--glow:${rs.glow}"></span>
          <span class="risk-num" style="color:${rs.text}">${score.toFixed(0)}</span>
        </div>
      </td>
      <td>${classBadge(r.classification)}</td>
      <td><span class="mono">${r.transaction_id}</span></td>
      <td><span class="mono">${fmtTime(r.timestamp)}</span></td>
      <td><span class="mono">${r.account_id}</span></td>
      <td class="right" style="font-weight:600;">${fmtMoney(r.amount)}</td>
      <td><span class="badge badge-channel">${r.channel}</span></td>
      <td>${r.city || "—"} ${intl}</td>
      <td>${flagBadge(r.flag_type, r.flag_label)}</td>
      <td>${statusBadge(r.status)}</td>
      <td class="muted">›</td>
    </tr>`;
}

function bindRowClicks(scope) {
  scope.querySelectorAll("tr.row-clickable").forEach((tr) =>
    tr.addEventListener("click", () => openDetail(tr.dataset.id))
  );
}

// ---------- CSV export ----------
async function downloadCsv() {
  const btn = $("#btnExportCsv");
  const originalText = btn.querySelector("span").textContent;
  btn.classList.add("busy");
  btn.querySelector("span").textContent = "Exporting…";

  try {
    const params = buildQueueQuery().replace(/limit=\d+/, "limit=10000");
    const res = await fetch(`/api/transactions/export?${params}`);
    if (!res.ok) {
      btn.querySelector("span").textContent = "Export failed";
      setTimeout(() => { btn.querySelector("span").textContent = originalText; btn.classList.remove("busy"); }, 1800);
      return;
    }
    const rowCount = res.headers.get("X-Row-Count") || "?";
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `transactions_${new Date().toISOString().slice(0, 19).replace(/[-:T]/g, "")}.csv`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
    btn.querySelector("span").textContent = `✓ ${rowCount} rows`;
    setTimeout(() => { btn.querySelector("span").textContent = originalText; btn.classList.remove("busy"); }, 1800);
  } catch (e) {
    btn.querySelector("span").textContent = "Network error";
    setTimeout(() => { btn.querySelector("span").textContent = originalText; btn.classList.remove("busy"); }, 1800);
  }
}
$("#btnExportCsv").addEventListener("click", downloadCsv);

// Filter buttons
$("#btnApplyFilters").addEventListener("click", loadQueue);
$("#btnClearFilters").addEventListener("click", () => {
  ["fClassification", "fChannel", "fFlagType", "fDateFrom", "fDateTo", "fSearch"].forEach(
    (id) => { const el = $("#" + id); el.value = ""; }
  );
  loadQueue();
});
$("#fSearch").addEventListener("keydown", (e) => { if (e.key === "Enter") loadQueue(); });

// ---------- detail modal ----------
async function openDetail(id) {
  const txn = await fetch(`/api/transactions/${id}`).then((r) => r.json());
  const e = txn.explanation || {};
  const rs = riskStyle(txn.risk_score || 0);

  const reasons = (e.reasons || []).map((r) => `<li>${r}</li>`).join("");
  const maxW = Math.max(0.01, ...(e.top_features || []).map((f) => f.weight));
  const features = (e.top_features || [])
    .map(
      (f) => `
      <div class="feature-row">
        <div class="lbl"><span>${f.feature}</span><span>${f.weight.toFixed(3)}</span></div>
        <div class="feature-bar"><div style="width:${(f.weight / maxW) * 100}%"></div></div>
      </div>`
    )
    .join("");

  const intl = txn.is_international ? `<span class="badge badge-intl">INTL</span>` : "";

  $("#modalBody").innerHTML = `
    <div class="flex-between mb-4">
      <div>
        <div class="muted" style="font-size:0.7rem; text-transform:uppercase; letter-spacing:0.08em;">Transaction</div>
        <div class="mono" style="font-size:0.95rem; color:var(--text); margin-top:0.2rem;">${txn.transaction_id}</div>
      </div>
      <div style="text-align:right;">
        <div class="muted" style="font-size:0.7rem; text-transform:uppercase; letter-spacing:0.08em;">Risk Score</div>
        <div class="score-big" style="color:${rs.text}">${(txn.risk_score || 0).toFixed(0)}</div>
        <div style="margin-top:0.3rem;">${classBadge(txn.classification)}</div>
      </div>
    </div>

    <div class="reason-box">
      <div class="summary">${e.summary || "No explanation available."}</div>
      ${reasons ? `<ul>${reasons}</ul>` : ""}
    </div>

    <div class="kv-grid mb-4">
      <div><span class="k">Amount:</span> <span class="v">${fmtMoney(txn.amount)}</span></div>
      <div><span class="k">Channel:</span> <span class="v">${txn.channel} <span class="chan-id">${txn.channel_id || ""}</span></span></div>
      <div><span class="k">Account:</span> <span class="v mono">${txn.account_id}</span></div>
      <div><span class="k">Card:</span> <span class="v">•••• ${txn.card_last4}</span></div>
      <div><span class="k">Device:</span> <span class="v mono">${txn.device_id}</span></div>
      <div><span class="k">City:</span> <span class="v">${txn.city || "—"} ${intl}</span></div>
      <div><span class="k">Time:</span> <span class="v">${fmtTime(txn.timestamp)}</span></div>
      <div><span class="k">Hour:</span> <span class="v">${String(txn.hour).padStart(2, "0")}:00</span></div>
      <div><span class="k">vs 30d avg:</span> <span class="v">${(txn.amount_vs_avg_ratio || 0).toFixed(2)}x</span></div>
      <div><span class="k">Δ last txn:</span> <span class="v">${formatSeconds(txn.seconds_since_last_account_txn)}</span></div>
      <div><span class="k">Flag:</span> <span class="v">${(txn.flag_type || "none").replaceAll("_", " ")}</span></div>
      <div><span class="k">ML score:</span> <span class="v">${(txn.ml_score || 0).toFixed(0)}</span></div>
    </div>

    <h4 class="panel-title" style="font-size:0.85rem;">Top contributing features</h4>
    ${features || '<p class="muted">No feature contributions.</p>'}

    <div class="actions-row">
      <button data-action="approve"  class="action-btn btn btn-success">Approve</button>
      <button data-action="reject"   class="action-btn btn btn-danger">Reject (Fraud)</button>
      <button data-action="escalate" class="action-btn btn btn-info">Escalate</button>
    </div>
  `;

  $$(".action-btn").forEach((b) =>
    b.addEventListener("click", async () => {
      await fetch(`/api/transactions/${id}/action`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action: b.dataset.action }),
      });
      closeModal();
      loadQueue();
      refreshKpis();
    })
  );

  $("#modal").classList.remove("hidden");
}

function formatSeconds(s) {
  s = Number(s) || 0;
  if (s >= 99000) return "no prior";
  if (s < 60) return `${Math.round(s)}s`;
  if (s < 3600) return `${Math.round(s / 60)}m`;
  return `${Math.round(s / 3600)}h`;
}

function closeModal() { $("#modal").classList.add("hidden"); }
$("#modalClose").addEventListener("click", closeModal);
$("#modal").addEventListener("click", (e) => { if (e.target.id === "modal") closeModal(); });

// ---------- metrics ----------
async function loadMetrics() {
  const m = await fetch("/api/metrics").then((r) => r.json());

  $("#mTotal").textContent = m.total.toLocaleString();
  $("#mFlaggedTotal").textContent = (m.flagged + m.suspicious).toLocaleString();
  $("#mRecall").textContent = fmtPct(m.recall);
  $("#mExposure").textContent = fmtMoneyShort(m.risk_exposure_pkr);

  $("#confusion").innerHTML = `
    <div class="conf-cell good"><div class="l">True Positives</div><div class="v">${m.true_positive}</div></div>
    <div class="conf-cell warn"><div class="l">False Positives</div><div class="v">${m.false_positive}</div></div>
    <div class="conf-cell bad"><div class="l">False Negatives</div><div class="v">${m.false_negative}</div></div>
    <div class="conf-cell neut"><div class="l">Total Fraud</div><div class="v">${m.total_fraud}</div></div>
  `;

  // Classification doughnut
  const ctxC = $("#classChart").getContext("2d");
  if (state.charts.cls) state.charts.cls.destroy();
  state.charts.cls = new Chart(ctxC, {
    type: "doughnut",
    data: {
      labels: ["Normal", "Suspicious", "Flagged"],
      datasets: [{
        data: [m.normal, m.suspicious, m.flagged],
        backgroundColor: ["#10b981", "#f59e0b", "#ef4444"],
        borderColor: "rgba(255,255,255,0.05)", borderWidth: 2, hoverOffset: 8,
      }],
    },
    options: chartCommon({ doughnut: true }),
  });

  // Channel bar chart
  const ctxCh = $("#channelChart").getContext("2d");
  if (state.charts.channel) state.charts.channel.destroy();
  state.charts.channel = new Chart(ctxCh, {
    type: "bar",
    data: {
      labels: m.channels.map((c) => c.channel),
      datasets: [
        { label: "Total", data: m.channels.map((c) => c.count), backgroundColor: "rgba(139,92,246,0.65)" },
        { label: "Suspicious + Flagged", data: m.channels.map((c) => c.flagged), backgroundColor: "rgba(239,68,68,0.85)" },
      ],
    },
    options: chartCommon({ bar: true }),
  });

  // Flag types breakdown
  const totalFlagCount = m.flag_types.reduce((a, b) => a + (b.flag_type !== "none" ? b.count : 0), 0);
  const flagsHtml = m.flag_types
    .filter((f) => f.flag_type && f.flag_type !== "none")
    .map((f) => {
      const pct = totalFlagCount ? (f.count / totalFlagCount) * 100 : 0;
      return `
        <div class="flag-bar">
          <div class="name">${f.flag_type.replaceAll("_", " ")}</div>
          <div class="meta">${f.count} txns · ${fmtMoneyShort(f.amount)}</div>
          <div class="progress"><div style="width:${pct}%"></div></div>
        </div>`;
    })
    .join("");
  $("#flagTypes").innerHTML = flagsHtml || '<p class="muted">No flagged transactions yet.</p>';
}

function chartCommon({ doughnut = false, bar = false } = {}) {
  return {
    responsive: true,
    maintainAspectRatio: false,
    cutout: doughnut ? "66%" : undefined,
    plugins: {
      legend: {
        position: "bottom",
        labels: { color: "#9096c4", font: { family: "Poppins", size: 12 }, padding: 16, boxWidth: 12, usePointStyle: true },
      },
      tooltip: {
        backgroundColor: "#151736",
        borderColor: "rgba(139,92,246,0.4)",
        borderWidth: 1,
        titleColor: "#e7e9ff",
        bodyColor: "#cbd5e1",
      },
    },
    scales: bar ? {
      x: { ticks: { color: "#9096c4" }, grid: { color: "rgba(255,255,255,0.04)" } },
      y: { ticks: { color: "#9096c4" }, grid: { color: "rgba(255,255,255,0.04)" } },
    } : undefined,
  };
}

// ---------- LIVE STREAM ----------
function setLiveStatus(on) {
  state.liveOn = on;
  $("#liveDot").classList.toggle("on", on);
  $("#liveDot").classList.toggle("off", !on);
  $("#liveStatus").textContent = on ? `Live · ${state.liveCount} streamed` : "Stopped";
  $("#btnLiveToggle").textContent = on ? "Stop Stream" : "Start Stream";
  $("#btnLiveToggle").classList.toggle("btn-danger", on);
  $("#btnLiveToggle").classList.toggle("btn-primary", !on);
}

function startStream() {
  if (state.sse) state.sse.close();
  state.sse = new EventSource("/api/stream?interval=1.5");
  state.sse.onmessage = (e) => {
    try {
      const txn = JSON.parse(e.data);
      state.liveCount++;
      prependLive(txn);
      refreshKpis();
      maybePushForTxn(txn);
      $("#liveStatus").textContent = `Live · ${state.liveCount} streamed`;
    } catch (err) { /* ignore parse errors */ }
  };
  state.sse.onerror = () => { /* keep retrying — EventSource auto-reconnects */ };
  setLiveStatus(true);
}
function stopStream() {
  if (state.sse) state.sse.close();
  state.sse = null;
  setLiveStatus(false);
}

function prependLive(txn) {
  const tbody = $("#liveBody");
  tbody.insertAdjacentHTML("afterbegin", rowHtml(txn, { compact: true, flash: true }));
  const newRow = tbody.firstElementChild;
  if (newRow && typeof gsap !== "undefined") {
    gsap.fromTo(newRow,
      { opacity: 0, y: -14, scale: 0.98 },
      { opacity: 1, y: 0, scale: 1, duration: 0.45, ease: "power3.out" });
  }
  while (tbody.children.length > 50) tbody.removeChild(tbody.lastChild);
  bindRowClicks(tbody);
}

$("#btnLiveToggle").addEventListener("click", () => {
  if (state.liveOn) stopStream(); else startStream();
});

// ---------- tools ----------
$("#btnGenerate").addEventListener("click", async () => {
  const n = parseInt($("#batchN").value || "12000", 10);
  $("#toolsStatus").textContent = "Generating and scoring…";
  const res = await fetch(`/api/generate?n=${n}`, { method: "POST" }).then((r) => r.json());
  $("#toolsStatus").textContent = `✓ Inserted ${res.inserted} transactions.`;
  loadFilters(); refreshKpis();
});

$("#btnUpload").addEventListener("click", async () => {
  const file = $("#csvFile").files[0];
  if (!file) { $("#toolsStatus").textContent = "Pick a CSV first."; return; }
  const fd = new FormData();
  fd.append("file", file);
  $("#toolsStatus").textContent = "Uploading and scoring…";
  const res = await fetch("/api/upload", { method: "POST", body: fd });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    $("#toolsStatus").textContent = `✗ Error: ${err.detail || res.statusText}`;
    return;
  }
  const data = await res.json();
  $("#toolsStatus").textContent = `✓ Inserted ${data.inserted} transactions.`;
  loadFilters(); refreshKpis();
});

// ---------- PUSH NOTIFICATIONS (Web Notifications API) ----------
const PUSH_PREF_KEY = "fraudlens_push_enabled";

function pushSupported() { return "Notification" in window; }
function pushPermission() { return pushSupported() ? Notification.permission : "unsupported"; }
function pushAutoEnabled() { return localStorage.getItem(PUSH_PREF_KEY) === "1"; }
function setPushAuto(on) { localStorage.setItem(PUSH_PREF_KEY, on ? "1" : "0"); }

function refreshPushUi() {
  const status = $("#pushStatus");
  const toggle = $("#pushAutoToggle");
  const btnEnable = $("#btnPushEnable");
  if (!pushSupported()) {
    status.className = "alerts-badge smtp-off";
    status.textContent = "Not supported in this browser";
    btnEnable.disabled = true;
    toggle.disabled = true;
    return;
  }
  const perm = pushPermission();
  if (perm === "granted") {
    status.className = "alerts-badge smtp-on";
    status.textContent = "Granted";
    btnEnable.textContent = "Re-prompt permission";
    toggle.disabled = false;
  } else if (perm === "denied") {
    status.className = "alerts-badge smtp-off";
    status.textContent = "Blocked by browser";
    btnEnable.textContent = "Permission blocked";
    toggle.disabled = true;
  } else {
    status.className = "alerts-badge smtp-off";
    status.textContent = "Not enabled";
    btnEnable.textContent = "Enable desktop alerts";
    toggle.disabled = false;
  }
  toggle.checked = pushAutoEnabled();
}

async function requestPushPermission() {
  if (!pushSupported()) return false;
  try {
    const perm = await Notification.requestPermission();
    if (perm === "granted") setPushAuto(true);
    return perm === "granted";
  } catch { return false; }
}

function pushNotify(title, body, opts = {}) {
  if (!pushSupported() || pushPermission() !== "granted") return null;
  try {
    const n = new Notification(title, {
      body,
      tag: opts.tag,
      icon: opts.icon || "/static/favicon.ico",
      requireInteraction: opts.requireInteraction || false,
      silent: false,
    });
    if (opts.onclick) n.onclick = opts.onclick;
    return n;
  } catch { return null; }
}

function maybePushForTxn(txn) {
  if (!pushAutoEnabled()) return;
  if (!txn) return;
  const cls = txn.classification;
  if (cls !== "Flagged" && cls !== "Suspicious") return;
  const amt = "PKR " + new Intl.NumberFormat("en-PK").format(Math.round(txn.amount || 0));
  const title = `${cls === "Flagged" ? "⚠" : "•"} ${cls}: ${txn.channel} ${amt}`;
  const body = (txn.summary || txn.flag_label || `Risk ${Math.round(txn.risk_score || 0)}/100`)
    + ` · ${txn.account_id || ""} · ${txn.city || ""}`;
  pushNotify(title, body, {
    tag: txn.transaction_id,
    requireInteraction: cls === "Flagged",
    onclick: () => {
      window.focus();
      openDetail(txn.transaction_id);
    },
  });
}

$("#btnPushEnable").addEventListener("click", async () => {
  const ok = await requestPushPermission();
  if (ok) pushNotify("FraudLens", "Desktop alerts are now enabled.", { tag: "fraudlens-welcome" });
  refreshPushUi();
});

$("#btnPushTest").addEventListener("click", () => {
  if (pushPermission() !== "granted") {
    requestPushPermission().then(refreshPushUi);
    return;
  }
  pushNotify("⚠ Flagged: ATM PKR 1,250,000", "Test push — off-hours high-value withdrawal · ACC01234 · Karachi",
             { tag: "test-alert", requireInteraction: true });
});

$("#pushAutoToggle").addEventListener("change", (e) => {
  setPushAuto(e.target.checked);
});


// ---------- ALERTS ----------
async function loadAlertSettings() {
  const s = await fetch("/api/alerts/settings").then((r) => r.json());
  $("#aEnabled").value = String(!!s.enabled);
  $("#aSeverity").value = s.severity || "Flagged";
  $("#aRecipient").value = s.recipient || "";
  $("#aCooldown").value = s.cooldown_seconds ?? 15;
  $("#aMinAmount").value = s.min_amount_pkr ?? 0;

  const badge = $("#alertsBadge");
  if (s.smtp_configured) {
    badge.className = "alerts-badge smtp-on";
    badge.textContent = `SMTP active · ${s.smtp_host}`;
  } else {
    badge.className = "alerts-badge smtp-off";
    badge.textContent = "SMTP not configured — alerts logged to data/email_alerts.log";
  }

  const ccBadge = $("#alertsCc");
  if (s.always_cc && s.always_cc.length) {
    ccBadge.classList.remove("hidden");
    ccBadge.textContent = "Always Cc: " + s.always_cc.join(", ");
  } else {
    ccBadge.classList.add("hidden");
  }
}

async function saveAlertSettings() {
  $("#alertsStatus").textContent = "Saving…";
  const payload = {
    enabled: $("#aEnabled").value === "true",
    severity: $("#aSeverity").value,
    recipient: $("#aRecipient").value.trim(),
    cooldown_seconds: parseInt($("#aCooldown").value || "0", 10),
    min_amount_pkr: parseFloat($("#aMinAmount").value || "0"),
  };
  const res = await fetch("/api/alerts/settings", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) { $("#alertsStatus").textContent = "✗ Save failed"; return; }
  await loadAlertSettings();
  $("#alertsStatus").textContent = "✓ Settings saved.";
}

async function sendTestAlert() {
  $("#alertsStatus").textContent = "Sending test alert…";
  const res = await fetch("/api/alerts/test", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({}),
  });
  if (!res.ok) { $("#alertsStatus").textContent = "✗ Test failed"; return; }
  const data = await res.json();
  const mode = data.smtp_configured ? "via SMTP" : "to log file";
  $("#alertsStatus").textContent = `✓ Test alert queued ${mode} → ${data.recipient}`;
}

async function showAlertLog() {
  const res = await fetch("/api/alerts/log?n=30").then((r) => r.json());
  $("#alertsLog").textContent = res.entries.length
    ? res.entries.map((e, i) => `# Alert ${i + 1}\n${e}`).join("\n" + "─".repeat(60) + "\n\n")
    : "No alerts logged yet.";
  $("#alertsLogPanel").classList.remove("hidden");
}

$("#btnAlertSave").addEventListener("click", saveAlertSettings);
$("#btnAlertTest").addEventListener("click", sendTestAlert);
$("#btnAlertLog").addEventListener("click", showAlertLog);
$("#btnAlertLogClose").addEventListener("click", () =>
  $("#alertsLogPanel").classList.add("hidden")
);

// ---------- AUTH ----------
async function ensureAuthed() {
  try {
    const r = await fetch("/api/auth/me");
    if (!r.ok) {
      window.location.replace("/login");
      return null;
    }
    return await r.json();
  } catch {
    window.location.replace("/login");
    return null;
  }
}

function renderUserChip(user) {
  if (!user) return;
  const chip = $("#userChip");
  $("#userAvatar").textContent = (user.full_name || user.username || "?").charAt(0);
  $("#userName").textContent = user.full_name || user.username;
  $("#userRole").textContent = user.role || "user";
  chip.style.display = "flex";
}

$("#btnLogout").addEventListener("click", async () => {
  try { await fetch("/api/auth/logout", { method: "POST" }); } catch {}
  if (state.sse) state.sse.close();
  window.location.replace("/login");
});

// Patch fetch so any 401 forces a redirect to login.
const _origFetch = window.fetch;
window.fetch = async (...args) => {
  const res = await _origFetch(...args);
  if (res.status === 401) {
    window.location.replace("/login");
    throw new Error("Unauthenticated");
  }
  return res;
};

// ---------- GSAP page-load orchestration ----------
const ANIMATABLE = ".app-header, .kpi-bar, main, .hero, .stat-card, .table-wrap, .glass, .kpi-cell, .nav-btn, .brand-logo, .brand-name, .brand-sub, .user-chip, #btnExportCsv";

function showAllFallback() {
  document.querySelectorAll(ANIMATABLE).forEach((el) => {
    el.style.opacity = "1";
    el.style.transform = "";
    el.style.filter = "";
  });
  document.body.classList.remove("page-loading");
}

function runPageLoadAnimation() {
  if (typeof gsap === "undefined") {
    document.documentElement.classList.add("no-gsap");
    showAllFallback();
    return;
  }

  document.body.classList.remove("page-loading");
  document.body.classList.add("page-loaded");

  // Reset any inline residue from prior runs
  gsap.set(ANIMATABLE, { clearProps: "all" });

  // Hard 3-second backstop: if anything goes wrong, ensure everything is visible
  const backstop = setTimeout(() => {
    gsap.set(ANIMATABLE, { clearProps: "all", opacity: 1 });
  }, 3500);

  const tl = gsap.timeline({
    defaults: { ease: "power3.out" },
    onComplete: () => {
      clearTimeout(backstop);
      // Wipe ALL animation residue
      gsap.set(ANIMATABLE, { clearProps: "transform,filter,opacity" });
    },
  });

  try {
    // Background icons drift in (fromTo for explicit end-state)
    tl.fromTo(".page-bg .float-ic",
      { scale: 0, opacity: 0, rotation: -25 },
      { scale: 1, opacity: 1, rotation: 0,
        duration: 0.9, stagger: { each: 0.1, from: "random" }, ease: "back.out(1.5)" },
    0);

    // Header slides down
    tl.fromTo(".app-header",
      { y: -40, opacity: 0 },
      { y: 0, opacity: 1, duration: 0.6 },
    0.15);

    // Brand
    tl.fromTo(".brand-logo",
      { scale: 0, rotate: -30, opacity: 0 },
      { scale: 1, rotate: 0, opacity: 1, duration: 0.55, ease: "back.out(2)" },
    0.3);
    tl.fromTo(".brand-name, .brand-sub",
      { x: -16, opacity: 0 },
      { x: 0, opacity: 1, duration: 0.45, stagger: 0.08 },
    0.4);

    // Nav buttons + Export button (explicit fromTo + opacity:1 endpoint)
    tl.fromTo(".nav-btn",
      { y: -10, opacity: 0 },
      { y: 0, opacity: 1, duration: 0.4, stagger: 0.06 },
    0.45);
    tl.fromTo("#btnExportCsv",
      { y: -10, opacity: 0 },
      { y: 0, opacity: 1, duration: 0.4 },
    0.65);
    tl.fromTo(".user-chip",
      { x: 20, opacity: 0 },
      { x: 0, opacity: 1, duration: 0.45 },
    0.55);

    // KPI bar
    tl.fromTo(".kpi-bar",
      { y: -16, opacity: 0 },
      { y: 0, opacity: 1, duration: 0.5 },
    0.6);
    tl.fromTo(".kpi-cell",
      { y: 14, opacity: 0, scale: 0.95 },
      { y: 0, opacity: 1, scale: 1, duration: 0.5, stagger: 0.08, ease: "back.out(1.4)" },
    0.75);

    // Main content
    tl.fromTo("main",
      { opacity: 0, y: 20, filter: "blur(8px)" },
      { opacity: 1, y: 0, filter: "blur(0px)", duration: 0.6 },
    0.9);

    // Hero
    tl.fromTo(".hero",
      { y: 30, opacity: 0, scale: 0.97 },
      { y: 0, opacity: 1, scale: 1, duration: 0.7 },
    1.05);

    // First-tab content
    tl.fromTo(".tab:not(.hidden) .table-wrap, .tab:not(.hidden) .glass, .tab:not(.hidden) .stat-card",
      { y: 26, opacity: 0 },
      { y: 0, opacity: 1, duration: 0.55, stagger: 0.08 },
    1.15);
  } catch (e) {
    console.error("[fraudlens] page-load animation error:", e);
    clearTimeout(backstop);
    showAllFallback();
    return;
  }

  // ---- Continuous floating icons in background ----
  gsap.utils.toArray(".page-bg .float-ic").forEach((el, i) => {
    gsap.to(el, {
      y:        gsap.utils.random(-50, -20),
      x:        gsap.utils.random(-20, 30),
      rotation: gsap.utils.random(-10, 10),
      duration: gsap.utils.random(8, 14),
      repeat:   -1,
      yoyo:     true,
      ease:     "sine.inOut",
      delay:    1.5 + i * 0.3,
    });
  });

  // ---- Mouse parallax on bg icons (signature effect) ----
  const bgIcons = document.querySelectorAll(".page-bg .float-ic");
  document.addEventListener("mousemove", (e) => {
    const cx = window.innerWidth / 2;
    const cy = window.innerHeight / 2;
    const dx = (e.clientX - cx) / cx;
    const dy = (e.clientY - cy) / cy;
    bgIcons.forEach((el, i) => {
      const depth = 14 + (i % 3) * 8;
      gsap.to(el, {
        x: `+=${dx * depth * 0.18}`,
        y: `+=${dy * depth * 0.18}`,
        duration: 0.7,
        ease: "power2.out",
        overwrite: "auto",
      });
    });
  });

  // ---- Logo subtle pulse on a continuous loop ----
  gsap.to(".brand-logo", {
    scale: 1.05,
    duration: 1.6,
    repeat: -1,
    yoyo: true,
    ease: "sine.inOut",
  });

  // ---- Live stream dot when live ----
  // (existing CSS handles its pulse)
}

// ---------- init ----------
(async () => {
  const user = await ensureAuthed();
  if (!user) return;
  renderUserChip(user);
  await loadFilters();
  await refreshKpis();
  await loadAlertSettings();
  refreshPushUi();
  await loadQueue();

  // GSAP loads synchronously now, so it's available
  requestAnimationFrame(runPageLoadAnimation);
})();
