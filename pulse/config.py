"""Tunable knobs. Defaults are the values chosen on dev.jsonl (see eval/tune.py)."""
from dataclasses import dataclass, field

from . import lexicon as L


@dataclass
class Config:
    commit_enabled: bool = True
    min_stable: int = 0           # conditional stability via fresh_wait_slots below
    cue_window: int = 3           # no commit within this many words after a correction cue
    min_filters: int = 0
    block_connectors: bool = False
    connectors: frozenset = field(default_factory=lambda: frozenset(L.CONNECTORS))
    boundary_wait: int = 1        # after a pause (, or .) wait this many more words: corrections follow pauses
    risky_tail: frozenset = field(default_factory=lambda: frozenset(
        {"i", "make", "or", "change", "no", "not", "wait", "sorry", "actually", "nahi", "matlab", "oops",
         "scratch", "hold", "hmm", "um", "uh", "oh", "er", "ah", "only", "on", "nope", "except", "but"}))
    block_risky_tail: bool = True
    block_budget_openers: bool = True  # don't commit if the last word starts a budget bigram (e.g. "up" in "up to")
    block_size_confirmer: bool = True  # don't commit on a SIZE_KEY word like "size" that follows a just-set slot
    fresh_wait_slots: frozenset = frozenset({"size", "colour", "brand", "category"})   # wait 1 word after setting these slots
    llm: bool = True              # escalate unknown words / unmatched requests (needs GEMINI_API_KEY)
    llm_max_calls: int = 2        # per request
    async_llm: bool = False       # run interpret_word in a background thread so observe() never waits
    confidence_threshold: float = 0.85   # commit needs calibrated P(leading product is the target) >= this
    guard_model: object = None    # pulse.guard_model.GuardModel; None = rule guard
    guard_threshold: float = 0.95
    guard_mode: str = "hybrid"    # "hybrid": rules veto + model replaces the fixed wait; "replace": model only
    max_searches: int = None      # tunable search budget per request (None = unlimited)


PRESETS = {
    # chosen default: near-zero wrong commits on dev, robust to unseen correction wording
    "safe": Config(),
    # best raw dev score, but more wrong commits when shoppers self-correct late
    "aggressive": Config(min_stable=0, fresh_wait_slots=frozenset()),
    # baseline-like: never commit early
    "off": Config(commit_enabled=False),
}
