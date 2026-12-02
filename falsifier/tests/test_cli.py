"""Tests for the falsifier CLI and proposition logic (stdlib + pytest only)."""

import json
import os

from falsifier import core
from falsifier.cli import main

HERE = os.path.dirname(__file__)
CASES = os.path.join(HERE, "..", "examples", "cases.example.json")
SIGNAL = "You must pay $100 by Friday if the deal closes. The sky is blue. Late payments will incur a 5% penalty."


def _run(tmp_path, *argv):
    out = tmp_path / "r.json"
    rc = main(list(argv) + ["--out", str(out)])
    return rc, json.loads(out.read_text())


def test_output_schema_and_simulated_label(tmp_path):
    rc, r = _run(tmp_path, "--backend", "lossy", "--depth", "5", "--drift", "0.4", "--seed", "1")
    assert rc in (0, 1)  # a real verdict; which one is the simulator's business, not the schema test's
    for k in ("version", "commit", "seed", "backend", "params", "propositions"):
        assert k in r
    assert "SIMULATED" in r["notice"]
    assert [p["id"] for p in r["propositions"]] == ["P1", "P2", "P3"]
    for p in r["propositions"]:
        for k in ("id", "statement", "verdict", "baseline", "enforced", "gap", "collapse", "reason"):
            assert k in p
        assert p["verdict"] in ("holds", "breaks", "inconclusive")


def test_explicit_seed_is_deterministic_and_matters(tmp_path):
    f = tmp_path / "t.txt"
    f.write_text(SIGNAL)
    base = ["--text-file", str(f), "--depth", "1", "--drift", "0.1"]
    _, a = _run(tmp_path, *base, "--seed", "1")
    _, b = _run(tmp_path, *base, "--seed", "1")
    assert a["propositions"] == b["propositions"]
    baselines = {_run(tmp_path, *base, "--seed", str(s))[1]["propositions"][0]["baseline"] for s in (1, 2, 3)}
    assert len(baselines) > 1  # different seeds give different simulated runs


def test_default_seed_keeps_text_hash_behavior(tmp_path):
    _, r = _run(tmp_path, "--depth", "5")
    assert r["seed"] is None and r["seed_mode"] == "text-hash default"


def test_empty_extraction_is_inconclusive_not_holds(tmp_path):
    f = tmp_path / "t.txt"
    f.write_text("The meeting went well and everyone enjoyed the sandwiches.")
    rc, r = _run(tmp_path, "--text-file", str(f))
    assert rc == 2
    assert {p["id"]: p["verdict"] for p in r["propositions"]}["P3"] == "inconclusive"


def test_single_signal_p2_inconclusive(tmp_path):
    f = tmp_path / "t.txt"
    f.write_text(SIGNAL)
    rc, r = _run(tmp_path, "--text-file", str(f), "--seed", "1")
    assert rc in (1, 2)  # P1 may break (rc 1) or hold (rc 2 via P2); never 0 with P2 inconclusive
    assert {p["id"]: p["verdict"] for p in r["propositions"]}["P2"] == "inconclusive"


def test_exit_code_one_when_proposition_breaks(tmp_path):
    # Known case: at depth 1, drift 0.1, seed 1 the simulated baseline keeps the
    # commitment, so enforcement shows no gap and P1 breaks.
    f = tmp_path / "t.txt"
    f.write_text(SIGNAL)
    rc, r = _run(tmp_path, "--text-file", str(f), "--depth", "1", "--drift", "0.1", "--seed", "1")
    assert {p["id"]: p["verdict"] for p in r["propositions"]}["P1"] == "breaks"
    assert rc == 1


def test_cases_report_extraction_match(tmp_path):
    rc, r = _run(tmp_path, "--cases", CASES, "--seed", "7")
    assert rc in (1, 2)  # the no-commitment case makes P3 inconclusive; P1 may breaks
    by_id = {c["id"]: c for c in r["cases"]}
    assert by_id["payment-basic"]["extraction_matched_expectations"] is True
    assert by_id["no-commitment-prose"]["extraction_matched_expectations"] is True
    assert by_id["no-commitment-prose"]["propositions"][2]["verdict"] == "inconclusive"


def test_case_with_wrong_expectation_reports_missing():
    c = core.evaluate_case({"id": "x", "text": SIGNAL, "expected_hard_commitments": ["must never reboot"]},
                           depth=3, drift=0.4, seed=1)
    assert c["extraction_matched_expectations"] is False
    assert c["missing_expected"] == ["must never reboot"]


def test_exit_codes_pinned_for_fixed_config(tmp_path):
    """Defaults (depth 10, drift 0.4, corpus): controls behave -> 0; real gate P1 breaks -> 1."""
    assert main(["--seed", "1", "--control", "positive", "--out", str(tmp_path / "a.json")]) == 0
    assert main(["--seed", "1", "--control", "negative", "--out", str(tmp_path / "b.json")]) == 0
    assert main(["--seed", "1", "--control", "all", "--out", str(tmp_path / "c.json")]) == 0
    rc, r = _run(tmp_path, "--seed", "1")
    assert rc == 1 and r["propositions"][0]["verdict"] == "breaks"
