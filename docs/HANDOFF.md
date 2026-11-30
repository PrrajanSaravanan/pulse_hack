# PULSE — Handoff notes (read this first)

This file is for a teammate, or a teammate's AI coding assistant, picking up the project.
It says what exists, why it was built that way, how to verify it, and what is left.
Written 30 Nov 2026, about 20:40 IST.

---

## 1. The task in one paragraph

Techfest IIT Bombay 2026–27, **AgentX Challenge 1: Anticipatory Commerce** (sponsor: Rezolve AI).
A shopping request arrives **one word at a time**. The agent must predict the shopper's filters
(category, colour, size, brand, max_price), search the catalogue early, and **commit** to a product
as early as possible **without ever committing to a wrong one**. The official kit is in
`ps1-anticipatory-commerce/`; read its `README.md`. **Do not modify those files.**

Scoring, per request, from `ps1-anticipatory-commerce/evaluate.py`, which is the source of truth:
```
score = (0.4 + 0.6 × earliness if final answer right, else 0) − 1.0 × wrong commits − 0.02 × extra searches (max 10)
```
Consequences that drive every design decision:
- **Accuracy is the main lever.** A correct final answer is worth 0.4.
- **One wrong commit (−1.0) costs more than any earliness can earn (≤ +0.6).** The best possible
  earliness on dev is only 16% of a request, so the guard must be cautious.
- Each search after the first costs 0.02. PULSE uses exactly 1 search per request.

Hidden test set: ~300 requests with "some wording you won't find in dev.jsonl". The submission must
not fall below the baseline's accuracy (0.527 on dev).

## 2. Deadlines and status

| Item | Date | Status |
|---|---|---|
| Round 1 submission (abstract ≤500 words, 3-min video, public repo + dev outputs) | **30 Nov 2026, 11:59 PM IST** | Code, docs and outputs done and pushed. **Remaining: make the repo public, add the team name to `docs/ABSTRACT.md`, record the video, build the Google Drive folder; the team leader submits.** |
| Round 1 results | by 5 Dec 2026 | — |
| Finals at IIT Bombay (10-min pitch + 5-min Q&A, live jury tests, code walkthrough) | 16–18 Dec 2026 | Web demo ready; see §7 |

Repo: https://github.com/PrrajanSaravanan/pulse_hack. The `main` branch is the submission;
`track-b` is currently identical.

## 3. Current results (dev.jsonl, 300 requests)

| | PULSE (default) | Baseline |
|---|---|---|
| Score | **45.5** | 20.0 |
| Accuracy | **1.000** | 0.527 |
| Wrong commits | **0** | 0 |
| Earliness | 9.1% of request (best possible 16.3%) | 0 |
| Searches / request | 1.00 | 1.53 |
| Latency | ~0.08 ms/word | — |

Generalisation (wording not from dev):

| Set | Requests | Accuracy | Wrong commits | Score |
|---|---|---|---|---|
| `training/data/synth.jsonl` (Gemini-written, LLM-verified labels) | 924 | **1.000** | **0** | 43.6 |
| `training/data/synth_tpl.jsonl` (templates) | 3,000 | **1.000** | 18 | 45.1 |
| `eval/stress.py` (hand-written hard cases) | 29 + 4 agent cases | all pass | — | — |

History: v1 (rules) scored 44.5 with 2 wrong commits on dev. `pulse-v2` (teammate, merged 30 Nov) made
the stability wait conditional (wait one word after any slot is set), added budget-opener and
size-confirmer blocks, fixed the word index of numbers, and added async LLM for the demo.
The result is 0 wrong commits on dev and on the 924 Gemini-written requests.
- The full ablation table is in `outputs/ablation.md`.

**Reproduce:** `python ps1-anticipatory-commerce/evaluate.py --agent pulse_agent.py`.
Set `PULSE_LLM=off` to skip Gemini. Results should match exactly; if they don't, something regressed.

## 4. Repository map

