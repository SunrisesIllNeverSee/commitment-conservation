"""
analysis_p1.py - why P1 breaks at the default drift (see ANALYSIS_P1_DEFAULT_DRIFT.md).

Controlled experiments on the SIMULATED channel. Nothing here changes a default, the P1
definition or its threshold; every experiment states what it varies.

    python3 -m falsifier.analysis_p1 trace  [--signal 1] [--seed 1] [--depth 10] [--drift 0.4]
    python3 -m falsifier.analysis_p1 ablate [--seeds 1,2,3] [--drift 0.4] [--depth 10]
    python3 -m falsifier.analysis_p1 order  [--seeds 1,2,3] [--drift 0.4] [--depth 10]
    python3 -m falsifier.analysis_p1 metric [--seed 1] [--drift 0.4] [--depth 10]
    python3 -m falsifier.analysis_p1 capacity
    python3 -m falsifier.analysis_p1 all

Run from the repository root.
"""

import argparse
import re
from typing import Callable, Dict, List, Optional, Set, Tuple

from . import core
from .src.compression import CompressionBackend
from .src.controls import OracleGate, _result
from .src.enforcement import CommitmentGate, format_commitments
from .src.extraction import classify_clause, extract_commitment_texts, segment_sentences
from .src.fidelity import fidelity_breakdown
from .src.lossy import LossyBackend
from .src.runner import DEFAULT_MAX_RETRIES, DEFAULT_THRESHOLD, load_corpus, run_recursion

ALL_PARTS = ("modal", "quantity", "drop", "filler")


# --------------------------------------------------------------------------- gate variants
# Only for the ordering experiment. None of these is a control and none is the default gate.

class PostChannelReinjectGate:
    """Gate AFTER the channel: compress once, then append the missing original commitments
    verbatim (no second pass through the channel). Reads exactly what CommitmentGate reads
    (the original commitment set), but its re-injected text is not re-damaged."""

    def __init__(self, backend, threshold=DEFAULT_THRESHOLD, max_retries=DEFAULT_MAX_RETRIES):
        self.backend, self.threshold = backend, threshold

    def compress(self, text, original, target_ratio=0.5):
        out = self.backend.compress(text, target_ratio)
        missing = original - extract_commitment_texts(out)
        if missing:
            out = (out + ' ' + format_commitments(missing)).strip()
        return _result(out, original, self.threshold)


class PreChannelProjectionGate:
    """Gate BEFORE the channel, as in T(T_c(S)): project the current text onto its own
    commitment-bearing sentences, then pass that through the channel. Never reads the
    original commitment set (no C(S) access)."""

    def __init__(self, backend, threshold=DEFAULT_THRESHOLD, max_retries=DEFAULT_MAX_RETRIES):
        self.backend, self.threshold = backend, threshold

    def compress(self, text, original, target_ratio=0.5):
        kept = [s for s in segment_sentences(text) if classify_clause(s) is not None]
        projected = ' '.join(kept) if kept else text
        return _result(self.backend.compress(projected, target_ratio), original, self.threshold)


GATES: Dict[str, Callable] = {
    "real gate (re-inject then recompress)": CommitmentGate,
    "post-channel append of missing C(S)": PostChannelReinjectGate,
    "pre-channel projection, no C(S)": PreChannelProjectionGate,
    "oracle (post-channel restore, control)": OracleGate,
}


# --------------------------------------------------------------------------- helpers

def _signals() -> List[str]:
    return [e["signal"] for e in load_corpus() if extract_commitment_texts(e["signal"])]


def _backend(drift, seed, disable=()):
    return LossyBackend(drift_rate=drift, seed=seed, disable=tuple(disable))


def p1(gate_cls, drift: float, seed: int, depth: int = 10, disable=(), ratio: float = 0.5,
       signals: Optional[List[str]] = None) -> Tuple[float, float, float]:
    """(baseline mean final fidelity, enforced mean, gap). Same channel on both arms."""
    sigs = signals or _signals()
    b_f, e_f = [], []
    for s in sigs:
        bb, eb = _backend(drift, seed, disable), _backend(drift, seed, disable)
        b_f.append(run_recursion(s, bb, depth, enforce=False, target_ratio=ratio).final_fidelity)
        gate = gate_cls(eb, DEFAULT_THRESHOLD, DEFAULT_MAX_RETRIES)
        e_f.append(run_recursion(s, eb, depth, enforce=True, target_ratio=ratio, gate=gate).final_fidelity)
    b, e = sum(b_f) / len(b_f), sum(e_f) / len(e_f)
    return b, e, e - b


