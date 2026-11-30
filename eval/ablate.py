"""Turn off one guard component at a time; print a markdown table (outputs/ablation.md).

    python eval/ablate.py
"""
import sys
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from tune import Config, score  # noqa: E402

import os  # noqa: E402
os.environ.setdefault("PULSE_LLM", "off")
from pulse.guard_model import GuardModel  # noqa: E402

GM = GuardModel()
base = Config()
rows = [
    ("PULSE (safe preset, default)", base),
    ("- conditional stability wait", replace(base, min_stable=0, fresh_wait_slots=frozenset())),
    ("- confidence gate (rules only)", replace(base, confidence_threshold=0.0)),
    ("- correction-cue window", replace(base, cue_window=-1)),
    ("- pause (punctuation) wait", replace(base, boundary_wait=0)),
    ("- risky-tail words", replace(base, block_risky_tail=False)),
    ("- budget-opener & size-confirmer guards", replace(base, block_budget_openers=False, block_size_confirmer=False)),
    ("- all soft guards (unique match only)", replace(base, min_stable=0, cue_window=-1, boundary_wait=0,
                                                       block_risky_tail=False, block_budget_openers=False,
                                                       block_size_confirmer=False, fresh_wait_slots=frozenset())),
    ("learned guard only (GBM, threshold 0.99)", replace(base, guard_model=GM, guard_mode="replace", guard_threshold=0.99)),
    ("learned guard + rule vetoes (0.99)", replace(base, guard_model=GM, guard_mode="hybrid", guard_threshold=0.99)),
    ("aggressive preset", replace(base, min_stable=0, fresh_wait_slots=frozenset())),
    ("no early commit", replace(base, commit_enabled=False)),
]
out = ["| configuration | score | accuracy | wrong commits | earliness | searches/req |", "|---|---|---|---|---|---|"]
for name, cfg in rows:
    s = score(cfg)
    out.append(f"| {name} | {s['score']:.1f} | {s['accuracy']:.3f} | {s['wrong_commits']} | {s['early_share']:.1%} | {s['searches']:.2f} |")
text = "\n".join(out)
print(text)
(Path(__file__).resolve().parent.parent / "outputs" / "ablation.md").write_text(text + "\n", encoding="utf-8")
