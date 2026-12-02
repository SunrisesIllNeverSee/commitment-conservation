"""Falsifiability tests for P1 (Claim 1) and regression tests for the implementation defects.

The point of this file: the harness must be able to return BOTH answers. A negative control (a
gate that does nothing, or one that hurts) must make P1 break; a positive control (an oracle that
restores the original commitments) must make P1 hold; and the baseline and enforced arms must differ
only by the gate. None of these tests tune a parameter to make the real gate pass or fail.
"""

import pytest

from falsifier import core
from falsifier.cli import main
from falsifier.src import controls
from falsifier.src.compression import CompressionBackend, get_backend
from falsifier.src.enforcement import CommitmentGate, format_commitments
from falsifier.src.extraction import extract_commitment_texts
from falsifier.src.lineage import LineageChain, LineageRecord, _hash_commitment_set, _hash_text
from falsifier.src.lossy import LossyBackend
from falsifier.src.runner import corpus_annotation_mismatches, load_corpus, run_recursion

SEEDS = (1, 2, 3, 4, 5)
SIGNALS = [e["signal"] for e in load_corpus()]


# ---------------------------------------------------------------- same channel on both arms

def test_both_arms_use_the_same_backend_class(monkeypatch):
    seen = []
    real = core.get_backend

    def spy(name, **kw):
        seen.append((name, kw.get("drift_rate"), kw.get("seed")))
        return real(name, **kw)

    monkeypatch.setattr(core, "get_backend", spy)
    core.evaluate_propositions(SIGNALS[:2], 3, 0.4, 1)
    assert seen and {n for n, _, _ in seen} == {"lossy"}  # never 'lossy_enforced'
    assert len({(d, s) for _, d, s in seen}) == 1  # same drift and seed everywhere


def test_enforced_arm_drifts_when_drift_is_high():
    """Regression (issue a): the enforced channel used to ignore drift_rate. The channel under the
    gate must change its output when drift changes."""
    text = "You must pay $100 by Friday. You shall not be late."
    outs = set()
    for drift in (0.0, 0.9):
        b = LossyBackend(drift_rate=drift, seed=1)
        b.begin_step()
        outs.add(b.compress(text, 1.0))
    assert len(outs) == 2


def test_noop_gate_reproduces_baseline_exactly():
    """With a do-nothing gate, the enforced arm is the baseline arm, step for step."""
    for text in SIGNALS[:6]:
        b = get_backend("lossy", drift_rate=0.4, seed=3)
        e = get_backend("lossy", drift_rate=0.4, seed=3)
        cb = run_recursion(text, b, 10, enforce=False)
        ce = run_recursion(text, e, 10, enforce=True, gate=controls.NoOpGate(e))
        assert [r.output_hash for r in cb.records] == [r.output_hash for r in ce.records]


def test_gate_retries_do_not_escalate_drift():
    """Drift is a function of the recursion step, not of how many times compress() was called."""
    text = "You must pay $100 by Friday. You shall not be late. The sky is blue today."
    a = LossyBackend(drift_rate=0.4, seed=1)
    a.begin_step(); a.compress(text); a.compress(text); a.compress(text)  # three attempts in step 1
    a.begin_step()
    second_step_after_retries = a.compress(text)
    b = LossyBackend(drift_rate=0.4, seed=1)
    b.begin_step(); b.begin_step()
    assert second_step_after_retries == b.compress(text)  # same as a fresh channel at step 2, attempt 0


# ---------------------------------------------------------------- controls (P1 can go both ways)

@pytest.mark.parametrize("seed", SEEDS)
def test_negative_controls_break_p1(seed):
    for name in ("noop", "worsen"):
        p1 = core.evaluate_propositions(SIGNALS, 10, 0.4, seed, control=name)[0]
        assert p1["verdict"] == "breaks", (name, seed, p1)
    assert core.evaluate_propositions(SIGNALS, 10, 0.4, seed, control="noop")[0]["gap"] == 0.0


@pytest.mark.parametrize("seed", SEEDS)
def test_positive_control_holds_p1(seed):
    p1 = core.evaluate_propositions(SIGNALS, 10, 0.4, seed, control="oracle")[0]
    assert p1["verdict"] == "holds", (seed, p1)
    assert p1["gap"] >= core.GAP_THRESHOLD


@pytest.mark.parametrize("seed", SEEDS)
def test_harness_tells_controls_apart(seed):
    res = core.evaluate_controls(SIGNALS, 10, 0.4, seed, "all")
    assert res["ok"]
    verdicts = {r["control"]: r["p1"] for r in res["rows"]}
    assert verdicts == {"noop": "breaks", "worsen": "breaks", "oracle": "holds"}
    assert all(r["as_expected"] for r in res["rows"])


@pytest.mark.parametrize("control,rc", [("positive", 0), ("negative", 0), ("all", 0)])
def test_cli_control_flag(tmp_path, control, rc):
    out = tmp_path / "c.json"
    assert main(["--seed", "2", "--control", control, "--out", str(out)]) == rc
    import json
    data = json.loads(out.read_text())
    assert data["controls"]["ok"] is True


def test_control_failure_is_reported_as_exit_4(monkeypatch, tmp_path):
    """If a negative control did NOT break P1 the harness is broken and the CLI must say so."""
    monkeypatch.setitem(core.CONTROL_EXPECTED, "noop", "holds")
    assert main(["--seed", "1", "--control", "negative", "--out", str(tmp_path / "c.json")]) == 4


# ---------------------------------------------------------------- real gate: the verdict is not fixed