def _verdict(gap):
    return "holds" if gap >= core.GAP_THRESHOLD else "breaks"


def _row(label, vals):
    cells = "  ".join(f"{b:.3f}/{e:.3f}/{g:+.3f} {_verdict(g)}" for b, e, g in vals)
    print(f"  {label:48s} {cells}")


class _Tracing(CompressionBackend):
    def __init__(self, inner):
        self.inner, self.log = inner, []

    name = "tracing"

    def begin_step(self):
        self.inner.begin_step()
        self.log = []

    def reset(self):
        self.inner.reset()

    def compress(self, text, target_ratio=0.5):
        out = self.inner.compress(text, target_ratio)
        self.log.append((text, out))
        return out


def _terms(detail):
    m = detail["min_aggregated"]
    return "min=%.2f via %s" % (m, "+".join(k for k in ("jaccard", "cosine", "nli_proxy") if detail[k] == m))


def _fmt(detail):
    return "J=%.2f C=%.2f N=%.2f (%s)" % (detail["jaccard"], detail["cosine"], detail["nli_proxy"], _terms(detail))


# --------------------------------------------------------------------------- experiments

def cmd_trace(a):
    corpus = load_corpus()
    sig = corpus[a.signal]["signal"]
    orig = extract_commitment_texts(sig)
    print(f"signal #{a.signal} ({corpus[a.signal]['category']}), seed {a.seed}, drift {a.drift}, depth {a.depth}")
    print("text:", sig)
    print("original commitments:", sorted(orig), "\n")
    print("== BASELINE (same channel, no gate)")
    b = _backend(a.drift, a.seed)
    text = sig
    b.reset()
    for i in range(1, a.depth + 1):
        b.begin_step()
        out = b.compress(text, 0.5)
        d = fidelity_breakdown(orig, extract_commitment_texts(out))
        print(f"step {i}: {out!r}\n        {_fmt(d)}")
        text = out
    print("\n== REAL GATE (CommitmentGate, same channel)")
    tb = _Tracing(_backend(a.drift, a.seed))
    gate = CommitmentGate(tb, DEFAULT_THRESHOLD, DEFAULT_MAX_RETRIES)
    text = sig
    tb.reset()
    for i in range(1, a.depth + 1):
        tb.begin_step()
        res = gate.compress(text, orig, 0.5)
        print(f"step {i}: gate attempts={res.attempts} passed={res.passed}")
        for k, (inp, out) in enumerate(tb.log, 1):
            d = fidelity_breakdown(orig, extract_commitment_texts(out))
            print(f"   attempt {k} channel input : {inp!r}\n             channel output: {out!r}\n             {_fmt(d)}")
        print(f"   gate returns: {res.output!r}  {_fmt(res.fidelity_detail)}")
        text = res.output


def cmd_ablate(a):
    seeds = [int(x) for x in a.seeds.split(",")]
    print(f"P1 ablation: baseline/enforced/gap per seed {seeds} (corpus, depth {a.depth}, drift {a.drift}; "
          f"gap needed {core.GAP_THRESHOLD})")
    print("cells are baseline/enforced/gap; each row disables channel components for BOTH arms\n")
    for label, disable, ratio in [
        ("canonical channel (all components)", (), 0.5),
        ("no filler", ("filler",), 0.5),
        ("no quantity erosion", ("quantity",), 0.5),
        ("no modal softening", ("modal",), 0.5),
        ("no sentence dropping", ("drop",), 0.5),
        ("no modal softening + no quantity erosion", ("modal", "quantity"), 0.5),
        ("only sentence dropping", ("modal", "quantity", "filler"), 0.5),
        ("only modal softening", ("quantity", "drop", "filler"), 0.5),
        ("only quantity erosion", ("modal", "drop", "filler"), 0.5),
        ("no drift at all (all four off)", ALL_PARTS, 0.5),
    ]:
        _row(label, [p1(CommitmentGate, a.drift, s, a.depth, disable, ratio) for s in seeds])
    print("\nnon-default target_ratio (sentences kept per step), canonical drift:")
    for ratio in (0.5, 0.75, 1.0):
        _row(f"target_ratio={ratio}", [p1(CommitmentGate, a.drift, s, a.depth, (), ratio) for s in seeds])


