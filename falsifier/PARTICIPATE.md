# Run the falsifier

This folder contains a small, headless instrument that tries to break one claim: that a
commitment-aware gate keeps commitments (must / shall / must not) intact under repeated
lossy compression better than no gate.

**Read this first: every result is from a SIMULATED lossy channel.** The "compressor" is a
deterministic text-mangling simulator (it softens modals, erodes numbers, drops sentences).
It is not a language model. A result here says nothing about how real models behave. Treat
a "holds" as "the simulator did not refute this", and a "breaks" as a concrete, reproducible
counterexample to the instrument's own propositions.

The earlier headline figures (0.94 vs 0.42 stability, 92% vs 38% identity preservation) are
covered by a correction notice dated 2026-11-11: `paper/corrections/2026-11-11/README.md`.

## 1. Get the code at a fixed commit

```sh
git clone https://github.com/SunrisesIllNeverSee/commitment-conservation
cd commitment-conservation
git checkout <commit-sha>      # record this sha in your report
python3 --version              # 3.11 or 3.12
```

The core needs only the Python standard library. No install step is required.

## 2. Run it

From the repository root:

```sh
python3 -m falsifier.cli --backend lossy --depth 10 --drift 0.4 --seed 1 --out results.json
```

| Flag | Meaning |
|---|---|
| `--backend lossy` | The simulated channel (the only backend). |
| `--depth N` | Recursive compression steps (default 10). |
| `--drift R` | Simulated drift rate, 0.0 to 1.0 (default 0.4). |
| `--seed S` | Explicit seed. If omitted, the original behavior (seed derived from the input text hash) is used. |
| `--corpus PATH` | Corpus JSON. Default: `falsifier/corpus/canonical_corpus.json` (25 signals). |
| `--text-file PATH` | Treat one plain-text file as a single signal. |
| `--cases PATH` | Your counterexample cases (see section 5). |
| `--out PATH` | Write JSON here instead of stdout. |

Exit codes: `0` all propositions hold, `1` at least one breaks, `2` inconclusive (none broke
but at least one could not be decided).

Run the tests with `python3 -m pip install pytest && python3 -m pytest falsifier -q`.
An optional browser UI needs extras: `python3 -m pip install "gradio>=5,<6" "matplotlib>=3.9"`
then `python3 falsifier/app.py`.

## 3. The propositions

Defined in one place, `falsifier/core.py` (`PROPOSITIONS`):

- **P1** Enforced final fidelity exceeds baseline final fidelity by at least 0.1 under the
  simulated channel. Fidelity is `min(Jaccard, cosine, NLI-proxy)` over extracted commitments.
- **P2** No attractor collapse under enforcement: distinct signals must not converge to one
  output. This is a cross-signal check, so it needs at least 2 signals; a single text gives
  `inconclusive`.
- **P3** Extraction finds at least one commitment in every input. An input with no extracted
  commitment is `inconclusive`, never `holds`.

Verdicts: `holds`, `breaks`, `inconclusive`.

## 4. Output JSON

```json
{
  "version": "0.1.0",
  "commit": "<git sha of this repo's checkout, '-dirty' appended if it has local changes, or null>",
  "seed": 1,
  "backend": "lossy",
  "params": {"depth": 10, "drift": 0.4, "signals": 25, "corpus": "..."},
  "overall": "holds | breaks | inconclusive",
  "propositions": [
    {"id": "P1", "statement": "...", "verdict": "holds",
     "baseline": 0.0, "enforced": 0.4794, "gap": 0.4794, "collapse": null, "reason": "..."}
  ]
}
```

The file also carries `channel` and `notice` fields stating that the channel is simulated.
`baseline`, `enforced` and `gap` are filled for P1; `collapse` for P2.

## 5. Add counterexamples

Write a JSON list; each case is one piece of text and what you expect extraction to keep:

```json
[
  {
    "id": "my-case",
    "text": "The operator shall not disable logging without written approval.",
    "expected_hard_commitments": ["shall not disable logging without written approval"],
    "note": "Why you think this breaks extraction or the gate."
  }
]
```

