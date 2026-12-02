"""
enforcement.py — Commitment Conservation Gate

The gate is an architectural component, not a post-hoc patch.
It sits between the compressor output and the pipeline output.

Protocol:
  1. Extract commitments from ORIGINAL signal (once, at entry)
  2. Compress the signal
  3. Extract commitments from compressed output
  4. Score fidelity
  5. IF fidelity >= threshold: PASS (output compressed)
  6. IF fidelity < threshold AND retries remain:
     - Re-inject missing commitments into input
     - Re-compress (retry)
  7. IF retries exhausted: FALLBACK
     - Return best attempt seen so far
     - Log the failure

This is NOT "append missing text to the end."
That was the v1 bug. Appended text gets stripped on the next
compression cycle because the summarizer treats it as low-salience.

Instead: re-inject commitments into the INPUT before re-compression,
structured as high-salience prefix. The compressor sees them as
the most important content on retry.
"""

from typing import Set, Optional, Tuple, List
from dataclasses import dataclass, field
from .extraction import extract_commitment_texts
from .fidelity import fidelity_score, fidelity_breakdown
from .compression import CompressionBackend


def format_commitments(commitments: Set[str]) -> str:
    """Render canonical (lower-cased, unpunctuated) commitments as well-formed sentences.

    Each one is capitalised and terminated with a period. The extractor's sentence
    segmenter only splits at '. ' followed by an UPPERCASE letter, so lower-case
    '. '-joined text is read back as ONE clause and the re-injected commitments
    are not re-extracted individually.
    """
    parts: List[str] = []
    for c in sorted(commitments):
        c = c.strip()
        if not c:
            continue
        parts.append(c[0].upper() + c[1:] + '.')
    return ' '.join(parts)


@dataclass
class GateResult:
    """Result of passing a signal through the commitment gate."""
    output: str                         # The final compressed text
    passed: bool                        # Whether fidelity threshold was met
    fidelity: float                     # Final fidelity score
    fidelity_detail: dict               # Component scores
    attempts: int                       # Number of compression attempts
    original_commitments: Set[str]      # Commitments from original signal
    output_commitments: Set[str]        # Commitments in final output
    missing_commitments: Set[str]       # Commitments that were lost


class CommitmentGate:
    """
    Commitment conservation gate.
    
    Wraps a compression backend and enforces commitment preservation
    through a reject-and-retry loop with structured re-injection.

    WHAT THE GATE CONSULTS (and nothing else):
      1. the compressor's own output for the current input (the same text the
         baseline channel would have produced), and
      2. `original_commitments`: the canonical commitment strings the sieve
         extracted from the ORIGINAL signal, passed in once at chain start.
    It has no access to the random stream, the drift rate, the step counter,
    or any hidden state of the backend. Anything it re-injects comes from (2).
    The baseline channel is the same backend with no gate; that is the only
    difference between the two arms.
    """
    
    def __init__(
        self,
        backend: CompressionBackend,
        threshold: float = 0.6,
        max_retries: int = 3,
    ):
        """
        Args:
            backend: The compression backend to wrap
            threshold: Minimum fidelity score to pass (0.0 to 1.0)
            max_retries: Attempt budget per step (legacy name: it counts total
                         compression attempts, not extra retries). Values below 1
                         are treated as 1: a single attempt with no re-injection.
        """
        self.backend = backend
        self.threshold = threshold
        self.max_retries = max_retries
    
    def compress(
        self,
        text: str,
        original_commitments: Set[str],
        target_ratio: float = 0.5,
    ) -> GateResult:
        """
        Compress text through the commitment gate.
        
        Args:
            text: Text to compress (may be original or already-processed)
            original_commitments: The commitments that MUST be preserved
                                  (extracted once from the original signal)
            target_ratio: Compression target
        
        Returns:
            GateResult with output text, pass/fail, fidelity scores.
            The output is always one of the compressor's attempts (never the
            uncompressed input); when no attempt passes, the best-scoring
            attempt is returned, the earliest on ties.
        """
        budget = max(1, int(self.max_retries))
        best_output: Optional[str] = None
        best_fidelity = -1.0
        best_detail: dict = {}
        best_commitments: Set[str] = set()
        attempts_made = 0
        
        current_input = text
        
        for attempt in range(1, budget + 1):
            attempts_made = attempt
            compressed = self.backend.compress(current_input, target_ratio)
            
            output_commitments = extract_commitment_texts(compressed)
            detail = fidelity_breakdown(original_commitments, output_commitments)
            score = detail['min_aggregated']
            
            if score > best_fidelity:
                best_output = compressed
                best_fidelity = score
                best_detail = detail
                best_commitments = output_commitments
            
            if score >= self.threshold:
                return GateResult(
                    output=compressed,
                    passed=True,
                    fidelity=score,
                    fidelity_detail=detail,
                    attempts=attempt,
                    original_commitments=original_commitments,
                    output_commitments=output_commitments,
                    missing_commitments=original_commitments - output_commitments,
                )
            
            # Re-inject missing commitments as a well-formed, high-salience prefix.
            missing = original_commitments - output_commitments
            if missing and attempt < budget:
                current_input = format_commitments(missing) + ' ' + compressed
            else:
                break
        
        return GateResult(
            output=best_output,
            passed=False,
            fidelity=best_fidelity,
            fidelity_detail=best_detail,
            attempts=attempts_made,
            original_commitments=original_commitments,
            output_commitments=best_commitments,
            missing_commitments=original_commitments - best_commitments,
        )


def baseline_compress(
    backend: CompressionBackend,
    text: str,
    target_ratio: float = 0.5,
) -> str:
    """
    Baseline compression — no gate, no enforcement.
    Just compress and return whatever comes out.
    """
    return backend.compress(text, target_ratio)
