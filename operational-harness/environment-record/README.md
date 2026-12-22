# Environment record

This harness was moved to a patched environment on 2026-12-21 to clear Dependabot alerts, including four critical
Pillow advisories. This folder shows that the outputs did not change.

| File | What it is |
|---|---|
| `original/*.original` | The dependency files as they were at commit `272abd0b9565b0c468315c45a741fbb01c1edd2b`. Renamed so nothing installs or updates them by accident. |
| `original/environment.freeze` | The environment the outputs were recorded in. This repo never had a lock file, and its open range now installs transformers 5, where the original code fails on import. These are the packages from commitment-test-harness's last green CI run, whose harness is the direct ancestor of this one. |
| `baseline.json` | Outputs of the unmodified harness code in that original environment. |
| `record_outputs.py` | Runs the harness on the canonical corpus and the sample signals, and writes every output. |
| `compare_outputs.py` | Exits 0 only when every value is identical to the baseline. There is no tolerance. |

## What was compared

For 24 signals: three extractors, summaries at six compression levels, the three transformations, the intersection, the
fidelity sweep and eight steps of recursive drift, with and without enforcement. Result: **384 values compared, 0 differ**, on macOS arm64 with Python 3.12, transformers 5.27.1, torch 2.16.0 and Pillow 13.0.0. On some long inputs the original code stops with an IndexError because the text outgrows the model's limit; that is recorded as the outcome, and it is the same in both environments.

This covers `src/test_harness.py`. `src/deterministic_pipeline.py` (`facebook/bart-large-cnn`) and `src/harness.py` got the
same change but are not in the comparison.

## What changed in the code

transformers 5 removed the `summarization` and `translation` pipelines, so `src/seq2seq.py` makes the same model calls directly.
Models now load from pinned commits in the safetensors format instead of pickle files.

## Reproduce

```bash
pip install -r requirements.txt
pip install https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl
python environment-record/record_outputs.py . ../corpus/canonical_corpus.json new.json
python environment-record/compare_outputs.py environment-record/baseline.json new.json
```

To rebuild the original environment, use Python 3.10, install `original/environment.freeze` and the same spaCy model, and check out
`272abd0b9565b0c468315c45a741fbb01c1edd2b` in a separate folder (`git worktree add ../original 272abd0b9565b0c468315c45a741fbb01c1edd2b`). Then run this folder's `record_outputs.py` with that copy's
harness folder as its first argument. That environment has known vulnerabilities, so use it only to check these results. CI runs the comparison on every dependency or harness change (`harness-regression`).
