"""Smoke tests for the P1 analysis script and the ablation switch (no pinned science)."""

from falsifier import analysis_p1 as ap
from falsifier.src.lossy import LossyBackend


def test_disable_all_components_is_identity():
    b = LossyBackend(drift_rate=0.9, seed=1, disable=("modal", "quantity", "drop", "filler"))
    b.begin_step()
    t = "You must pay $100 by Friday. The sky is blue. You shall not be late."
    assert b.compress(t, 0.5) == t


def test_default_channel_unchanged_by_the_switch():
    t = "You must pay $100 by Friday. The sky is blue. You shall not be late."
    outs = []
    for kw in ({}, {"disable": ()}):
        b = LossyBackend(drift_rate=0.4, seed=1, **kw)
        b.begin_step()
        outs.append(b.compress(t, 0.5))
    assert outs[0] == outs[1]


def test_gate_variants_return_results():
    from falsifier.src.extraction import extract_commitment_texts
    t = "You must pay $100 by Friday. The tenant shall not sublet. The sky is blue."
    orig = extract_commitment_texts(t)
    for cls in ap.GATES.values():
        b = LossyBackend(drift_rate=0.4, seed=1)
        b.begin_step()
        r = cls(b).compress(t, orig)
        assert isinstance(r.output, str) and 0.0 <= r.fidelity <= 1.0


def test_analysis_commands_run(capsys):
    ap.main(["trace", "--signal", "1", "--depth", "2"])
    ap.main(["capacity", "--depth", "3"])
    out = capsys.readouterr().out
    assert "REAL GATE" in out and "commitments per signal" in out
