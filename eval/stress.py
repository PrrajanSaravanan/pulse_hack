"""Hand-written hard cases (phrasing not in dev.jsonl): checks final filters per case.

    python eval/stress.py
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from pulse.extractor import Extractor  # noqa: E402

ok = 0
cases = [json.loads(l) for l in open(ROOT / "eval" / "stress_cases.jsonl", encoding="utf-8") if l.strip()]
for c in cases:
    e = Extractor()
    for w in c["text"].split():
        e.push(w)
    e.finish()
    got = e.filters()
    bad = {k: (got.get(k), v) for k, v in c["filters"].items() if str(got.get(k)) != str(v)}
    ok += not bad
    print(("PASS " if not bad else "FAIL ") + c["text"] + ("" if not bad else f"   got/want {bad}"))
print(f"\n{ok}/{len(cases)} stress cases pass")