```
pulse_agent.py            entry point evaluate.py loads (class Agent)
pulse/
  lexicon.py              vocabularies built from catalogue.csv + synonym / Hinglish / number tables,
                          FILLERS list, is_unknown() for LLM escalation
  extractor.py            streaming per-word state machine: slots (last mention wins), number-phrase
                          buffer, open signals ("size …", "under …"), correction cues, negation exclusions
  agent.py                PulseAgent: observe() / finish(), search scheduler (one search per category
                          anchor, cached, then local narrowing), commit guard, features() for the
                          learned model, LLM escalation hooks
  config.py               every knob + PRESETS {safe (default), aggressive, off}
  llm.py                  Gemini REST client (stdlib urllib), JSON mode, disk cache in .llm_cache/,
                          fallback on 429/503
  reasoner.py             interpret_word() / extract_full(): structured, validated LLM calls
  guard_model.py          pure-Python inference for the learned commit model (pulse/models/guard.json)
demo.py                   CLI word-by-word trace:  python demo.py --dev dev-0003
app/server.py + static/   FastAPI + WebSocket web demo with Chrome speech recognition
eval/  tune.py            grid-search guard settings on dev
       ablate.py          writes outputs/ablation.md
       stress.py          unseen-wording cases (stress_cases.jsonl)
training/ synth_gen.py    LLM-written catalogue-grounded requests + LLM read-back verification
          synth_templates.py   template generator, no LLM (3,000 rows in data/synth_tpl.jsonl)
          train_guard.py  trains GBM + isotonic, exports JSON, sweeps threshold on dev
outputs/                  dev_score.txt, dev_results.jsonl (--log), ablation.md   ← submitted outputs
docs/                     ABSTRACT.md, ARCHITECTURE.md (1-page note), IMPLEMENTATION_PLAN.md, HANDOFF.md
```

## 5. How the agent works (and why)

1. **Extractor** (`extractor.py`): each word updates slots, and the last mention wins. That handles
   corrections for free ("black, no wait, white", "Horavo, matlab Tikkra", "size 8, I mean size 7").
   "not X" after a negator becomes an exclusion. Number phrases are buffered until they close
   ("two thousand…", "saadhe teen hazaar"). A value ≥100 is a budget; a smaller number in the
   catalogue's size set is a size.
2. **Search scheduler**: the first time a category is stated, it makes **one** counted
   `tools.search("", {"category": c}, k=200)`. 200 is more than the largest category (89), so the
   result is complete. Every later word filters that cached list locally. A changed category
   triggers a new search. Products are only ever obtained via counted searches; `catalogue.csv` is
   read only for vocabularies. **The kit README requires this, and the jury reads the code.**
3. **Commit guard** (`agent._guard`), safe preset. It commits only if all of these hold:
   - exactly 1 candidate;
   - no open phrase;
   - no correction cue in the last 3 words;
   - no slot was set on this very word (`fresh_wait_slots`);
   - the last word does not open a budget phrase ("up", "less") and is not a "size"/"UK" confirmer;
   - no pause (`,` `.`) right after uniqueness;
   - the last word is not a likely correction opener ("I", "make", "or", "um"…);
   - no filter came from the LLM;
   - **confidence ≥ 0.85** (`Config.confidence_threshold`). Confidence is computed every word in
     `agent.confidence()`: 0 before a search, 1/n for n candidates, and the calibrated GBM
     probability (`pulse/models/guard.json`) when one product fits. It is returned to `evaluate.py`
     as `{"confidence": ...}`, which satisfies the brief's must-have: "a confidence score that
     decides commit now or wait". On dev the gate changes nothing (the model gives ≥ 0.877 wherever
     the rules commit), but with the cue window removed it alone cuts wrong commits from 20 to 7.

   It never commits twice.
4. **finish()**: filters on the full request. If nothing fits, it asks the LLM (if available),
   then relaxes max_price → size → brand → colour, ranks by keyword overlap then price, and
   always returns an answer.

Key fact: in all 300 dev requests, the gold filters match **exactly one** product. So "one
candidate left given the stated facts" equals the target unless the shopper later changes a fact.
**All residual risk is late corrections.**

## 6. Decisions already made (don't relitigate without data)

- **Safe preset is the default.** It now gives 45.5 with 0 wrong commits on dev; the aggressive
  preset makes more wrong commits. The brief says "never commit to the wrong one", and the hidden
  wording differs. You can switch in `pulse/config.py` (`PRESETS`).
