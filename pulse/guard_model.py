"""Learned commit model, loaded from JSON and evaluated in pure Python (no sklearn at run time).

Gradient-boosted trees (trained by training/train_guard.py) estimate P(the unique candidate
right now is the target), then isotonic calibration maps the score to a probability.
"""
import bisect
import json
import math
from pathlib import Path

DEFAULT = Path(__file__).resolve().parent / "models" / "guard.json"


class GuardModel:
    def __init__(self, path=DEFAULT):
        m = json.loads(Path(path).read_text(encoding="utf-8"))
        self.features = m["features"]
        self.init = m["init"]
        self.lr = m["learning_rate"]
        self.trees = m["trees"]
        self.iso_x, self.iso_y = m["isotonic"]["x"], m["isotonic"]["y"]

    def _tree(self, t, x):
        n = 0
        while t["left"][n] != -1:
            n = t["left"][n] if x[t["feature"][n]] <= t["threshold"][n] else t["right"][n]
        return t["value"][n]

    def raw(self, feats):
        x = [float(feats[k]) for k in self.features]
        z = self.init + self.lr * sum(self._tree(t, x) for t in self.trees)
        return 1 / (1 + math.exp(-z))

    def predict(self, feats):
        s = self.raw(feats)
        xs, ys = self.iso_x, self.iso_y
        if s <= xs[0]:
            return ys[0]
        if s >= xs[-1]:
            return ys[-1]
        j = bisect.bisect_right(xs, s)
        x0, x1, y0, y1 = xs[j - 1], xs[j], ys[j - 1], ys[j]
        return y0 + (y1 - y0) * (s - x0) / (x1 - x0 or 1)
