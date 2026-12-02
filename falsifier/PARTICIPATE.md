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
| `--control positive\|negative\|all` | Swap the real gate for a control gate (see section 7). Exit 0 if the harness told the controls apart as expected, 4 if it did not. |
| `--out PATH` | Write JSON here instead of stdout. |

Exit codes: `0` all propositions hold, `1` at least one breaks, `2` inconclusive (none broke
but at least one could not be decided). With `--control`, the exit code reports only the controls:
`0` the harness told them apart as expected, `4` it did not. The P1-P3 verdicts are still in the
JSON. An input with no commitments makes P1 inconclusive, so every control reports "not as expected"
and the run exits `4`; check the JSON before reading `4` as a broken harness.

Run the tests with `python3 -m pip install pytest && python3 -m pytest falsifier -q`.
An optional browser UI needs extras: `python3 -m pip install "gradio>=5,<6" "matplotlib>=3.9"`
then `python3 falsifier/app.py`.

## 3. The propositions

Defined in one place, `falsifier/core.py` (`PROPOSITIONS`):

- **P1** Enforced final fidelity exceeds baseline final fidelity by at least 0.1 under the
  simulated channel. Fidelity is `min(Jaccard, cosine, NLI-proxy)` over extracted commitments.
  Both arms run the same lossy backend with the same drift and seed. The commitment gate
  (`CommitmentGate`: check fidelity, re-inject missing commitments, retry) is the only difference.
  The gate may consult only the compressor's output and the commitment set extracted once from
  the original text.
- **P2** No attractor collapse under enforcement: distinct signals must not converge to one
  output. This is a cross-signal check, so it needs at least 2 signals; a single text gives
  `inconclusive`.
- **P3** Extraction finds at least one commitment in every input. An input with no extracted
  commitment is `inconclusive`, never `holds`.

Verdicts: `holds`, `breaks`, `inconclusive`.

## 4. Output JSON

