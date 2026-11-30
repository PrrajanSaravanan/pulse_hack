# PULSE — Implementation Plan (AgentX Challenge 1: Anticipatory Commerce)

Source documents: `AgentX.docx_2_compressed.pdf` (problem statement) and
`PULSE — AgentX Challenge 1 Solution Plan (1).pdf` (design).
This plan turns the design into build order, file layout, owners and checkpoints.

---

## 0. Read this first: the deadline

The problem statement says **Round 1 submission closes 30 Nov 2026, 11:59 PM IST — today.**
The solution plan asks whether an extension exists, but nothing here confirms one.

So the plan has two tracks:

| Track | When | Goal |
|---|---|---|
| **A. Submission MVP** | Tonight (≈4 h) | A working, honest submission: beats-baseline agent with zero wrong commits on dev, README, abstract, arch note, short demo video. |
| **B. Full PULSE** | 1 Dec → 15 Dec (finals 16–18 Dec) | Everything in the design doc: trained guard, future simulator, LLM escalation, Hinglish, voice, web demo, ablations. |

If an extension is confirmed, fold Track A into Phase 1–2 of Track B and keep going.
**Either way, Track A is built first** — it is also the foundation of Track B, not throwaway work.

Key design choice for Track A: everything is **deterministic and offline** (no LLM, no fine-tuned
model). The catalogue is a closed vocabulary (~1,000 products, a finite set of categories,
colours, brands, sizes), so catalogue-vocabulary matching plus hard rules gets most of the
score. The ML and LLM layers in Track B are improvements on top, each measured by ablation.

---

## 1. Repository layout

```
pulse_hack/
├── starter_kit/               # vendored, unmodified: catalogue.csv, search.py, dev.jsonl, evaluate.py
├── pulse/                     # the agent (importable package)
│   ├── config.py              # thresholds, search budget, feature flags (for ablations)
│   ├── vocab.py               # builds slot vocabularies + synonyms from catalogue.csv
│   ├── normaliser.py          # per-word cleanup: Devanagari→Latin, number words, phrases ("2k", "do hazaar")
│   ├── extractor.py           # word(s) → slot updates with probabilities (rules first, model later)
│   ├── state.py               # dual-state intent (stated vs predicted) + multi-hypothesis slots
│   ├── rewind.py              # correction detection + slot rollback
│   ├── scheduler.py           # decides whether to search; cache; budget
│   ├── ranker.py              # scores search results against current filters
│   ├── simulator.py           # counterfactual future simulator (Track B)
│   ├── guard.py               # hard rules + correctness model → commit / wait
│   ├── verifier.py            # final full-request check, replace if needed
│   ├── llm.py                 # structured-output reasoner, triggers, timeout fallback (Track B)
│   ├── trace.py               # per-word reasoning trace (powers CLI, web demo, video)
│   └── agent.py               # the loop: on_word(word) → Action; finish() → product
├── training/                  # Track B
│   ├── synth_gen.py           # catalogue-grounded synthetic request generator
│   ├── build_prefixes.py      # request → prefix-level feature rows + labels
│   ├── train_guard.py         # XGBoost + isotonic calibration
│   └── train_extractor.py     # optional token classifier
├── eval/
│   ├── run_dev.py             # one command: run agent on dev.jsonl via evaluate.py, write outputs/
│   ├── tune_threshold.py      # sweep threshold → zero-wrong-commit frontier
│   ├── ablate.py              # flags off one at a time → table
│   ├── subsets.py             # metrics on correction / late-constraint / Hinglish subsets
│   └── stress_cases.jsonl     # hand-written hard cases
├── app/                       # Track B demo
│   ├── server.py              # FastAPI + WebSocket, streams trace
│   └── web/                   # React + Vite + TS + Tailwind/shadcn
├── outputs/                   # dev-set predictions + score files (submitted)
├── docs/
│   ├── IMPLEMENTATION_PLAN.md
│   ├── ARCHITECTURE.md        # 1-page architecture note (scored: technical depth)
│   └── ABSTRACT.md            # ≤500 words
├── requirements.txt
└── README.md                  # setup + one-command eval
```

**Agent interface** (adapt to whatever `evaluate.py` expects once read in Phase 0):

```python
class PulseAgent:
    def reset(self, request_id: str) -> None: ...
    def on_word(self, word: str) -> Action:      # Action = Wait | Search(filters) | Commit(product_id)
    def finish(self) -> str:                     # always returns a verified product_id
    def stats(self) -> dict:                     # searches, llm_calls, latency, trace
```

---

## 2. Track A — Submission MVP (tonight)

Rough budget for one person; split across the team per §5 if more hands are available.

