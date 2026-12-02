"""
core.py - proposition definitions and evaluation for the falsifier.

Everything here is stdlib-only. The CLI (cli.py) and the optional Gradio UI
(app.py) both call evaluate_signals(), so they cannot disagree.

IMPORTANT: every result produced here comes from a SIMULATED lossy channel
(src/lossy.py). It is a deterministic text-mangling simulator, not a language
model. Results say nothing about how real models behave.
"""

import subprocess
from pathlib import Path
from typing import Dict, List, Optional

from .src.compression import get_backend
from .src.enforcement import CommitmentGate, baseline_compress
from .src.extraction import extract_commitment_texts
from .src.lineage import check_attractor_collapse
from .src.runner import DEFAULT_DEPTH, DEFAULT_TARGET_RATIO, DEFAULT_THRESHOLD, run_recursion

VERSION = "0.1.0"

SIMULATION_NOTICE = (
    "Results come from a SIMULATED lossy channel (deterministic text-mangling "
    "simulator). They are not evidence about real model behavior."
)

# The existing demo used 0.1 as the gap needed to call enforcement effective.
GAP_THRESHOLD = 0.1

HOLDS, BREAKS, INCONCLUSIVE = "holds", "breaks", "inconclusive"

# Propositions are defined here, and only here.
PROPOSITIONS: Dict[str, str] = {
    "P1": (
        "Enforced final fidelity exceeds baseline final fidelity by at least "
        f"{GAP_THRESHOLD} under the simulated channel."
    ),
    "P2": "No attractor collapse occurs under enforcement (distinct signals do not converge to one output).",
    "P3": "Extraction finds at least one commitment in every input signal.",
}


def git_commit() -> Optional[str]:
    """Commit sha of this repo's checkout, with '-dirty' if the tree has changes.

    Returns None when not run from a git checkout of this repo (e.g. a zip download,
    or a package vendored inside some other repository).
    """
    here = Path(__file__).resolve().parent
    repo_root = here.parent

    def git(*args):
        return subprocess.run(["git", *args], cwd=here, capture_output=True, text=True, timeout=5)

    try:
        top = git("rev-parse", "--show-toplevel")
        if top.returncode != 0 or Path(top.stdout.strip()).resolve() != repo_root.resolve():
            return None
        head = git("rev-parse", "HEAD")
        if head.returncode != 0 or not head.stdout.strip():
            return None
        sha = head.stdout.strip()
        status = git("status", "--porcelain")
        if status.returncode == 0 and status.stdout.strip():
            sha += "-dirty"
        return sha
    except (OSError, subprocess.SubprocessError):
        return None


def _prop(pid, verdict, reason, baseline=None, enforced=None, gap=None, collapse=None) -> dict:
    return {
        "id": pid,
        "statement": PROPOSITIONS[pid],
        "verdict": verdict,
        "baseline": baseline,
        "enforced": enforced,
        "gap": gap,
        "collapse": collapse,
        "reason": reason,
    }


def _mean(xs: List[float]) -> float:
    return sum(xs) / len(xs)


