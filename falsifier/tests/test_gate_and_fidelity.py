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


def test_identical_commitments_without_listed_terms_hit_neutral_cap():
    """Documents current behavior: the NLI proxy returns 0.5 when no modal/number/time term is listed,
    so identical text is capped at 0.5 (known open issue b in PARTICIPATE.md)."""
    s = {"you have to log in"}
    assert fidelity_breakdown(s, s)["min_aggregated"] == 0.5


@pytest.mark.xfail(reason="Known open issue b: identical text should score 1.0 but the NLI proxy caps at 0.5",
                   strict=False)
def test_identical_commitments_without_listed_terms_should_score_one():
    s = {"you have to log in"}
    assert fidelity_breakdown(s, s)["min_aggregated"] == 1.0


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
