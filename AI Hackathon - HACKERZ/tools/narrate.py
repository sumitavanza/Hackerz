"""Generate voice-over MP3s for the STAD demo using Edge TTS (free, no API key).

Setup (one-time):
    pip install edge-tts

Usage:
    python tools\\narrate.py                 # generate all scenes
    python tools\\narrate.py --voice en-IN-NeerjaNeural   # override voice
    python tools\\narrate.py --list-voices   # show common voice options
    python tools\\narrate.py --combined      # also produce a single full MP3

Output:
    tools/narration/01_intro.mp3
    tools/narration/02_login.mp3
    ...
    tools/narration/full.mp3            (if --combined)

Drop the per-scene MP3s into OBS as media sources, or import the full.mp3 into
DaVinci / CapCut as a single audio track.
"""
from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

try:
    import edge_tts
except ImportError:
    print("[narrate] missing dependency. install with:")
    print("    pip install edge-tts")
    sys.exit(1)


# Default voice — Neerja (Indian English, female) reads "Pakistani rupees" naturally.
# Swap with --voice if you prefer a different one.
DEFAULT_VOICE = "en-IN-NeerjaNeural"

# A few good alternatives:
COMMON_VOICES = [
    ("en-IN-NeerjaNeural",   "Indian English, female"),
    ("en-IN-PrabhatNeural",  "Indian English, male"),
    ("en-US-AriaNeural",     "US English, female"),
    ("en-US-GuyNeural",      "US English, male"),
    ("en-GB-RyanNeural",     "British English, male"),
    ("en-GB-SoniaNeural",    "British English, female"),
    ("en-AU-NatashaNeural",  "Australian English, female"),
]


# ----------------------------------------------------------------------
# The narration script.  Keep edits in sync with tools/demo_script.md.
# Hyphens inside acronyms ("A-I", "M-L", "K-P-I") force letter-by-letter
# pronunciation in Edge TTS.
# ----------------------------------------------------------------------
SCENES: list[tuple[str, str]] = [
    ("01_intro", (
        "Smart Transaction Anomaly Detector — STAD — is a real-time A-I engine for "
        "banking fraud detection, built by team HACKERZ for the C-zero-one challenge. "
        "Banks process millions of transactions a day, but less than two percent are "
        "actually fraudulent. STAD triages every transaction in real time and surfaces "
        "only the ones that need human attention. Let's take a look."
    )),
    ("02_login", (
        "This is the login page. Notice the animated background — warning triangles, "
        "dollar signs, and the welcome title scrambling into place using G-S-A-P. "
        "We sign in as the analyst. Sessions are P-B-K-D-F-2 hashed and stored in "
        "signed cookies."
    )),
    ("03_live_feed", (
        "After login, the dashboard cascades in: the header, the K-P-I bar with violet "
        "glows, then each card. The K-P-I bar shows live state — twelve thousand "
        "transactions processed, over nine hundred flagged, three hundred and twenty "
        "million Pakistani rupees of risk exposure surfaced. Now I'll start the live "
        "stream. Every one and a half seconds a new transaction flows in, gets scored by "
        "the M-L model and the rule engine, and appears in the queue with a violet flash."
    )),
    ("04_detail", (
        "Click any flagged row to see the explainable alert. This was caught by one of "
        "our five rules — duplicate transaction, amount five times average, off-hours "
        "high-value, rapid A-T-M geography, or first international. The card shows the "
        "plain-English reason, the top contributing features, and three action buttons. "
        "The analyst decides in under three clicks."
    )),
    ("05_queue_export", (
        "The Queue tab is where analysts work. I can filter by class, channel, flag "
        "type, date range, or free-text search. Let me filter to only Flagged A-T-M "
        "transactions — instantly we see the cases where the same card was used in "
        "different cities within thirty minutes. The Export C-S-V button in the header "
        "downloads the current filtered view, ready for case management."
    )),
    ("06_metrics", (
        "The Metrics tab proves the value. Ninety-seven point nine-eight percent "
        "workload reduction. Ninety-nine point four percent recall — almost no missed "
        "fraud. The classification doughnut shows the split, the per-channel chart "
        "shows where the volume is, and the flag-type distribution confirms all five "
        "required scenarios are firing."
    )),
    ("07_alerts_push", (
        "Alerts are wired up in the Tools tab. Every flagged transaction triggers an "
        "email via S-M-T-P, with our team lead always copied on every alert. We also "
        "have desktop push notifications via the browser Notification A-P-I. When a "
        "Flagged event arrives, the operating system pops a notification — even when "
        "the tab is in the background."
    )),
    ("08_db_inspect", (
        "For administrators and auditors, an included C-L-I helper queries the "
        "S-Q-Lite database directly. python tools-d-b-inspect dot p-y recent shows the "
        "most recently ingested transactions. Count gives the totals — flagged, "
        "suspicious, and risk exposure."
    )),
    ("09_wrap_up", (
        "That's STAD. Hybrid A-I plus rules, explainable alerts, real-time streaming, "
        "email and push notifications, full filter and export, all running locally at "
        "zero infrastructure cost. Source code, B-R-D, architecture diagram, and the "
        "ten-slide pitch deck are in the submission package. Thanks for watching."
    )),
]


