"""Hand-written hard cases (phrasing not in dev.jsonl): checks final filters and agent behaviour.

    python eval/stress.py
"""
import json
import os
import sys
from pathlib import Path

os.environ.setdefault("PULSE_LLM", "off")
ROOT = Path(__file__).resolve().parent.parent
KIT = ROOT / "ps1-anticipatory-commerce"
sys.path[:0] = [str(ROOT), str(KIT)]
import evaluate as E  # noqa: E402
from pulse import Config, PulseAgent  # noqa: E402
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
print(f"\n{ok}/{len(cases)} filter stress cases pass")

# Adversarial end-to-end agent cases (no matching product, budget too low, double correction)
AGENT_CASES = [
    ("budget below every product", "black Urbanyx jacket size M under 100", False, None),
    ("no matching brand+category", "Audora dress in red size M", False, None),
    ("double correction size", "black running shoes size 8, no wait size 9, actually size 10 by Pacevo", True, "P0064"),
    ("double correction brand", "Pacevo hoodie, nahi Loomsy, sorry Strydo hoodie in red M", False, None),
]

agent_ok = 0
tools = E.Tools()
agent = PulseAgent(tools, Config())
for name, text, must_match_target, target in AGENT_CASES:
    tools.searches = 0
    agent.start(name)
    for w in text.split():
        agent.observe(w)
    final = agent.finish()
    no_wrong_commit = agent.committed is None or agent.committed == final
    has_answer = bool(final)
    target_ok = (not must_match_target) or (final == target)
    passed = no_wrong_commit and has_answer and target_ok
    agent_ok += passed
    status = "PASS" if passed else "FAIL"
    print(f"{status} [agent:{name}] committed={agent.committed} final={final} searches={tools.searches}")
print(f"\n{agent_ok}/{len(AGENT_CASES)} agent stress cases pass")
if ok != len(cases) or agent_ok != len(AGENT_CASES):
    sys.exit(1)
