#!/usr/bin/env python3
"""Gunslinger Time Projection Mod (TPM) v0.1, 2026-12-27.

Fixes one failure: quoting a sender's duration guess as my own while my own
measured history said otherwise. Rule: every time claim carries its basis.

Basis ladder (highest available wins):
  LIVE     the job is running: remaining = units_left x measured rate so far
  HISTORY  same kind finished before: P50/P90 from rate (seconds per unit) x units
  SENDER   no history: sender's guess x that sender's learned calibration factor,
           always labelled UNVERIFIED
  NONE     nothing to go on: say UNKNOWN, never invent a number

Ledger: one JSON object per line (tpm_ledger.jsonl). No secrets, no item text.
CLI:
  tpm.py forecast --kind K --units N [--sender S --sender-low-s A --sender-high-s B]
  tpm.py live --kind K --units-total N --units-done D --elapsed-s E
  tpm.py record --job ID --kind K --units N --actual-s T [--outcome ok|fail]
                [--pred-p50-s P --pred-source SRC --sender S --sender-mid-s M]
  tpm.py report
"""
import argparse, json, os, statistics, sys, time

LEDGER = os.environ.get("TPM_LEDGER", os.path.join(os.path.dirname(os.path.abspath(__file__)), "tpm_ledger.jsonl"))

def load():
    if not os.path.exists(LEDGER):
        return []
    with open(LEDGER, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]

def append(row):
    with open(LEDGER, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, sort_keys=True) + "\n")

def human(s):
    s = int(round(s))
    if s < 90: return f"{s} s"
    if s < 5400: return f"{round(s/60)} min"
    return f"{s/3600:.1f} h"

def quantile(xs, q):
    xs = sorted(xs)
    if len(xs) == 1: return xs[0]
    i = q * (len(xs) - 1); lo = int(i); hi = min(lo + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (i - lo)

def history_rates(rows, kind):
    """Seconds per unit from finished, completed jobs of this kind."""
    return [r["actual_s"] / r["units"] for r in rows
            if r.get("kind") == kind and r.get("outcome") == "ok" and r.get("units", 0) > 0]

def sender_factor(rows, sender):
    """Learned actual/guess ratio for a sender (median). None if no data."""
    ratios = [r["actual_s"] / r["sender_mid_s"] for r in rows
              if r.get("sender") == sender and r.get("sender_mid_s") and r.get("outcome") == "ok"]
    return (statistics.median(ratios), len(ratios)) if ratios else (None, 0)

def forecast(kind, units, sender=None, lo=None, hi=None, rows=None):
    rows = load() if rows is None else rows
    rates = history_rates(rows, kind)
    if rates:
        p50 = statistics.median(rates) * units
        # P90: worst seen rate plus 25 pct margin when history is thin (n < 5)
        p90 = (quantile(rates, 0.9) if len(rates) >= 5 else max(rates) * 1.25) * units
        out = {"basis": "HISTORY", "n": len(rates), "p50_s": p50, "p90_s": p90,
               "say": f"about {human(p50)}, likely under {human(p90)} (based on {len(rates)} earlier run(s) of this job)"}
        if sender and lo and hi:
            out["sender_note"] = f"{sender} guessed {human(lo)} to {human(hi)}; my history overrides it"
        return out
    if sender and lo and hi:
        mid = (lo + hi) / 2
        f, n = sender_factor(rows, sender)
        if f:
            p50 = mid * f
            return {"basis": "SENDER", "factor": f, "n": n, "p50_s": p50, "p90_s": hi * max(f, 1.0) * 1.25,
                    "say": f"UNVERIFIED: {sender} guessed {human(lo)} to {human(hi)}; their guesses have run "
                           f"{f:.2f}x actual on {n} job(s), so about {human(p50)}"}
        return {"basis": "SENDER", "factor": None, "n": 0, "p50_s": None, "p90_s": None,
                "say": f"UNVERIFIED: {sender} guessed {human(lo)} to {human(hi)}; I have no runs of my own to check it"}
    return {"basis": "NONE", "say": "UNKNOWN: no history and no estimate; I'll measure the first run"}

def live(kind, total, done, elapsed):
    if done <= 0:
        f = forecast(kind, total)
        f["say"] = "just started; " + f["say"]
        return f
    rate = elapsed / done
    rem = rate * (total - done)
    return {"basis": "LIVE", "rate_s_per_unit": rate, "remaining_s": rem,
            "say": f"about {human(rem)} left (measured: {done} of {total} done in {human(elapsed)})"}

def record(a):
    row = {"ts": int(time.time()), "job": a.job, "kind": a.kind, "units": a.units,
           "actual_s": a.actual_s, "outcome": a.outcome}
    for k in ("pred_p50_s", "pred_source", "sender", "sender_mid_s"):
        v = getattr(a, k)
        if v is not None: row[k] = v
    append(row)
    return row

def report(rows=None):
    rows = load() if rows is None else rows
    lines = ["job | kind | actual | my prediction | ratio | sender guess | ratio"]
    for r in rows:
        p = r.get("pred_p50_s"); m = r.get("sender_mid_s")
        lines.append(" | ".join([r["job"], r["kind"], human(r["actual_s"]) + ("" if r["outcome"] == "ok" else " (" + r["outcome"] + ")"),
                                 f"{human(p)} [{r.get('pred_source','?')}]" if p else "-",
                                 f"{r['actual_s']/p:.2f}" if p else "-",
                                 f"{human(m)} ({r.get('sender','?')})" if m else "-",
                                 f"{r['actual_s']/m:.2f}" if m else "-"]))
    for s in sorted({r.get("sender") for r in rows if r.get("sender")}):
        f, n = sender_factor(rows, s)
        if f: lines.append(f"calibration {s}: actual = {f:.2f} x guess (n={n})")
    return "\n".join(lines)

def main():
    ap = argparse.ArgumentParser(); sp = ap.add_subparsers(dest="cmd", required=True)
    f = sp.add_parser("forecast"); f.add_argument("--kind", required=True); f.add_argument("--units", type=float, required=True)
    f.add_argument("--sender"); f.add_argument("--sender-low-s", type=float); f.add_argument("--sender-high-s", type=float)
    l = sp.add_parser("live"); l.add_argument("--kind", required=True); l.add_argument("--units-total", type=float, required=True)
    l.add_argument("--units-done", type=float, required=True); l.add_argument("--elapsed-s", type=float, required=True)
    r = sp.add_parser("record")
    for k, t in (("--job", str), ("--kind", str), ("--units", float), ("--actual-s", float)): r.add_argument(k, type=t, required=True)
    r.add_argument("--outcome", default="ok"); r.add_argument("--pred-p50-s", type=float); r.add_argument("--pred-source")
    r.add_argument("--sender"); r.add_argument("--sender-mid-s", type=float)
    sp.add_parser("report")
    a = ap.parse_args()
    if a.cmd == "forecast": print(json.dumps(forecast(a.kind, a.units, a.sender, a.sender_low_s, a.sender_high_s), indent=1))
    elif a.cmd == "live": print(json.dumps(live(a.kind, a.units_total, a.units_done, a.elapsed_s), indent=1))
    elif a.cmd == "record": print(json.dumps(record(a)))
    else: print(report())

if __name__ == "__main__":
    main()