# ----------------------------------------------------------------------

OUT_DIR = Path("tools/narration")


async def synthesize(text: str, voice: str, out_path: Path,
                     rate: str = "+0%", volume: str = "+0%") -> int:
    """Generate one MP3 file. Returns size in bytes."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    communicate = edge_tts.Communicate(text=text, voice=voice,
                                       rate=rate, volume=volume)
    await communicate.save(str(out_path))
    return out_path.stat().st_size


async def run(voice: str, combined: bool, rate: str) -> None:
    print(f"voice  : {voice}")
    print(f"rate   : {rate}")
    print(f"output : {OUT_DIR.resolve()}\n")

    for slug, text in SCENES:
        out = OUT_DIR / f"{slug}.mp3"
        size = await synthesize(text, voice, out, rate=rate)
        words = len(text.split())
        print(f"  [ok]{slug:<18}  {words:>3} words  ->  {out}  ({size/1024:.1f} KB)")

    if combined:
        full_text = "\n\n".join(t for _, t in SCENES)
        out = OUT_DIR / "full.mp3"
        size = await synthesize(full_text, voice, out, rate=rate)
        words = len(full_text.split())
        print(f"\n  [ok]{'full':<18}  {words:>3} words  ->  {out}  ({size/1024:.1f} KB)")

    print("\nDone. Drop the MP3s into OBS / DaVinci / CapCut as audio sources.")


def list_voices() -> None:
    print("Common Edge TTS voices (free, no API key):\n")
    for v, desc in COMMON_VOICES:
        marker = "  (default)" if v == DEFAULT_VOICE else ""
        print(f"  {v:<28}  {desc}{marker}")
    print("\nFull list: https://github.com/rany2/edge-tts#supported-voices")
    print("Or run: edge-tts --list-voices")


def main() -> None:
    p = argparse.ArgumentParser(description="Generate STAD demo voice-over MP3s.")
    p.add_argument("--voice", default=DEFAULT_VOICE,
                   help=f"Edge TTS voice id (default: {DEFAULT_VOICE})")
    p.add_argument("--rate",  default="+0%",
                   help="Speech rate, e.g. -10%% slower, +10%% faster (default +0%%)")
    p.add_argument("--combined", action="store_true",
                   help="Also produce one combined full.mp3 file")
    p.add_argument("--list-voices", action="store_true",
                   help="Print common voice options and exit")
    args = p.parse_args()

    if args.list_voices:
        list_voices()
        return

    asyncio.run(run(voice=args.voice, combined=args.combined, rate=args.rate))


if __name__ == "__main__":
    main()
