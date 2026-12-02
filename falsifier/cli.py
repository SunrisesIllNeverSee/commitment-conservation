"""
Headless falsifier CLI.

    python -m falsifier.cli --backend lossy --depth 10 --drift 0.4 --seed 1 \
        --corpus falsifier/corpus/canonical_corpus.json --out results.json

Exit codes: 0 all propositions hold, 1 any breaks, 2 inconclusive (and none break).
With --control: 0 the harness told the controls apart as expected, 4 it did not.
All results are from a SIMULATED lossy channel, not a real model.
"""

import argparse
import json
import os
import sys

from . import core
from .src.runner import DEFAULT_CORPUS_PATH, DEFAULT_DEPTH, load_corpus


def _shown(path: str) -> str:
    """Path as shown in output: relative to the cwd when possible, never an absolute home path."""
    try:
        rel = os.path.relpath(path)
    except ValueError:
        return os.path.basename(path)
    return os.path.basename(path) if rel.startswith("..") else rel


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="python -m falsifier.cli",
        description="Run the commitment-conservation falsifier on a SIMULATED lossy channel.",
    )
    p.add_argument("--backend", default="lossy", choices=["lossy"],
                   help="Only the simulated lossy channel is supported.")
    p.add_argument("--depth", type=int, default=DEFAULT_DEPTH, help="Recursive compression depth (default 10).")
    p.add_argument("--drift", type=float, default=0.4, help="Simulated drift rate 0.0-1.0 (default 0.4).")
    p.add_argument("--seed", type=int, default=None,
                   help="Explicit seed. Omitted: the original text-hash-derived behavior is used.")
    src = p.add_mutually_exclusive_group()
    src.add_argument("--corpus", help=f"Corpus JSON (default: {DEFAULT_CORPUS_PATH}).")
    src.add_argument("--text-file", help="Plain-text file treated as a single signal.")
    src.add_argument("--cases", help="Counterexample cases JSON: [{id,text,expected_hard_commitments,note}].")
    p.add_argument("--control", choices=["positive", "negative", "all"], default=None,
                   help="Run control gates instead of the real gate. positive: an oracle gate that restores "
                        "the original commitments (P1 must hold). negative: a no-op gate and a gate that "
                        "deletes a commitment (P1 must break). Exit 0 if the harness behaved as expected, "
                        "4 if it did not.")
    p.add_argument("--out", default=None, help="Write the JSON result here (default: stdout).")
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    if args.depth < 1:
        print("--depth must be >= 1", file=sys.stderr)
        return 3
    if not 0.0 <= args.drift <= 1.0:
        print("--drift must be between 0.0 and 1.0", file=sys.stderr)
        return 3

    cases_out = None
    try:
        if args.cases:
            cases = core.load_cases(args.cases)
            signals = [c["text"] for c in cases]
            cases_out = [core.evaluate_case(c, args.depth, args.drift, args.seed) for c in cases]
            input_desc = {"cases": _shown(args.cases)}
        elif args.text_file:
            with open(args.text_file, "r", encoding="utf-8") as f:
                signals = [f.read()]
            input_desc = {"text_file": _shown(args.text_file)}
        else:
            path = args.corpus or DEFAULT_CORPUS_PATH
            signals = [e["signal"] for e in load_corpus(path)]
            input_desc = {"corpus": _shown(path)}
    except (OSError, ValueError, KeyError) as exc:
        print(f"input error: {exc}", file=sys.stderr)
        return 3

    props = core.evaluate_propositions(signals, args.depth, args.drift, args.seed)
    controls = (core.evaluate_controls(signals, args.depth, args.drift, args.seed, args.control)
                if args.control else None)
    result = {
        "version": core.VERSION,
        "commit": core.git_commit(),
        "seed": args.seed,
        "seed_mode": "explicit" if args.seed is not None else "text-hash default",
        "backend": args.backend,
        "channel": "SIMULATED lossy channel",
        "notice": core.SIMULATION_NOTICE,
        "params": {"depth": args.depth, "drift": args.drift, "signals": len(signals), **input_desc},
        "overall": core.overall_verdict(props),
        "propositions": props,
    }
    if cases_out is not None:
        result["cases"] = cases_out
    if controls is not None:
        result["controls"] = controls

    text = json.dumps(result, indent=2)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(text + "\n")
    else:
        print(text)
    if controls is not None:
        return 0 if controls["ok"] else 4
    return core.exit_code(props)


if __name__ == "__main__":
    sys.exit(main())