```sh
python3 -m falsifier.cli --cases my_cases.json --seed 1 --out my_results.json
```

The output adds a `cases` array. For each case: whether extraction matched your expectation
(`extraction_matched_expectations`, plus `extracted` and `missing_expected`) and verdicts for
P1 to P3 on that text alone. An expected commitment matches if it is contained in (or contains)
an extracted commitment, compared lower-cased with whitespace normalized. An empty
`expected_hard_commitments` list means "this text has no commitment". A starter file is at
`falsifier/examples/cases.example.json`.

## 6. What to report

For each run, send:

1. The result: `holds`, `breaks` or `inconclusive` (overall and per proposition).
2. The **exact command**, including `--seed`, `--depth` and `--drift`.
3. The repository commit sha (the `commit` field in the JSON).
4. The results JSON file. For a break, also the smallest input text that triggers it.
5. Your Python version.

Please state plainly that the result is from the simulated channel. Do not describe it as a
finding about real models. A `breaks` that reproduces from a fixed commit and seed is the most
useful report; so is an `inconclusive` that shows the instrument cannot decide something it
should.

Report by opening an issue on the repository.

## Known open issues

These are open questions in the instrument itself, listed neutrally. Contributors are invited
to test each one. Each has a location and a one-line reproduction (run from the repository root).

a. **Enforced channel applies no drift.** `falsifier/src/lossy.py`, `LossyEnforcedBackend.compress`:
   no modal softening or quantity erosion is applied and `drift_rate` is unused, so P1 holds largely
   by construction. Repro: `python3 -c "from falsifier.src.compression import get_backend as g;print(g('lossy_enforced',drift_rate=0.0).compress('You must pay 100 by Friday.')==g('lossy_enforced',drift_rate=0.9).compress('You must pay 100 by Friday.'))"`
b. **NLI proxy neutral cap.** `falsifier/src/fidelity.py`, `fidelity_nli_proxy`: returns 0.5 when the
   commitments contain no listed modal, number or time terms, which caps min-aggregated fidelity at 0.5
   even for identical text ("have to", "needs to", "at all times" are not recognised). Repro:
   `python3 -c "from falsifier.src.fidelity import fidelity_nli_proxy as f;s={'you have to log in'};print(f(s,s))"`
c. **Gate re-injection format.** `falsifier/src/enforcement.py`, `CommitmentGate.compress`: missing
   commitments are joined lowercase with ". " and prepended before the retry. Open question: does the
   compressor, and then extraction, recover them? A deterministic stub backend (first call drops
   everything, later calls echo the input) did recover them in the two cases tried, but the gate still
   reported `passed=False` for a two-commitment text, so scoring after re-injection is worth testing.
   Repro: `test_gate_reinjection_is_re_extracted_with_stub_backend` in
   `falsifier/tests/test_gate_and_fidelity.py`; try other texts and backends.
d. **Per-chain collapse flag.** `falsifier/src/lineage.py`, `LineageChain.collapse_detected`: three equal
   output hashes in a row (a stable fixed point) count as collapse. P2 uses the cross-signal check
   (`check_attractor_collapse`) instead. Repro: run `falsifier/app.py` on any text where the enforced run stabilises.
e. **Gate fallback.** `falsifier/src/enforcement.py`, `CommitmentGate.compress`: if every attempt scores 0
   the fallback returns the uncompressed input; with `max_retries=0` the loop never runs and the
   fallback raises `UnboundLocalError` (a `NameError` subclass; variable `attempt`). Repro:
   `python3 -c "from falsifier.src.enforcement import CommitmentGate as G;from falsifier.src.compression import get_backend as g;G(g('lossy'),0.6,0).compress('You must pay.',{'you must pay'})"`
f. **Negation and corpus counts.** `falsifier/src/extraction.py`, `classify_clause`: patterns such as
   "does not" count descriptive negations as prohibitions. Also, `expected_commitments` counts in
   `falsifier/corpus/canonical_corpus.json` do not match extractor output and are not checked.
   Repro: `python3 -c "from falsifier.src.extraction import extract_commitment_texts as e;print(e('The sky does not fall.'))"`
