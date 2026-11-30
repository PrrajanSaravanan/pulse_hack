"""Sweep commit-guard settings on dev.jsonl and print the score for each.

    python eval/tune.py
"""
import itertools
import json
import sys
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "ps1-anticipatory-commerce")]

import evaluate as E  # noqa: E402
from pulse import Config, PulseAgent  # noqa: E402

reqs = [json.loads(l) for l in open(ROOT / "ps1-anticipatory-commerce" / "dev.jsonl", encoding="utf-8")]


def score(cfg, rows=reqs):
    cls = type("A", (PulseAgent,), {"__init__": lambda self, tools: PulseAgent.__init__(self, tools, cfg)})
    res, _ = E.run(cls, rows)
    return E.summarise(res)


if __name__ == "__main__":
    grid = dict(min_stable=[0, 1], cue_window=[2, 3, 4], boundary_wait=[0, 1, 2], block_risky_tail=[True],
                fresh_wait_slots=[frozenset(), frozenset({"size"}), frozenset({"size", "colour"}),
                                  frozenset({"size", "colour", "brand", "category"})])
    out = []
    for vals in itertools.product(*grid.values()):
        cfg = replace(Config(), **dict(zip(grid, vals)))
        s = score(cfg)
        out.append((s["score"], s["wrong_commits"], s["early_share"], dict(zip(grid, vals))))
    for row in sorted(out, key=lambda r: -r[0])[:15]:
        print(f"score {row[0]:5.1f}  wrong {row[1]:3}  early {row[2]:.3f}  {row[3]}")
    print("no-commit:", score(replace(Config(), commit_enabled=False))["score"])