### Phase 0 — Starter kit + baseline (0:00–0:30)
- [ ] Download the starter kit into `starter_kit/`; commit it unmodified.
- [ ] Read `evaluate.py` closely and write down, in `docs/ARCHITECTURE.md` notes:
  - the agent interface it calls, and the action/commit format;
  - how **earliness**, **wrong commit**, and **wasted search** are computed
    (is a search "wasted" if it doesn't change results? is a commit final, or can it be revised?);
  - the `dev.jsonl` schema (field names for words, gold filters, target id, any correction / Hinglish tags).
- [ ] Run the provided baseline; save `outputs/baseline_dev.json`. This is the bar.
- [ ] Profile `catalogue.csv`: distinct categories, colours, brands, size formats, price range.
  Note how many products share identical (category, colour, size, brand) — this bounds how early a commit can ever be safe.

### Phase 1 — Deterministic core (0:30–2:00)
- [ ] `vocab.py`: slot vocabularies from the catalogue + small hand synonym table
  (sneakers→shoes, navy→blue, kaala/kala→black, safed→white, laal→red, nau→9, hazaar→1000).
- [ ] `normaliser.py`: lowercase, strip punctuation, number words (English + Hindi), "2k"/"1.5k",
  Devanagari→Latin via `indic-transliteration`, multi-word phrases ("under two thousand", "less than").
- [ ] `extractor.py` (rules): exact/fuzzy vocab match → slot update with confidence;
  budget parser keeps a **pending number** open until the phrase closes.
- [ ] `state.py`: `stated` dict vs `predicted` dict; each slot holds value, source word index, confidence.
- [ ] `rewind.py`: correction words (`no, not, wait, actually, instead, sorry, nahi, matlab`) mark the
  next slot value of the same type as a **replacement**; drop the old value; invalidate cache entries that used it.
  Also handles negation ("not nike") as an exclusion filter.
- [ ] `scheduler.py`: search only when the **stated** filter set changes; memoise by frozen filter key;
  skip if fewer than 2 slots are known (too broad). Budget cap from `config.py`.
- [ ] `ranker.py`: wrap `search.py`; deterministic tie-break that matches the baseline's ordering
  (important: when the full request still leaves ties, we must pick what the target would be).
- [ ] `guard.py` (rules only for tonight) — **commit only if all hold**:
  1. no open slot ("size", "under", "brand" with no value), no unfinished number phrase;
  2. last word is not a connector (`with, and, but, for, in, preferably, aur, ya`);
  3. no correction in the last N words (start N=2);
  4. exactly **one** product matches the stated filters, and it has been the unique match for ≥ K consecutive words (start K=1);
  5. no soft word governs a deciding filter.
- [ ] `verifier.py` + `agent.finish()`: re-run extraction on the full text, search, return best match;
  if an early commit disagrees, record it (it will count as wrong, so the guard must prevent it).

### Phase 2 — Measure and tune (2:00–2:45)
- [ ] `eval/run_dev.py`: one command runs the agent through `evaluate.py` and writes `outputs/pulse_dev.json`.
- [ ] Grid over K, N and the "min known slots" rule; choose the most aggressive setting with
  **zero wrong commits** on dev, then step one notch more conservative (hidden-set margin).
- [ ] Inspect every remaining wrong commit and every late commit on the correction subset; patch rules.
- [ ] Confirm final accuracy ≥ baseline. If not, the verifier/ranker tie-break is wrong — fix before anything else.

### Phase 3 — Deliverables (2:45–4:00)
- [ ] `README.md`: install, `python -m eval.run_dev`, results table (baseline vs PULSE on all four metrics).
- [ ] `docs/ARCHITECTURE.md` (1 page): diagram of the word loop, guard rules, what is built vs planned.
- [ ] `docs/ABSTRACT.md` (≤500 words): impact, cost estimate (Track A is $0 LLM cost; Track B formula from
  the design doc), innovation, build summary. **Only claim what is built**; label the rest as roadmap.
- [ ] Demo video (3 min): CLI trace (`trace.py` pretty-printer) on one plain request, one correction,
  one Hinglish request, then the scores table. Screen-record; voiceover.
- [ ] Push public repo; Drive folder with abstract, arch note, video, repo link, outputs; team leader submits.

**Cut list if time runs short (in order):** Devanagari support → negation exclusions → K/N tuning grid (use K=1,N=2) → video polish.
Never cut: zero-wrong-commit check, accuracy ≥ baseline, README one-command run.

---

## 3. Track B — Full PULSE (1 Dec → 15 Dec)

Each phase ends with an `eval/ablate.py` run so every component's contribution is measured.

### Phase 4 — Synthetic data generator (1–3 Dec)
- [ ] `synth_gen.py`: pick a real catalogue product → choose template → LLM verbalises it.
  Templates: plain (varied order), mid-request correction, late constraint, soft preference,
  Hinglish (Latin + Devanagari), STT noise. Gold filters and target id come for free.
- [ ] Generate ~5–10k requests; dedupe; validate each target is still findable from the full text with our verifier (drop the rest).
- [ ] Send the dev.jsonl question to the portal Doubt section; until answered, dev is validation-only.

### Phase 5 — Learned commit guard (3–6 Dec)
- [ ] `build_prefixes.py`: one row per (request, prefix) with features from the design doc —
  top-2 score gap, #matches, per-slot probability, #stated vs #predicted, words seen / typical length,
  top-product stability, simulator survival rate, flags (correction, dangling, open number, Hinglish).
  Label = top product at this prefix == target.
- [ ] `train_guard.py`: XGBoost, splits **by request**, isotonic calibration on a held-out synthetic split.
- [ ] Guard becomes: hard rules AND calibrated P ≥ threshold AND survival ≥ s.
- [ ] `tune_threshold.py`: sweep threshold on dev, plot earliness vs wrong commits, choose the knee + margin.

### Phase 6 — Counterfactual future simulator (5–7 Dec)
- [ ] For current matches, compute empirical distributions of size / price / colour / brand.
- [ ] Sample M futures using "which slot arrives late" frequencies from synthetic + dev data.
- [ ] Survival = share of futures where the top product stays top. Cache per filter key; keep < 5 ms.

### Phase 7 — LLM reasoner with selective escalation (6–9 Dec)
- [ ] `llm.py`: structured output (JSON schema: slot updates / hypothesis resolution / wait-vote).
- [ ] Triggers exactly as in the design: low extractor confidence, competing hypotheses,
  correction words, unknown token, borderline commit (LLM may only vote **wait**).
- [ ] Hard timeout (e.g. 800 ms) → keep tool state and wait. Response cache keyed on (prefix, state).
- [ ] Log calls/request, tokens, latency. Target < 1.5 calls/request. Compare one commercial and one open model.
- [ ] Ensure `evaluate.py` still runs with `PULSE_LLM=off` (reproducibility) — report both.

### Phase 8 — Multi-hypothesis + extractor model (8–11 Dec, optional)
- [ ] `state.py`: slots can hold ≤3 weighted readings ("ek" = quantity|size); resolve on evidence or LLM.
- [ ] `train_extractor.py`: small multilingual token classifier on synthetic data; use only if it beats
  rules on the ablation table. Rules remain the fallback.

### Phase 9 — Demo app + voice (9–13 Dec)
- [ ] `app/server.py`: FastAPI WebSocket — client sends words, server streams trace events
  (slot updates, searches, candidates left, P(commit), decision).
- [ ] `app/web`: word stream, stated vs predicted chips, candidate list shrinking, commit meter, correction highlight.
- [ ] Voice: browser mic → streaming STT (compare Whisper vs an Indian-language STT on Hinglish);
  STT word revisions are routed through `rewind.py`.
- [ ] Deploy (Vercel frontend + Render backend) **and** keep a local offline fallback for the live finals.

### Phase 10 — Robustness, evidence, finals prep (12–15 Dec)
- [ ] `stress_cases.jsonl`: double corrections, "2k"/"do hazaar", brand mentioned then rejected,
  no-matching-product, Devanagari, STT noise. Report results.
- [ ] Final ablation table + trade-off curve + subset metrics (corrections, late constraints, Hinglish).
- [ ] Latency per word (tool path vs LLM path) and cost per 1,000 requests (commercial vs self-hosted).
- [ ] 10-minute pitch, live demo script with jury-chosen inputs, Q&A prep on design decisions.

---

## 4. Testing strategy

| Layer | Test |
|---|---|
| Normaliser / extractor | Unit tests: number words, "2k", Hindi numerals, Devanagari, synonyms |
| Rewind | Unit tests: "black no wait white", "nahi nahi safed", "not nike", double correction |
| Guard | Property test: never commits while a hard rule is active |
| Agent | Golden traces for 10 hand-picked dev requests (catch regressions) |
| End-to-end | `eval/run_dev.py` in CI-like pre-push check: **fail if wrong commits > 0 or accuracy < baseline** |

---

## 5. Team split (up to 4)

| Person | Track A (tonight) | Track B |
|---|---|---|
| 1 — Agent core | Phase 0–1 core loop, guard, verifier | Guard model, simulator, threshold tuning |
| 2 — Language | Normaliser, vocab, rewind, Hinglish tables | Synthetic generator, LLM reasoner, extractor model |
| 3 — Eval | `run_dev.py`, tuning grid, results table | Ablations, stress set, latency/cost numbers |
| 4 — Story | Abstract, arch note, README, video, Drive folder | Web app, voice, pitch deck, demo script |

---

## 6. Risks and mitigations

| Risk | Mitigation |
|---|---|
| Deadline is tonight | Track A only; deterministic, no training, no LLM dependency |
| `evaluate.py` interface differs from assumption | Phase 0 reads it before any code; adapter layer in `agent.py` |
| Full request still matches several products | Ranker must reproduce baseline tie-break, else accuracy drops below baseline |
| Hidden set differs from dev (more Hinglish, new phrasing) | Conservative margin on threshold; synthetic data covers variants |
| Overfitting rules to dev | Hold out 30% of dev during rule tuning in Track B; report on the untouched split |
| LLM latency / outages | Timeout → wait; LLM can never force a commit; offline mode always works |
| Claims in abstract outrun the code | Abstract lists only built components; roadmap section for the rest |

---

## 7. Open questions to post on the Techfest portal (Doubt section)
1. Is the Round 1 deadline extended beyond 30 Nov 11:59 PM IST?
2. May `dev.jsonl` be used for training, or only for validation?
3. Exactly how is a "wasted" search counted, and is an early commit that is later revised scored as wrong?
4. Does the hidden set include Hindi–English requests?