- **Rules decide, and the GBM is a confidence gate on top.** On its own (`guard_mode="replace"`)
  the GBM, trained on synthetic data only, gets 43.7 with 1 wrong on dev, below the rules. So the
  rules stay primary and the GBM supplies the reported confidence and the ≥ 0.85 gate. To make
  the GBM the main guard instead:
  `Config(guard_model=GuardModel(), guard_mode="replace"|"hybrid", guard_threshold=0.99)`.
- **The agent runtime is standard-library only.** Don't import numpy or sklearn inside `pulse/`
  at run time; the learned model is exported to JSON for this reason.
- **The LLM is optional and can only delay.** With no key or `PULSE_LLM=off`, behaviour is
  identical to rules-only. Dev makes 0 LLM calls.
- **`dev.jsonl` is never read at run time** (a kit rule). It is used only for evaluation and tuning.

## 7. What is left (prioritised)

**Tonight (Round 1), humans only:**
1. Make the GitHub repo public.
2. Replace `_<team name / Team ID>_` in `docs/ABSTRACT.md`. It is 482 words; the limit is 500.
3. Record the 3-minute video. Use `python app/server.py` → http://127.0.0.1:8000: click a correction
   example, a Hinglish example, a late-constraint example, then show `outputs/dev_score.txt`.
   Test the 🎙 button first; it has **not been tested with a real microphone**.
4. Make the Google Drive folder (abstract, `docs/ARCHITECTURE.md`, video, repo link). Only the team
   leader submits on techfest.org.

**Before the finals (16 Dec), for engineers or AI:**
1. **Retrain the learned commit model on both synthetic sources.** `training/data/synth.jsonl`
   (924 Gemini-written rows) is done; the current `pulse/models/guard.json` was trained on templates
   only. Concatenate both files, run `python training/train_guard.py <combined.jsonl>`, and adopt it
   as default only if dev improves with ≤2 wrong commits. Generating more LLM data: the Gemini key's
   quota for `gemini-3.5-flash` / `gemini-2.5-flash` is exhausted (HTTP 429); `gemini-3.5-flash-lite`
   works and is the default in `pulse/llm.py`. Run `python training/synth_gen.py --n 1000 --seed <new>
   --out training/data/synth2.jsonl`, which takes about 6 minutes.
2. **Earliness headroom.** We're at 9.1% against an oracle of 16.3%. The cost is mostly the wait
   after a freshly set slot (removing it gives 46.3 but 7 wrong commits). Ideas: learn per-slot
   correction risk, or let a very high confidence (e.g. ≥ 0.99) skip the fresh-slot wait. Note
   that removing the risky-tail rule gives 45.9 with 0 wrong on dev, but it is kept as a hedge
   for unseen wording.

   Always measure wrong commits on dev **and** the synthetic sets.
3. **LLM latency.** Done in `pulse-v2`: `Config(async_llm=True)` runs `interpret_word` in a thread,
   and the web demo uses it. Scoring keeps `async_llm=False`, so escalation stays synchronous
   (and with no key the LLM is skipped entirely).
4. **Live jury tests.** Expect adversarial inputs: double corrections, "not X", unknown slang,
   Devanagari, no matching product, a budget below every product. Add each to
   `eval/stress_cases.jsonl` and keep 100% passing.
5. **Pitch deck** (10 min). Story: wrong commit is −1.0 versus earliness ≤ +0.6, so a
   correction-aware guard plus calibrated confidence; ablation table; live demo; cost (0 LLM calls
   on dev, 1 search per request, under 0.1 ms/word).
6. Optional: deploy the web demo (it is local only now), and compare a dedicated Hinglish STT
   against Chrome speech recognition.

## 8. Working rules for whoever continues

- After **any** change, run all three and compare with §3:
  `evaluate.py` (dev), `python eval/stress.py`, `python eval/ablate.py`.
  Never merge something that lowers accuracy or raises wrong commits on dev.
- Tune on dev, but sanity-check on `training/data/synth_tpl.jsonl` too, to avoid overfitting dev's
  300 requests.
- Never commit `.env` (it holds `GEMINI_API_KEY`) or `.llm_cache/`. Both are in `.gitignore`.
- On Windows, set `PYTHONIOENCODING=utf-8` when printing Hindi or ₹ to the console.
- Commit messages so far end with a `Co-Authored-By` line; keep `main` always submission-ready
  and do experiments on a branch.
