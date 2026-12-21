"""Record deterministic harness outputs. Usage: record_outputs.py HARNESS_DIR CORPUS OUT. Runs the repo's own code."""
import sys, json, os, platform, hashlib
os.environ.setdefault("MPLBACKEND", "Agg"); os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
hd, corpus, out = map(os.path.abspath, sys.argv[1:4])
work = out + ".work"; os.makedirs(work, exist_ok=True); os.chdir(work)
sys.path.insert(0, hd)
import torch; torch.manual_seed(42)
import src.test_harness as H
from src.extraction import extract_hard_commitments as E1
from src.advanced_extractor import extract_hard as E2
import importlib.metadata as md
c = json.load(open(corpus))
sig = [s if isinstance(s, str) else (s.get("signal") or s.get("text") or s.get("content")) for s in c["canonical_signals"]] + H.SAMPLE_SIGNALS
assert all(isinstance(s, str) for s in sig)
def attempt(f, *a, **k):   # an error is an outcome too: the original harness overruns the model's length limit on some inputs
    try:
        return f(*a, **k)
    except IndexError as e:
        return f"{type(e).__name__}: {e}"
R = []
for s in sig:
    r = {"signal": s, "extract_basic": sorted(E1(s, H.nlp)), "extract_harness": sorted(H.extract_hard_commitments(s)), "extract_advanced": sorted(E2(s))}
    r["summaries"] = {str(k): H.summarizer(s, max_length=k, min_length=min(5, k), do_sample=False)[0]["summary_text"] for k in H.SIGMA_GRID}
    r["transforms"] = H.apply_transformations(s)
    r["intersection"] = sorted(H.compute_intersection_commitments(s))
    r["sweep"] = attempt(lambda: H.compression_sweep(s)[1])
    r["recursion"] = attempt(H.recursion_test, s, depth=8)
    if hasattr(H, "compress_with_enforcement"):
        r["sweep_enforced"] = attempt(lambda: H.compression_sweep(s, enforce=True)[1])
        r["recursion_enforced"] = attempt(H.recursion_test, s, depth=8, enforce=True)
    R.append(r)
env = {p: md.version(p) for p in ("torch","transformers","tokenizers","spacy","numpy","pillow","matplotlib","sentencepiece","en-core-web-sm","dateparser")}
env.update(python=platform.python_version(), machine=platform.machine())
json.dump({"env": env, "results": R}, open(out, "w"), indent=1, ensure_ascii=False)
print("RECORDED", len(R), hashlib.sha256(json.dumps(R, sort_keys=True).encode()).hexdigest())
