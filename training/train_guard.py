"""Train the learned commit model on synthetic requests, calibrate it, export to JSON,
then tune the commit threshold on dev.jsonl (real requests, never trained on).

    python training/train_guard.py
"""
import json
import os
import random
import sys
from dataclasses import replace
from pathlib import Path

os.environ.setdefault("PULSE_LLM", "off")         # training replays the rules only
ROOT = Path(__file__).resolve().parent.parent
KIT = ROOT / "ps1-anticipatory-commerce"
sys.path[:0] = [str(ROOT), str(KIT)]

import numpy as np  # noqa: E402
from sklearn.ensemble import GradientBoostingClassifier  # noqa: E402
from sklearn.isotonic import IsotonicRegression  # noqa: E402

import evaluate as E  # noqa: E402
from pulse import Config, PulseAgent  # noqa: E402
from pulse.guard_model import DEFAULT, GuardModel  # noqa: E402


def load(path):
    return [json.loads(l) for l in open(path, encoding="utf-8") if l.strip()]


def prefix_rows(requests):
    """One row per (request, word) where exactly one product fits and no phrase is open."""
    rows = []
    cfg = replace(Config(), commit_enabled=False)
    tools = E.Tools()
    agent = PulseAgent(tools, cfg)
    for r in requests:
        agent.start(r["id"])
        for w in r["words"]:
            agent.observe(w)
            t = agent.trace[-1]
            if t["features"] is not None and not t["open"]:
                rows.append((r["id"], t["features"], int(t["uid"] == r["target"])))
        agent.finish()
    return rows


def export(gbm, iso, names, path):
    trees = []
    for est in gbm.estimators_[:, 0]:
        t = est.tree_
        trees.append({"feature": t.feature.tolist(), "threshold": t.threshold.tolist(),
                      "left": t.children_left.tolist(), "right": t.children_right.tolist(),
                      "value": t.value[:, 0, 0].tolist()})
    prior = float(gbm.init_.class_prior_[1])
    m = {"features": names, "init": float(np.log(prior / (1 - prior))), "learning_rate": gbm.learning_rate,
         "trees": trees, "isotonic": {"x": iso.X_thresholds_.tolist(), "y": iso.y_thresholds_.tolist()}}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(m), encoding="utf-8")


def main():
    synth = load(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "training" / "data" / "synth.jsonl")
    ids = sorted({r["id"] for r in synth})
    random.Random(0).shuffle(ids)
    calib_ids = set(ids[: len(ids) // 5])                 # split by request, never by prefix
    rows = prefix_rows(synth)
    names = list(rows[0][1].keys())
    X = np.array([[f[k] for k in names] for _, f, _ in rows], dtype=float)
    y = np.array([lab for _, _, lab in rows])
    cal = np.array([rid in calib_ids for rid, _, _ in rows])
    print(f"prefix rows {len(rows)} from {len(synth)} requests; positive rate {y.mean():.3f}")

    gbm = GradientBoostingClassifier(n_estimators=150, max_depth=3, learning_rate=0.08, subsample=0.9,
                                     random_state=0).fit(X[~cal], y[~cal])
    raw = gbm.predict_proba(X[cal])[:, 1]
    iso = IsotonicRegression(out_of_bounds="clip", y_min=0, y_max=1).fit(raw, y[cal])
    export(gbm, iso, names, DEFAULT)

    gm = GuardModel()                                    # check the pure-Python export matches sklearn
    diff = max(abs(gm.raw(dict(zip(names, x))) - p) for x, p in zip(X[cal][:200], raw[:200]))
    print(f"export check: max |pure-python - sklearn| = {diff:.2e}")
    imp = sorted(zip(gbm.feature_importances_, names), reverse=True)[:8]
    print("top features:", ", ".join(f"{n} {v:.2f}" for v, n in imp))

    dev = load(KIT / "dev.jsonl")
    print("\nthreshold sweep on dev.jsonl (real requests, unseen in training):")
    best = None
    for th in [0.80, 0.85, 0.90, 0.93, 0.95, 0.97, 0.98, 0.99, 0.995]:
        cfg = replace(Config(), guard_model=gm, guard_threshold=th)
        cls = type("A", (PulseAgent,), {"__init__": lambda self, tools, c=cfg: PulseAgent.__init__(self, tools, c)})
        s = E.summarise(E.run(cls, dev)[0])
        print(f"  th {th:<6} score {s['score']:5.1f}  wrong {s['wrong_commits']:3}  earliness {s['early_share']:.3f}")
        if best is None or s["score"] > best[1]:
            best = (th, s["score"])
    print(f"best threshold on dev: {best[0]} (score {best[1]:.1f})")


if __name__ == "__main__":
    main()