def test_p2_is_computed_on_the_control_arm(monkeypatch):
    """Under a noop control the enforced chains handed to the P2 check are the control arm (same final
    outputs as baseline), not a separate real-gate run."""
    from falsifier.src import lineage
    captured = []
    real = core.check_attractor_collapse
    monkeypatch.setattr(core, "check_attractor_collapse", lambda chains: captured.append(chains) or real(chains))
    core.evaluate_propositions(SIGNALS[:4], 5, 0.4, 1, control="noop")
    core.evaluate_propositions(SIGNALS[:4], 5, 0.4, 1)
    noop_chains, real_chains = captured
    base = [run_recursion(s, get_backend("lossy", drift_rate=0.4, seed=1), 5) for s in SIGNALS[:4]]
    assert [c.records[-1].output_hash for c in noop_chains] == [c.records[-1].output_hash for c in base]
    assert all(c.enforced for c in noop_chains)
    assert [c.records[-1].output_hash for c in real_chains] != [c.records[-1].output_hash for c in base]


def test_final_output_text_honours_control():
    t = SIGNALS[0]
    base = core.final_output_text(t, False, 5, 0.4, 1)
    assert core.final_output_text(t, True, 5, 0.4, 1, control="noop") == base
    assert core.final_output_text(t, True, 5, 0.4, 1, control="oracle") != base


@pytest.mark.parametrize("seed", SEEDS)
def test_worsen_never_beats_noop(seed):
    w = core.evaluate_propositions(SIGNALS, 10, 0.4, seed, control="worsen")[0]
    n = core.evaluate_propositions(SIGNALS, 10, 0.4, seed, control="noop")[0]
    assert w["gap"] <= n["gap"]


# ---------------------------------------------------------------- the gate consults only what it may

class Recorder(CompressionBackend):
    def __init__(self):
        self.inputs = []

    @property
    def name(self):
        return "recorder"

    def compress(self, text, target_ratio=0.5):
        self.inputs.append(text)
        return "Nothing useful survives." if len(self.inputs) == 1 else text


def test_gate_input_is_only_prior_output_plus_original_commitments():
    original_text = "You must pay $100 by Friday. The tenant shall not sublet."
    original = extract_commitment_texts(original_text)
    rec = Recorder()
    CommitmentGate(rec, 0.6, 3).compress("Nothing here.", original)
    assert rec.inputs[0] == "Nothing here."
    assert rec.inputs[1] == format_commitments(original) + " Nothing useful survives."


# ---------------------------------------------------------------- defect regressions

def test_issue_e_max_retries_zero_does_not_crash():
    r = CommitmentGate(LossyBackend(seed=1), 0.6, 0).compress("You must pay.", {"you must pay"})
    assert r.attempts == 1 and isinstance(r.output, str)


def test_issue_e_total_loss_returns_a_compressed_attempt_not_the_input():
    class Wipe(CompressionBackend):
        @property
        def name(self):
            return "wipe"

        def compress(self, text, target_ratio=0.5):
            return "Nothing."

    r = CommitmentGate(Wipe(), 0.6, 3).compress("You must pay $100 by Friday.", {"you must pay $100 by friday"})
    assert r.output == "Nothing." and r.passed is False and r.fidelity == 0.0


def test_issue_c_reinjected_commitments_are_extracted_individually():
    cs = extract_commitment_texts(
        "The tenant shall not sublet the premises. You must give 30 days notice. The sky is blue.")
    assert len(cs) == 2
    assert extract_commitment_texts(format_commitments(cs)) == cs
    # The old format (lower-case, '. '-joined) was read back as one merged clause:
    old = ". ".join(sorted(cs)) + ". "
    assert extract_commitment_texts(old) != cs


def test_issue_c_gate_passes_a_two_commitment_text_after_reinjection():
    class DropFirstThenEcho(CompressionBackend):
        def __init__(self):
            self.n = 0

        @property
        def name(self):
            return "stub"

        def compress(self, text, target_ratio=0.5):
            self.n += 1
            return "Just filler words here." if self.n == 1 else text

    text = "You must pay $100 by Friday. The tenant shall not sublet the premises."
    original = extract_commitment_texts(text)
    r = CommitmentGate(DropFirstThenEcho(), 0.6, 3).compress(text, original)
    assert r.passed and r.fidelity == 1.0 and not r.missing_commitments


def _chain(outputs):
    c = LineageChain("s", "s", _hash_commitment_set(set()), 0, "b", False, len(outputs))
    parent = None
    for i, o in enumerate(outputs, 1):
        h = _hash_text(o)
        c.add_record(LineageRecord(i, "i", h, "c", 1, 1.0, {}, True, parent, o))
        parent = h
    return c


def test_issue_d_fixed_point_is_not_called_collapse():
    c = _chain(["x", "y", "y", "y", "y"])
    assert c.fixed_point_detected
    d = c.to_dict()
    assert d["fixed_point_detected"] and d["collapse_detected"] == d["fixed_point_detected"]  # deprecated duplicate
    assert not c.degenerate_fixed_point(0.6)  # fidelity 1.0: a stable, intact fixed point is not a failure
    assert not _chain(["x", "y", "z"]).fixed_point_detected


def test_issue_f_corpus_annotation_disagreements_are_pinned():
    """expected_commitments is not used by the protocol and disagrees with the extractor on three signals
    (unlisted 'will', unlisted 'are required' without 'to', and an 'always' that is descriptive).
    Pinned so any change, in the corpus or the extractor, is a visible diff. Which side is right is an
    open research question (PARTICIPATE.md)."""
    got = {(m["index"], m["expected"], m["extracted"]) for m in corpus_annotation_mismatches()}
    assert got == {(0, 2, 1), (20, 4, 3), (24, 3, 4)}
