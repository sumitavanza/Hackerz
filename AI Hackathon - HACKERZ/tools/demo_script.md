# STAD — Demo Script  ·  ~3 min 10 sec

> Read this top-to-bottom while screen-recording. Each scene has:
> - **Cue** (what to click)
> - **Narration** (verbatim, fed into `narrate.py`)
> - **Run time** (approx seconds at Edge TTS default speed)

---

## Scene 1 · Intro (≈ 22s)

**Cue:** Black screen or product logo (Smart Transaction Anomaly Detector title).
Cut to the dashboard URL bar `localhost:8000`.

**Narration:**
> Smart Transaction Anomaly Detector — STAD — is a real-time A-I engine for banking fraud
> detection, built by team HACKERZ for the C-zero-one challenge. Banks process millions of
> transactions a day, but less than two percent are actually fraudulent. STAD triages every
> transaction in real time and surfaces only the ones that need human attention. Let's take
> a look.

---

## Scene 2 · Login (≈ 18s)

**Cue:**
1. Open `http://localhost:8000` in a fresh browser window — the login page loads with the
   animated background and welcome scramble effect.
2. Hover the card briefly (3-D tilt).
3. Type `analyst` → tab → `analyst123` → click **Sign in**.

**Narration:**
> This is the login page. Notice the animated background — warning triangles, dollar signs,
> and the welcome title scrambling into place using G-S-A-P. We sign in as the analyst.
> Sessions are P-B-K-D-F-2 hashed and stored in signed cookies.

---

## Scene 3 · Dashboard load + Live Feed (≈ 28s)

**Cue:**
1. After sign-in, the dashboard cascades in (header → KPI bar → cards). Don't click anything
   for 2 seconds, let the entry animation play.
2. Pause briefly on the KPI bar.
3. Click **Start Stream** on the Live Feed tab.
4. Wait 5–8 seconds — let several rows flash in.

**Narration:**
> After login, the dashboard cascades in: the header, the K-P-I bar with violet glows,
> then each card. The K-P-I bar shows live state — twelve thousand transactions processed,
> over nine hundred flagged, three hundred and twenty million Pakistani rupees of risk
> exposure surfaced. Now I'll start the live stream. Every one and a half seconds a new
> transaction flows in, gets scored by the M-L model and the rule engine, and appears in
> the queue with a violet flash.

---

## Scene 4 · Detail modal (≈ 22s)

**Cue:**
1. Click any **Flagged** row in the live feed.
2. The detail modal slides in.
3. Slowly highlight: risk score, plain-English reason, top contributing features.
4. Hover (don't click) the **Approve / Reject / Escalate** buttons.
5. Close the modal.

**Narration:**
> Click any flagged row to see the explainable alert. This was caught by one of our five
> rules — duplicate transaction, amount five times average, off-hours high-value, rapid
> A-T-M geography, or first international. The card shows the plain-English reason, the
> top contributing features, and three action buttons. The analyst decides in under three
> clicks.

---

## Scene 5 · Queue with filters + CSV export (≈ 26s)

**Cue:**
1. Click the **Queue** tab.
2. Set filter — Class: `Flagged`, Channel: `ATM`. Click **Apply**.
3. Wait a moment; show the filtered list (mostly `rapid_atm_geo`).
4. Click the green **Export CSV** button in the header.
5. Show the downloaded file in the browser bar / file explorer.

**Narration:**
> The Queue tab is where analysts work. I can filter by class, channel, flag type, date
> range, or free-text search. Let me filter to only Flagged A-T-M transactions — instantly
> we see the cases where the same card was used in different cities within thirty minutes.
> The Export C-S-V button in the header downloads the current filtered view, ready for
> case management.

---

## Scene 6 · Metrics (≈ 20s)

**Cue:**
1. Click the **Metrics** tab.
2. Pause on the four big stat cards (Total / Flagged+Suspicious / Recall / Risk exposure).
3. Show the classification doughnut and the per-channel bar chart.
4. Scroll if needed to show the flag-type distribution panel.

**Narration:**
> The Metrics tab proves the value. Ninety-seven point nine-eight percent workload
> reduction. Ninety-nine point four percent recall — almost no missed fraud. The
> classification doughnut shows the split, the per-channel chart shows where the volume is,
> and the flag-type distribution confirms all five required scenarios are firing.

---

## Scene 7 · Alerts + Push (≈ 24s)

**Cue:**
1. Click the **Tools** tab.
2. Show the **Runtime Email Alerts** card (green or amber SMTP badge, the always-Cc pill).
3. Click **Send test alert** — show the toast/confirmation.
4. Show the **Desktop push notifications** section. Click **Send test push** — the OS
   notification pops up.

**Narration:**
> Alerts are wired up in the Tools tab. Every flagged transaction triggers an email via
> S-M-T-P, with our team lead always copied on every alert. We also have desktop push
> notifications via the browser Notification A-P-I. When a Flagged event arrives, the
> operating system pops a notification — even when the tab is in the background.

---

## Scene 8 · DB inspect CLI (≈ 16s)

**Cue:**
1. Switch to a terminal window inside the project folder.
2. Run `python tools\db_inspect.py recent 5`.
3. Show the table of recent transactions.
4. Optionally `python tools\db_inspect.py count`.

**Narration:**
> For administrators and auditors, an included C-L-I helper queries the S-Q-Lite database
> directly. python-tools-d-b-inspect-dot-py recent shows the most recently ingested
> transactions. Count gives the totals — flagged, suspicious, and risk exposure.

---

## Scene 9 · Wrap-up (≈ 16s)

**Cue:**
1. Cut to a slide of the architecture diagram (`Presentation/STAD_Architecture.png`).
2. Or back to the dashboard with the live stream still ticking.

**Narration:**
> That's STAD. Hybrid A-I plus rules, explainable alerts, real-time streaming, email and
> push notifications, full filter and export, all running locally at zero infrastructure
> cost. Source code, B-R-D, architecture diagram, and the ten-slide pitch deck are in the
> submission package. Thanks for watching.

---

## Tips for natural-sounding TTS

- **Spell out abbreviations** when they need to be heard letter-by-letter:
  `A-I` not `AI`, `M-L` not `ML`, `K-P-I` not `KPI`, `C-S-V` not `CSV`, `S-Q-Lite` not `SQLite`.
- **Numbers**: spell tricky decimals (`ninety-seven point nine-eight`) — TTS otherwise reads
  `97.98` as "ninety seven dot ninety eight".
- **Short sentences** read better than long ones — Edge TTS pauses naturally at periods.
- **Em dashes** (`—`) give a small pause; use them for emphasis breaks.
