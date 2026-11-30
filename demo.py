"""Live reasoning trace, one word at a time (for the demo video and the jury).

    python demo.py "hi, I want Kudova slides in black, budget eight hundred, size 8, I mean size 7"
    python demo.py --dev dev-0003            # replay a dev.jsonl request
    python demo.py --delay 0.4 "..."         # pace it like speech
"""
import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
KIT = ROOT / "ps1-anticipatory-commerce"
sys.path[:0] = [str(ROOT), str(KIT)]

from evaluate import Tools  # noqa: E402
from pulse import Config, PulseAgent  # noqa: E402

G, Y, R, B, D, X = "\033[32m", "\033[33m", "\033[31m", "\033[1m", "\033[2m", "\033[0m"


def fmt_filters(f, ex):
    parts = [f"{k}={v}" for k, v in f.items() if v is not None]
    parts += [f"{k}≠{'/'.join(sorted(v))}" for k, v in ex.items() if v]
    return ", ".join(parts) or "-"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("text", nargs="?")
    ap.add_argument("--dev")
    ap.add_argument("--delay", type=float, default=0.0)
    a = ap.parse_args()
    target = None
    if a.dev:
        req = next(json.loads(l) for l in open(KIT / "dev.jsonl", encoding="utf-8") if json.loads(l)["id"] == a.dev)
        words, target = req["words"], req["target"]
    else:
        words = a.text.split()

    tools = Tools()
    agent = PulseAgent(tools, Config())
    agent.start("demo")
    print(f"{B}{'#':>3}  {'word':<12} {'stated filters':<58} {'left':>4}  decision{X}")
    for w in words:
        out = agent.observe(w)
        t = agent.trace[-1]
        left = "-" if t["candidates"] is None else str(t["candidates"])
        dec = t["decision"]
        colour = G if dec == "commit" else (D if dec == "hold" else Y)
        msg = f"COMMIT {out['commit']}" if dec == "commit" else f"{dec}: {t['why']}"
        print(f"{t['i']:>3}  {w:<12} {fmt_filters(t['filters'], agent.ext.excluded):<58} {left:>4}  {colour}{msg}{X}")
        time.sleep(a.delay)
    final = agent.finish()
    p = next((p for ps in agent.cache.values() for p in ps if p["product_id"] == final), None)
    print(f"\n{B}final answer{X}  {final}  {p['title'] + ' size ' + (p['size'] or '-') + ' Rs ' + str(p['price']) if p else ''}")
    print(f"searches {tools.searches}   committed early: {agent.committed or 'no'}")
    if target:
        ok = final == target and agent.committed in (None, target)
        print((G + "correct" if ok else R + "WRONG") + X + f" (target {target})")


if __name__ == "__main__":
    main()