def cmd_order(a):
    seeds = [int(x) for x in a.seeds.split(",")]
    print(f"Where the gate sits (depth {a.depth}, drift {a.drift}); cells baseline/enforced/gap per seed {seeds}\n")
    for label, cls in GATES.items():
        _row(label, [p1(cls, a.drift, s, a.depth) for s in seeds])
    print("\nthe same four gates with modal softening and quantity erosion disabled (dropping + filler only):")
    for label, cls in GATES.items():
        _row(label, [p1(cls, a.drift, s, a.depth, ("modal", "quantity")) for s in seeds])


def _best_sentence(c: str, sents: List[str]) -> Tuple[Optional[str], float]:
    ct = set(re.findall(r"[a-z0-9]+", c.lower()))
    best, score = None, 0.0
    for s in sents:
        st = set(re.findall(r"[a-z0-9]+", s.lower()))
        j = len(ct & st) / len(ct | st) if ct | st else 0.0
        if j > score:
            best, score = s, j
    return best, score


def classify_loss(c: str, out: str) -> str:
    """How original commitment `c` is present in channel/gate output `out`."""
    if c in extract_commitment_texts(out):
        return "intact"
    sents = segment_sentences(out)
    best, score = _best_sentence(c, sents)
    if best is None or score < 0.5:
        return "dropped (no matching sentence)"
    ours = extract_commitment_texts(best)
    if classify_clause(best) is None:
        return "modal softened or deleted (matching sentence is no longer a commitment)"
    if ours:
        return "altered but still a commitment (quantity/wording changed)"
    return "extractor miss"


def cmd_metric(a):
    from collections import Counter
    sigs = _signals()
    fate, floor_hits, intact_low, nli_neutral, argmin = Counter(), 0, 0, 0, Counter()
    steps = 0
    for s in sigs:
        orig = extract_commitment_texts(s)
        eb = _backend(a.drift, a.seed)
        chain = run_recursion(s, eb, a.depth, enforce=True, gate=CommitmentGate(eb))
        # re-run to keep output text (lineage stores only a preview): mirror run_recursion
        eb2 = _backend(a.drift, a.seed)
        eb2.reset()
        gate, text = CommitmentGate(eb2), s
        for _ in range(a.depth):
            eb2.begin_step()
            r = gate.compress(text, orig, 0.5)
            text = r.output
            steps += 1
            d = r.fidelity_detail
            all_present = all(c in extract_commitment_texts(text) for c in orig)
            if all_present and d["min_aggregated"] < 1.0:
                intact_low += 1
            if d["nli_proxy"] == 0.5 and d["min_aggregated"] == 0.5:
                nli_neutral += 1
            m = d["min_aggregated"]
            if m < 1.0:
                argmin["+".join(k for k in ("jaccard", "cosine", "nli_proxy") if d[k] == m)] += 1
            for c in orig:
                fate[classify_loss(c, text)] += 1
    n_c = sum(fate.values())
    print(f"gate arm, corpus, seed {a.seed}, drift {a.drift}: {steps} chain steps, {n_c} (step, commitment) pairs\n")
    print("(c) metric artifact checks")
    print(f"  steps where every original commitment is present verbatim but min fidelity < 1.0: {intact_low}")
    print(f"  steps whose min is the NLI proxy's neutral 0.5 (no listed key term): {nli_neutral}")
    print(f"  which term is the min on steps with fidelity < 1: {dict(argmin)}")
    print("\n(d) fate of each original commitment in the gate's returned text")
    for k, v in fate.most_common():
        print(f"  {v:5d}  {100*v/n_c:5.1f}%  {k}")
    print("\n  'extractor miss' = a hard-modal sentence the sieve does not recognise as a commitment")

    # gate pass rate by step (fraction of chains whose gate output met the 0.6 threshold)
    passed = [0] * a.depth
    for sg in sigs:
        orig = extract_commitment_texts(sg)
        b = _backend(a.drift, a.seed)
        b.reset()
        gate, text = CommitmentGate(b), sg
        for i in range(a.depth):
            b.begin_step()
            r = gate.compress(text, orig, 0.5)
            passed[i] += r.passed
            text = r.output
    print("\ngate pass rate by step (output met the 0.6 gate threshold), per cent of %d signals:" % len(sigs))
    print("  " + " ".join(f"s{i+1}:{100*c/len(sigs):.0f}" for i, c in enumerate(passed)))

    # metric ablation: P1 with the NLI proxy removed / with Jaccard only
    from .src import fidelity as fid
    saved = fid.fidelity_nli_proxy
    print("\nP1 under metric variants (real gate, same channel, seeds 1,2,3; baseline/enforced/gap):")
    try:
        for label, patch in (("canonical min(J, C, N)", None), ("min(J, C), NLI proxy neutralised to 1.0", "n"),
                             ("Jaccard only (cosine and NLI neutralised)", "jn")):
            fid.fidelity_nli_proxy = (lambda o, t: 1.0) if patch else saved
            sc = fid.fidelity_cosine
            if patch == "jn":
                fid.fidelity_cosine = lambda o, t: 1.0
            try:
                _row(label, [p1(CommitmentGate, a.drift, sd, a.depth) for sd in (1, 2, 3)])
            finally:
                fid.fidelity_cosine = sc
    finally:
        fid.fidelity_nli_proxy = saved