def evaluate_propositions(signals: List[str], depth: int, drift: float,
                          seed: Optional[int], threshold: float = DEFAULT_THRESHOLD,
                          target_ratio: float = DEFAULT_TARGET_RATIO) -> List[dict]:
    """Evaluate P1-P3 over a list of signals (aggregate over the list)."""
    with_c = [s for s in signals if extract_commitment_texts(s)]
    without_c = len(signals) - len(with_c)

    # P3: extraction. Empty input or any signal without commitments is not a pass.
    if not signals:
        p3 = _prop("P3", INCONCLUSIVE, "No input signals were provided.")
    elif without_c:
        p3 = _prop("P3", INCONCLUSIVE,
                   f"{without_c} of {len(signals)} signal(s) yielded no extracted commitments; "
                   "an empty extraction cannot support or refute anything.")
    else:
        p3 = _prop("P3", HOLDS, f"All {len(signals)} signal(s) yielded at least one commitment.")

    if not with_c:
        reason = "No signal with extractable commitments; the protocol cannot run."
        return [_prop("P1", INCONCLUSIVE, reason), _prop("P2", INCONCLUSIVE, reason), p3]

    base_chains, enf_chains = [], []
    for s in with_c:
        b = get_backend("lossy", drift_rate=drift, seed=seed)
        e = get_backend("lossy_enforced", drift_rate=drift, seed=seed)
        base_chains.append(run_recursion(s, b, depth, enforce=False,
                                         threshold=threshold, target_ratio=target_ratio))
        enf_chains.append(run_recursion(s, e, depth, enforce=True,
                                        threshold=threshold, target_ratio=target_ratio))

    b_avg = _mean([c.final_fidelity for c in base_chains])
    e_avg = _mean([c.final_fidelity for c in enf_chains])
    gap = e_avg - b_avg
    p1 = _prop(
        "P1", HOLDS if gap >= GAP_THRESHOLD else BREAKS,
        f"gap {gap:+.3f} vs required >= {GAP_THRESHOLD} over {len(with_c)} signal(s) at depth {depth}.",
        baseline=round(b_avg, 4), enforced=round(e_avg, 4), gap=round(gap, 4),
    )

    if len(enf_chains) < 2:
        p2 = _prop("P2", INCONCLUSIVE,
                   "Attractor collapse is a cross-signal check and needs at least 2 signals.")
    else:
        collapsed = check_attractor_collapse(enf_chains)
        p2 = _prop("P2", BREAKS if collapsed else HOLDS,
                   "Enforced chains converged to one output." if collapsed
                   else "Enforced chains remained distinct.",
                   collapse=collapsed)
    return [p1, p2, p3]


def overall_verdict(props: List[dict]) -> str:
    verdicts = {p["verdict"] for p in props}
    if BREAKS in verdicts:
        return BREAKS
    if INCONCLUSIVE in verdicts:
        return INCONCLUSIVE
    return HOLDS


def exit_code(props: List[dict]) -> int:
    return {HOLDS: 0, BREAKS: 1, INCONCLUSIVE: 2}[overall_verdict(props)]


def evaluate_case(case: dict, depth: int, drift: float, seed: Optional[int]) -> dict:
    """One counterexample case: extraction check plus per-proposition verdicts for that text alone."""
    text = case["text"]
    found = sorted(extract_commitment_texts(text))
    expected = list(case.get("expected_hard_commitments", []))
    norm = lambda x: " ".join(x.lower().split())
    found_norm = [norm(f) for f in found]
    # An expected commitment matches if its normalized text equals, or is contained in, a found one.
    missing = [e for e in expected if not any(norm(e) in f or f in norm(e) for f in found_norm)]
    if "expected_hard_commitments" not in case:
        match = None  # nothing declared to check
    elif not expected:
        match = not found  # declared "no commitments": extraction should find none
    else:
        match = not missing
    props = evaluate_propositions([text], depth, drift, seed)
    return {
        "id": case.get("id"),
        "note": case.get("note", ""),
        "extraction_matched_expectations": match,
        "expected_hard_commitments": expected,
        "extracted": found,
        "missing_expected": missing,
        "propositions": props,
    }


def load_cases(path: str) -> List[dict]:
    import json
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, list):
        raise ValueError("cases file must be a JSON list of {id, text, expected_hard_commitments, note}")
    for i, c in enumerate(data):
        if not isinstance(c, dict) or not isinstance(c.get("text"), str):
            raise ValueError(f"case #{i} must be an object with a string 'text'")
    return data


def final_output_text(signal: str, enforce: bool, depth: int, drift: float, seed: Optional[int],
                      threshold: float = DEFAULT_THRESHOLD,
                      target_ratio: float = DEFAULT_TARGET_RATIO) -> str:
    """Final text after `depth` recursive steps (mirrors run_recursion; lineage keeps only a preview)."""
    original = extract_commitment_texts(signal)
    backend = get_backend("lossy_enforced" if enforce else "lossy", drift_rate=drift, seed=seed)
    gate = CommitmentGate(backend, threshold, 3) if enforce else None
    text = signal
    for _ in range(depth):
        text = gate.compress(text, original, target_ratio).output if gate else baseline_compress(backend, text, target_ratio)
    return text
