"""Characterisation tests for fidelity scoring and the gate retry path (no changes to the science)."""

import pytest

from falsifier.src.compression import CompressionBackend
from falsifier.src.enforcement import CommitmentGate
from falsifier.src.extraction import extract_commitment_texts
from falsifier.src.fidelity import fidelity_breakdown


def test_identical_commitments_with_listed_terms_score_one():
    s = extract_commitment_texts("You must pay $100 by Friday.")
    assert s
    assert fidelity_breakdown(s, s)["min_aggregated"] == 1.0


def test_identical_commitments_without_listed_terms_score_one():
    """Regression (issue b): the NLI proxy used to cap identical text at 0.5 when no modal/number/time
    term was listed ("have to", "needs to", "at all times"). F(S, S) must be 1.0 (reflexivity)."""
    for s in ({"you have to log in"}, {"it needs to be encrypted"}, {"logs are kept at all times"}):
        assert fidelity_breakdown(s, s)["min_aggregated"] == 1.0


def test_non_identical_commitments_without_listed_terms_stay_neutral():
    """Open question b (kept): which phrases count as structural terms. Non-identical sets with no listed
    term are still neutral (0.5), not 1.0."""
    a, b = {"you have to log in"}, {"you have to log in now"}
    assert fidelity_breakdown(a, b)["nli_proxy"] == 0.5


class StubBackend(CompressionBackend):
    """Deterministic: first call drops everything, later calls return the input unchanged."""

    def __init__(self):
        self.calls = []

    @property
    def name(self):
        return "stub"

    def compress(self, text, target_ratio=0.5):
        self.calls.append(text)
        return "Just some filler words here." if len(self.calls) == 1 else text


def test_gate_retries_after_a_dropped_commitment():
    original = extract_commitment_texts("You must pay $100 by Friday.")
    backend = StubBackend()
    result = CommitmentGate(backend, threshold=0.6, max_retries=3).compress(
        "You must pay $100 by Friday.", original)
    assert len(backend.calls) >= 2  # the gate retried after the first attempt lost the commitment
    assert result.attempts >= 2


@pytest.mark.parametrize("text", [
    "You must pay $100 by Friday.",
    "The tenant shall not sublet the premises without written consent from the landlord. "
    "You must give 30 days written notice before vacating.",
])
def test_gate_reinjection_is_re_extracted_with_stub_backend(text):
    """Open issue c asks whether '. '-joined lowercase re-injection is re-extracted. With this simple stub
    it is: the dropped commitments reappear. (Whether the gate then *passes* is a separate scoring question.)"""
    original = extract_commitment_texts(text)
    result = CommitmentGate(StubBackend(), threshold=0.6, max_retries=3).compress(text, original)
    assert original <= result.output_commitments
