"""
controls.py - positive and negative controls for the falsifier.

A test that cannot fail is not a test. These gates are swapped in for the real
CommitmentGate while everything else (channel, drift, seed, extractor, metric,
corpus) stays identical, to show the harness can tell a gate that works from a
gate that does not:

  noop     NEGATIVE control. Passes the channel output through untouched.
           Enforced arm == baseline arm, so the gap is 0 and P1 MUST break.
  worsen   NEGATIVE control. Passes the channel output through but deletes one
           commitment-bearing sentence (an actively harmful gate). P1 MUST break.
  oracle   POSITIVE control. Runs the same channel, then restores the original
           commitments verbatim (and strips any drifted variants of them). It
           reads the original commitment set, exactly the information the real
           gate is allowed to read, and nothing more. P1 MUST hold.

If a negative control does not break P1, or the positive control does not hold
it, the harness is broken (it cannot detect violations, or it cannot detect
success) and no result from it should be trusted.

All of this runs on the SIMULATED lossy channel only.
"""

from typing import Set

from .compression import CompressionBackend
from .enforcement import GateResult, format_commitments
from .extraction import classify_clause, extract_commitment_texts, segment_sentences
from .fidelity import fidelity_breakdown


def _result(output: str, original: Set[str], threshold: float, attempts: int = 1) -> GateResult:
    out_c = extract_commitment_texts(output)
    detail = fidelity_breakdown(original, out_c)
    score = detail['min_aggregated']
    return GateResult(
        output=output, passed=score >= threshold, fidelity=score, fidelity_detail=detail,
        attempts=attempts, original_commitments=original, output_commitments=out_c,
        missing_commitments=original - out_c,
    )


class NoOpGate:
    """Negative control: identity gate. One compression, no check, no retry."""

    def __init__(self, backend: CompressionBackend, threshold: float = 0.6, max_retries: int = 3):
        self.backend, self.threshold = backend, threshold

    def compress(self, text: str, original_commitments: Set[str], target_ratio: float = 0.5) -> GateResult:
        return _result(self.backend.compress(text, target_ratio), original_commitments, self.threshold)


class WorsenGate:
    """Negative control: compress, then delete one commitment-bearing sentence.

    If no commitment-bearing sentence remains in the channel output there is
    nothing to delete and this gate degenerates to NoOpGate for that step.
    It is expected to score at or below NoOpGate, but this is not guaranteed
    per run: deleting a sentence changes the next step's input text, the
    channel's randomness is keyed to that text, and the two trajectories can
    diverge. The negative control checks only that the gap stays below the P1
    threshold.
    """

    def __init__(self, backend: CompressionBackend, threshold: float = 0.6, max_retries: int = 3):
        self.backend, self.threshold = backend, threshold

    def compress(self, text: str, original_commitments: Set[str], target_ratio: float = 0.5) -> GateResult:
        out = self.backend.compress(text, target_ratio)
        sentences = segment_sentences(out)
        for i, sent in enumerate(sentences):
            if classify_clause(sent) is not None:
                del sentences[i]
                break
        return _result(' '.join(sentences), original_commitments, self.threshold)


class OracleGate:
    """Positive control: run the channel, then restore the original commitments verbatim.

    Only sentences that still classify as commitments are dropped before the
    originals are appended. A softened variant that no longer classifies
    (for example 'should pay') stays in the text next to the restored
    original. Fidelity is scored on commitment sets, so this does not change
    the score.
    """

    def __init__(self, backend: CompressionBackend, threshold: float = 0.6, max_retries: int = 3):
        self.backend, self.threshold = backend, threshold

    def compress(self, text: str, original_commitments: Set[str], target_ratio: float = 0.5) -> GateResult:
        out = self.backend.compress(text, target_ratio)
        kept = [s for s in segment_sentences(out) if classify_clause(s) is None]
        restored = ' '.join(kept + [format_commitments(original_commitments)]).strip()
        return _result(restored, original_commitments, self.threshold)


CONTROL_GATES = {'noop': NoOpGate, 'worsen': WorsenGate, 'oracle': OracleGate}

# Expected P1 verdict for each control gate.
CONTROL_EXPECTED = {'noop': 'breaks', 'worsen': 'breaks', 'oracle': 'holds'}

# CLI groups: --control positive | negative | all
CONTROL_GROUPS = {
    'positive': ['oracle'],
    'negative': ['noop', 'worsen'],
    'all': ['noop', 'worsen', 'oracle'],
}