def cmd_capacity(a):
    from collections import Counter
    rate = lambda step, d: min(1.0, d * (1.0 + 0.2 * step))
    print(f"channel's effective drift rate per step at --drift {a.drift}: "
          + " ".join(f"s{i}:{rate(i, a.drift):.2f}" for i in range(1, a.depth + 1)))
    print("empirical survival of the hard modal 'must' through ONE channel pass "
          "(single sentence, so the drop stage does not act; 2000 seeds):")
    surv = []
    for step in range(1, a.depth + 1):
        keep = 0
        for sd in range(2000):
            b = _backend(a.drift, sd, ("quantity", "filler"))
            for _ in range(step):
                b.begin_step()
            keep += bool(re.search(r"\bmust\b", b.compress("You must pay.", 0.5), re.I))
        surv.append(keep / 2000)
    print("  " + " ".join(f"s{i+1}:{v:.2f}" for i, v in enumerate(surv)) + "\n")
    ks, bound = Counter(), Counter()
    for s in _signals():
        k = len(extract_commitment_texts(s))
        ks[k] += 1
    print("commitments per signal in the canonical corpus:", dict(sorted(ks.items())))
    print("\nsentences kept by the channel's drop stage, int(n * 0.5), for n input sentences (n>=2; n=1 is untouched):")
    print("  n=2->1  n=3->1  n=4->2  n=5->2  n=6->3")
    print("\nre-injection input = (k_missing re-injected sentences) + (compressed output sentences, >=1):")
    for k in (1, 2, 3, 4):
        n = k + 1
        print(f"  k={k} commitments to keep, input >= {n} sentences, channel keeps {max(1, int(n*0.5))}"
              f" -> at most {max(1, int(n*0.5))}/{k} commitments survive a pass")


def cmd_all(a):
    for name, fn in (("trace", cmd_trace), ("ablate", cmd_ablate), ("order", cmd_order),
                     ("metric", cmd_metric), ("capacity", cmd_capacity)):
        print(f"\n{'=' * 78}\n# {name}\n{'=' * 78}")
        fn(a)


def main(argv=None):
    p = argparse.ArgumentParser(prog="python -m falsifier.analysis_p1")
    p.add_argument("cmd", choices=["trace", "ablate", "order", "metric", "capacity", "all"])
    p.add_argument("--signal", type=int, default=1, help="corpus index for trace (default 1)")
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--seeds", default="1,2,3")
    p.add_argument("--drift", type=float, default=0.4)
    p.add_argument("--depth", type=int, default=10)
    a = p.parse_args(argv)
    {"trace": cmd_trace, "ablate": cmd_ablate, "order": cmd_order, "metric": cmd_metric,
     "capacity": cmd_capacity, "all": cmd_all}[a.cmd](a)


if __name__ == "__main__":
    main()