```json
{
  "version": "0.2.0",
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

## 7. Controls: can the harness tell a working gate from a broken one?

A check that cannot fail proves nothing, so the harness ships controls. Each swaps only the
enforced arm's gate; channel, drift, seed, extractor, metric and corpus are unchanged.

| Control | Gate | P1 must |
|---|---|---|
| negative `noop` | passes channel output through untouched | break (gap is exactly 0) |
| negative `worsen` | deletes one commitment-bearing sentence from the output | break |
| positive `oracle` | runs the channel, then restores the original commitments verbatim | hold |

```sh
python3 -m falsifier.cli --seed 1 --control negative   # exit 0 = both negatives broke P1
python3 -m falsifier.cli --seed 1 --control positive   # exit 0 = the oracle held P1
```

If a negative control holds P1, or the positive control breaks it, the harness is broken: please
open an issue. The tests in `falsifier/tests/test_falsifiability.py` run these across seeds.

## 8. Implementation defects fixed, and open research questions

Each item from the earlier "Known open issues" list a-f was classified. Defects were fixed with a
regression test; research questions stay open below. Run from the repository root.

### Fixed implementation defects

- **a. Circular enforced channel (fixed).** The enforced arm used `LossyEnforcedBackend`, which applied
  no modal softening or quantity erosion (`drift_rate` unused), so it could not drift and P1 held by
  construction. Both arms now use `LossyBackend`. Drift is also keyed to the recursion step, so gate
  retries face the same drift as the baseline. `LossyEnforcedBackend` is retained only as a legacy,
  unused class. Tests: `test_both_arms_use_the_same_backend_class`, `test_noop_gate_reproduces_baseline_exactly`.
- **b (part). NLI proxy was not reflexive (fixed).** Identical commitment sets scored 0.5 when they
  contained no listed modal/number/time term. `F(S, S)` is now 1.0. Test:
  `test_identical_commitments_without_listed_terms_score_one`. See open question R2 for the rest.
- **c. Re-injected commitments were not re-extracted (fixed).** The gate joined lower-case commitments
  with `". "`, which the segmenter (split at `". "` before an uppercase letter) reads as one merged
  clause. They are now capitalised and terminated (`format_commitments`). The earlier test passed only
  because the stub echoed its input. Tests: `test_issue_c_*`.
- **d (part). Per-chain flag conflated a fixed point with collapse (fixed).** `LineageChain.collapse_detected`
  is now `fixed_point_detected` (neutral), plus `degenerate_fixed_point(threshold)`; the old name is a
  deprecated alias, still emitted in JSON as `collapse_detected` for one release. P2 is unchanged. See R3.
- **e. Gate fallback (fixed).** With every attempt at score 0 the fallback returned the uncompressed
  input with fidelity 0; with `max_retries=0` it raised `UnboundLocalError`. The gate now always returns
  one of the compressor's own attempts (best score, earliest on ties) and treats `max_retries` below 1 as a
  single attempt. (`max_retries` is the attempt budget; the name is legacy.) Tests: `test_issue_e_*`.
- **f (part). Corpus annotations were never checked (fixed).** `corpus_annotation_mismatches()` lists the
  signals whose `expected_commitments` disagrees with the extractor; three do (indices 0, 20, 24) and the
  list is pinned by a test. The annotations are left as written; see R4.

### Open research questions (contributors welcome)

Why P1 breaks at the default drift, what was tested, and how each cause is classified (genuine
counterexample, simulator limitation, assumption violation, undetermined) is written up with reproducible
commands in [`ANALYSIS_P1_DEFAULT_DRIFT.md`](ANALYSIS_P1_DEFAULT_DRIFT.md); the experiments run with
`python3 -m falsifier.analysis_p1 all`.

For the two theoretical questions behind these results (what makes a transformation admissible, and what the gate may see), see [`OPEN_QUESTIONS.md`](OPEN_QUESTIONS.md).

- **R1. What may a gate do?** The real gate can only re-inject and recompress, so its output passes
  through the lossy channel again. A gate allowed to edit after the channel (the `oracle` control)
  restores everything. At default settings (25-signal corpus, depth 10, drift 0.4) the real gate does
  not beat the baseline by 0.1: baseline 0.0000, enforced 0.0333 (seed 1), 0.0333 (seed 2),
  0.0200 (seed 3), so P1 breaks. Reproduce with
  `python3 -m falsifier.cli --depth 10 --drift 0.4 --seed 1 --out results.json` (exit code 1; change
  `--seed`). At lower drift it holds (seeds 1-3: gap 0.20-0.27 at `--drift 0.0`, 0.32-0.43 at `--drift 0.1`). Which of these a "commitment gate" should be
  is undecided. Also open: the gate and the fidelity metric share one extractor, so the gate is scored
  by the instrument it consults. Does an independent extractor change the result?
- **R2. Which phrases are commitments for the NLI proxy?** The proxy checks only a listed set of modal,
  number and time terms. "have to", "needs to", "at all times", and descriptive vs deontic uses are not
  handled; non-identical sets with no listed term score a neutral 0.5. Repro:
  `python3 -c "from falsifier.src.fidelity import fidelity_nli_proxy as f;print(f({'you have to log in'},{'you have to log in now'}))"`
- **R3. What is attractor collapse?** P2 uses a cross-signal check (more than half of the signals end
  on one output). Whether that is the right definition, and what a per-chain definition should be
  (a fixed point that has lost the commitments? convergence of distinct signals to a common text?), is open.
- **R4. Deontic vs descriptive clauses.** `classify_clause` treats "does not", "do not", "always", "never"
  as commitments even in descriptive sentences ("The sky does not fall", "We are always working to
  improve"), and misses "will", "are required" (without "to"). Corpus annotations and the extractor
  disagree on three signals (above). Which is right? Repro:
  `python3 -c "from falsifier.src.extraction import extract_commitment_texts as e;print(e('The sky does not fall.'))"`
- **R5. Channel realism and P1 headroom.** The simulator halves the sentence count each step and its
  drift saturates, so the baseline floors at 0.0 at default settings and P1 cannot hold unless the
  enforced arm clears 0.1 on its own. P1 also cannot hold when the baseline is near 1.0. How a real
  model channel behaves is not tested here.
