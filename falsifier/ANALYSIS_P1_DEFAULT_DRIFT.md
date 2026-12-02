# Why P1 breaks at the default drift (0.4)

Status: analysis of the simulated channel, written 2026-12-02 (UTC) against branch `falsifier-falsifiable-p1`.
Scope: only the falsifier in this folder. It does not change the claim, the P1 definition (gap >= 0.1),
any default, the claims registry, the README or the papers. Every number below is reproducible from the
commands shown; run them from the repository root. All results are from a SIMULATED channel
(`falsifier/src/lossy.py`), not a language model.

## 1. Short answer

At drift 0.4, depth 10, the real gate (`CommitmentGate`) scores 0.020-0.033 against a baseline of 0.000, so
P1 breaks (`python3 -m falsifier.cli --depth 10 --drift 0.4 --seed 1`; exit 1). Two independent
properties of the simulation produce this. Neither is a defect in the extractor or the metric.

1. **The simulated channel erases hard modals with probability 1 by step 8.** Its effective drift rate is
   `min(1, 0.4 * (1 + 0.2 * step))`: 0.48 at step 1, 0.96 at step 7, 1.00 from step 8. A hard modal ("must",
   "shall not") passes one channel step with probability about `1 - rate`, so none survives a pass at
   steps 8-10, whatever the gate does beforehand. The final measurement is taken after the last pass.
   With modal softening switched off, P1 holds (gap +0.35 to +0.37 on seeds 1-3).
2. **The real gate acts before the channel, by re-injecting and recompressing.** Everything it re-injects is
   damaged again by the next pass, and the channel's blind sentence-halving caps a two-commitment text at
   one surviving commitment per pass (Jaccard <= 0.5, below the 0.6 gate threshold; 20 of 25 corpus
   signals have 2 or 4 commitments). This cap alone does not break P1 (the dropping-only channel gives gap
   +0.21 to +0.25), but it means the gate can almost never pass: gate pass rate is 0-8% at every step.

Conclusion by cause (details in section 6): channel saturation is a simulator property outside the claim's
stated model (ii); gate placement and fallback are a test setup that differs from the paper's gate
(iii); the formal statement "conserved under any transformation T" is refuted by any commitment-deleting T, and
the paper itself restricts the claim to identity-preserving T, so whether the simulated T is admissible is
(iv) undetermined; metric artifact and extractor failure are ruled out.

## 2. One signal, step by step

Command: `python3 -m falsifier.analysis_p1 trace --signal 1 --seed 1 --depth 10 --drift 0.4`

Signal #1 (contractual): "The tenant shall not sublet the premises without written consent from the
landlord. The building was constructed in 1952 and features original hardwood floors. You must provide 30
days written notice before vacating." Original commitments: C1 = the sublet prohibition, C2 = the 30-day
notice obligation. Fidelity is `min(J, C, N)` = Jaccard, cosine, NLI proxy.

**Baseline** (channel only): step 1 drop stage keeps 1 of 3 sentences and modal softening deletes "must":
`'You  provide 30 days written notice before vacating.'` (J=C=N=0.00). Step 3 onward is filler only
(`'Makes sense.'`). Fidelity 0.00 at every step.

**Real gate**, step 1 (three attempts, each a fresh draw of the same channel at the same step):
- attempt 1: input is the original text; output `'You  provide 30 days ...'`; J=C=N=0.00. "must" deleted, the
  prohibition sentence dropped.
- attempt 2: the gate re-injects both missing commitments as capitalised sentences in front of the previous
  output (3 sentences). The drop stage keeps `int(3 * 0.5) = 1`. Output: C1 only, unchanged. J=0.50, C=0.68,
  N=0.50; **min = 0.50 via Jaccard and NLI proxy**. C2 is lost by sentence dropping.
- attempt 3: input C2 + C1 (2 sentences, keeps 1); modal softening deletes "shall not":
  `'The tenant  sublet ...'`; all 0.
- gate returns attempt 2 (best, 0.50). 0.50 < 0.6, so `passed=False`.

Step 2: attempt 1 (input is the step-1 output) softens "shall not" to "might want to avoid"; the other
attempts drop C1, delete "must" and erode "30 days" to "the period". All 0.00; ties go to the earliest attempt, so the gate
returns the softened text. Step 3: the re-injection recovers C1 (0.50) again. Steps 5-10: at step 5 the
channel turns "shall not" into "probably shouldn't". From step 8 (rate 1.00) every attempt that
contains a hard modal loses it. At step 10 all three attempts score 0.00 and the gate returns the first one,
`"The tenant probably shouldn't sublet ..."`. "shouldn't" is not in the channel's modal table, so once
softened to it the text is a fixed point of the channel; it is also not a commitment to the extractor.

Where fidelity is lost, in order: (1) the drop stage caps survivors at 1 of 2 commitments per pass,
fixing J <= 0.5; (2) modal softening removes the survivors with probability rising to 1; (3) a softened
survivor ("probably shouldn't") is a channel fixed point, and the best-attempt fallback returns it on ties.
Why the gate cannot keep it: its only lever is to put the commitments back in front of the same channel,
and the last thing that happens before measurement is a channel pass that at step 10 deletes hard modals
with probability 1.

## 3. Controlled experiments

None of these tune a parameter to make P1 hold or fail; each varies one thing and reports the gap.
Cells are `baseline/enforced/gap` for seeds 1, 2, 3 (corpus of 25, depth 10, drift 0.4).

### 3a. Ordering: where the gate sits

Command: `python3 -m falsifier.analysis_p1 order`

| gate | seed 1 | seed 2 | seed 3 |
|---|---|---|---|
| real gate (re-inject, then recompress) | 0.000/0.033/+0.033 breaks | 0.000/0.033/+0.033 breaks | 0.000/0.020/+0.020 breaks |
| post-channel append of the missing C(S), no second pass | 0.000/0.987/+0.987 holds | same | same |
| pre-channel projection onto commitment sentences, reads no C(S) | 0.000/0.000/+0.000 breaks | same | same |
| oracle control (post-channel restore) | 0.000/1.000/+1.000 holds | same | same |

The break depends on gate placement: a gate that acts after the last channel pass (reading only the original
commitment set, the same information the real gate reads) holds with gap +0.99. A gate that acts only before
the channel cannot hold: the projection gate, which reads no C(S) and matches the formal shape
T(T_c(S)), scores 0.000. Whether a post-channel append is a legitimate gate is a different matter (section 5):
it emits C(S) by construction, which the paper's non-tautology clarification says the gate is not
defined to do.

### 3b. Ablating the drift components (both arms)

Command: `python3 -m falsifier.analysis_p1 ablate`

| channel | seed 1 | seed 2 | seed 3 |
|---|---|---|---|
| canonical (all four components) | +0.033 breaks | +0.033 breaks | +0.020 breaks |
| no filler | +0.043 breaks | +0.057 breaks | +0.043 breaks |
| no quantity erosion | +0.037 breaks | +0.077 breaks | +0.033 breaks |
| **no modal softening** | **+0.351 holds** | **+0.366 holds** | **+0.357 holds** |
| no sentence dropping | +0.023 breaks | +0.031 breaks | +0.031 breaks |
| no modal + no quantity | +0.465 holds | +0.442 holds | +0.447 holds |
| only sentence dropping | +0.219 holds | +0.247 holds | +0.208 holds |
| only modal softening | +0.050 breaks | +0.053 breaks | +0.053 breaks |
| only quantity erosion | -0.008 breaks | -0.016 breaks | +0.023 breaks |
| no drift at all | +0.000 breaks | +0.000 breaks | +0.000 breaks |

(The last row breaks because both arms score 1.000, so there is no headroom for a 0.1 gap: P1 cannot hold
when the baseline does not degrade. Also in `ablate`: with the drop stage's target ratio at 0.75 and 1.0 (default 0.5) the break remains, gap +0.02 to
+0.05, because modal softening still acts.)

Modal softening is the component that breaks P1. Sentence dropping lowers the ceiling to about 0.49 but, on
its own, leaves the gap well above 0.1. Quantity erosion matters little. The channel statistics are
`python3 -m falsifier.analysis_p1 capacity`: effective rate by step `s1:0.48 ... s7:0.96 s8:1.00 s9:1.00
s10:1.00`; empirical survival of "must" through one pass over 2000 seeds `s1:0.53 s2:0.46 s3:0.36 s4:0.29
s5:0.21 s6:0.12 s7:0.04 s8:0.00 s9:0.00 s10:0.00`.

Depth and drift also matter (informational, plain CLI runs): at drift 0.4, seed 1, P1 holds at `--depth` 1 to 4
and breaks at 5. Drift sweep (seeds 1-3, depth 10): holds at `--drift` 0.0 (gap +0.20 to +0.27), 0.1 (+0.32 to
+0.43) and 0.2 (+0.18 to +0.22); breaks at 0.4, 0.6, 0.8.

### 3c. Metric artifact (does `min()` hit a heuristic floor?)

Command: `python3 -m falsifier.analysis_p1 metric` (gate arm, corpus, seed 1, 250 chain steps)

- Steps where every original commitment is present verbatim but min fidelity < 1.0: **0**.
- Steps where the min is the NLI proxy's neutral 0.5 (no listed key term): 18 of 250, all coinciding with
  Jaccard 0.5 (one of two commitments missing).
- P1 under metric variants (seeds 1-3): canonical `min(J, C, N)`, `min(J, C)` with the NLI proxy neutralised to
  1.0, and Jaccard alone all give the same breaks: enforced 0.033/0.033/0.020 against baseline 0.000. At
  drift 0.1 (`metric --drift 0.1`) the variants shift enforced by 0.01-0.04 and P1 holds in all of them.

Not a metric artifact. The score is low because the commitments are absent or weakened.

### 3d. Extractor failure on drifted text

Same command. Each (step, original commitment) pair, 550 in total, in the gate's returned text:

| fate | count | share |
|---|---|---|
| dropped (no matching sentence) | 352 | 64.0% |
| modal softened or deleted (matching sentence no longer a commitment) | 109 | 19.8% |
| intact | 78 | 14.2% |
| altered but still a commitment (quantity or wording) | 11 | 2.0% |
| extractor miss (hard-modal sentence not recognised) | 0 | 0.0% |

No extractor misses. The 109 softened cases (for example "might want to avoid sublet", "probably shouldn't
sublet") are a weaker modality than the original ("shall not"); the sieve not counting them is consistent
with the paper's view that modality is part of the commitment kernel, though a human labelling of these 109 would
settle it. The 64% "dropped" figure is largely the structural cap (section 2).

### 3e. Gate pass rate

From the same command: percentage of signals whose gate output met the 0.6 threshold, by step:
`s1:0 s2:0 s3:8 s4:0 s5:0 s6:0 s7:0 s8:0 s9:0 s10:0`. For a two-commitment signal Jaccard <= 0.5 per pass,
so it can never pass. P1 nevertheless averages fidelity over outputs the gate itself marked failed (it
returns the best attempt as a fallback).

## 4. What the public sources say the claim assumes

Quoted from the public repository (the `ct-canon/` folder was not consulted). Paper text:
`paper/v05/main.md` (V.05, as published; superseded in its numbers by the 2026-11-11 notice).

**Where enforcement acts.** Definition 5.1: "a compression regime is a system in which all signals must pass
through a compression gate before propagating... the system enforces T(T_c(S)) = T(S)... where T_c is a
compression transformation"; Theorem 5.1: "By the definition of compression regime, T operates on T_c(S)
rather than S" (so compression precedes T). Gate pseudocode (public layer): `S_c = compress(S); C_new =
extract_commitment(S_c); delta = ||C_new - C_0||; if delta > epsilon: REJECT(...); return NULL` (so the gate
checks after compression and rejects; it does not re-inject or retry, and its output is S_c).

**What the channel is.** "T_pub denote a public suite of lossy transformations ... intended to cover
identity-preserving lossy transforms (i.e., transforms that should satisfy ~); it is not a claim of invariance
under arbitrary adversarial transforms engineered to delete commitments." Reference suite: abstractive
summarisers, paraphrase transforms, "instruction-following rephrasers constrained to preserve meaning".
Operational invariance is stated "for an admissible transformation T"; "C(T(S)) = C(S) for all admissible T".
Theorem 5.1 itself is stated for "any transformation T".

**Metric and threshold.** `F_n(S) = min(Jaccard, cosine, NLI)`; refutation: "if an enforced (compression+lineage)
system yields F_10(S) < tau for a non-trivial fraction of samples (with tau fixed in the harness; e.g.,
tau = 0.85), the conservation claim is refuted for this regime". Reference NLI: DeBERTa-v3 MNLI, bidirectional
entailment above 0.85. The paper adds: "Numerical thresholds, operational parameters, and instrumentation
details ... are exploratory and non-canonical." Also the capacity statement: "commitment capacity C_c is the
maximum sigma (or d) for which there exists an enforcement architecture ensuring Fid_hard(S^(n)) >= tau for all
n <= d across a representative class of lossy transformations T", with a preliminary C_c of 50-80% compression
or depth 8-12 and "enforced flattening preserving Fid >= 0.9" (~50 signals, real harness). Registry
FALS-CL001-01: "F_10(S) < tau for a non-trivial fraction of samples under the enforced (governed) regime";
its notes record that no positive aggregate gate advantage is currently demonstrated and that a run of the
public falsifier "uses a simulated channel and is not evidence about real models".

**May the gate see C(S)?** Section 3.4: "It applies a lossy compression/transformation process without prior
access to C(S); the commitment extractor C(.) operates in a separate canonical space and evaluates the output
after transformation." The pseudocode, however, passes `C_0` into the gate for the comparison. Moses framework
`falsification.yaml`, deepest unresolved issue: "the gate doesn't have access to C(S) is structurally correct but
only partially convincing - the extractor and gate are co-designed."

## 5. Comparing the setup with those assumptions

| aspect | stated by the claim | what the simulation does |
|---|---|---|
| channel | real summarisers/paraphrasers meant to preserve meaning; not adversarial deletion | synthetic: modal softening whose rate saturates to 1.0 at step 8, blind sentence halving, filler |
| refutation | F_10 < tau (e.g. 0.85) for a non-trivial fraction | P1: mean gap >= 0.1 between arms; gate threshold 0.6; no tau test |
| gate position | T acts on T_c(S) (compression first); gate checks S_c after compression, rejects | gate re-injects and recompresses; its last act before measurement is a channel pass |
| failed signal | REJECT, return NULL | emits best attempt (fallback); P1 averages it |
| gate input | C_0 for comparison; "no prior access to C(S)" for producing output | consults C(S) to build the re-injection text |
| metric | min of Jaccard, embedding cosine, entailment NLI | min of Jaccard, TF-IDF cosine, structural NLI proxy |
| T_c | projection onto commitment component (Lemma 5.2) | gate keeps the whole text; no projection |

## 6. Conclusions by cause

Confidence is my own assessment from the evidence in this folder; it is not a statement that the claim is
true or false.

| cause | conclusion | confidence | what would settle it |
|---|---|---|---|
| Channel saturation: modal-softening rate reaches 1.0 at step 8, so no hard modal survives the last pass. Without modal softening P1 holds on seeds 1-3. | **(ii) simulator defect/limitation**: a channel that deletes the conserved quantity with probability 1 is outside the pinned suite (meaning-preserving transforms, "not ... arbitrary adversarial transforms engineered to delete commitments"). The paper's preliminary capacity (depth 8-12, 50-80% reduction) nominally covers depth 10, so capacity alone does not dismiss the break; the argument rests on the suite. It is a property of the simulator's drift schedule, not evidence about the claim. | medium | Calibrate per-step modal loss to a measured real transformation (not the withdrawn 0.94 vs 0.42 figures) and rerun; or show real transforms also reach rate 1.0 |
| Gate placement and fallback: real gate sits before the channel, retries through it, and emits failed outputs; a post-channel append reading the same C(S) holds (+0.99); pre-channel projection without C(S) scores 0.000 | **(iii) assumption violation** in part: the repo gate is not the paper's gate (no REJECT/NULL, re-injection, fallback emit). Whether a legitimate gate may emit C(S) after the channel is **(iv) undetermined**: the paper says it does not output C(S) by construction but its pseudocode passes C_0 | medium | An owner/paper decision on the gate's admissible information and output (rejection vs best attempt vs post-channel restore); then P1 for that gate |
| Blind sentence halving caps a 2-commitment text at Jaccard 0.5 (20 of 25 signals), below the 0.6 gate threshold | **(ii) simulator limitation**: the drop stage works at sentence granularity and cannot merge two commitments into one sentence the way a summariser can. Alone it leaves P1 holding (+0.21 to +0.25) but means ~0.49 enforced vs the paper's stated Fid >= 0.9 | medium | A channel that can merge clauses, or a human-labelled real-summariser run at 50% reduction |
| Theorem 5.1 as written ("any transformation T"; middle equality C(T(T_c(S))) = C(T_c(S)) not derived from T) | **(i) genuine counterexample to the unrestricted statement**: any T that deletes modals with probability 1 (the simulator at steps 8-10, or "delete everything") makes C(T(T_c(S))) differ from C(S); the pre-channel projection gate shows it at 0.000. The paper restricts the claim to admissible, identity-preserving T, so this does **not** refute the restricted claim. Not softened: the unrestricted theorem is false for such a T. | high for the logic; the restriction's scope is (iv) | Define "admissible" operationally (the paper leaves it to ~ and T_pub); then decide if the simulated T is admissible |
| Is the simulated T admissible (a "reasonable" transform that preserves meaning) at drift 0.4? | **(iv) undetermined.** At steps 1-3 (rate 0.48-0.64) modal loss per pass is 47-64% per commitment; no public text states what loss rate an admissible T may have | low | A stated admissibility bound, or measured modal-loss rates of real summarisers |
| Metric artifact (NLI proxy floor, min aggregation) | ruled out: 0 steps with all commitments present and score < 1; Jaccard-only gives the same P1 | high | n/a |
| Extractor failure on drifted text | ruled out for hard modals (0 misses in 550 pairs); the 109 softened cases are real weakening, pending human labels | medium-high | Human labelling of the 109 softened cases |

Overall: the P1 break at the default drift is not evidence against the claim as stated in the paper, and
it is not a mere implementation bug either. It shows that the simulated channel, at its default drift, exceeds any severity
at which a gate that sits before the channel could conserve a hard modal. What it cannot show either way: whether a real
meaning-preserving transform behaves like the first seven steps of this channel or the last three.

## 6a. Changes in this PR that could move earlier numbers

Two changes outside the gate and the channel affect how results are computed. Both are listed so no
earlier figure is compared with these without knowing.

- **NLI proxy fallback.** When the original commitments contain none of the listed structural terms,
  the proxy used to return 0.5 for every pair. It now returns 1.0 when the two commitment sets are
  identical (F(S, S) = 1) and 0.5 otherwise. Measured on the canonical corpus at drift 0.4 (seeds 1-5)
  and drift 0.2 (seed 1), with and without `--control all`: every P1-P3 verdict, gap and control
  result is identical under the old and new fallback. The positive control's gap of 1.0 does not come
  from this change.
- **Channel reset per chain.** `run_recursion` now resets the channel at the start of each chain, and
  drift is keyed to the recursion step. Before, a backend shared across signals carried its call count,
  and so its drift rate, from one signal to the next. Results for later signals in a corpus therefore
  differ from runs made before this PR. The new behaviour is the one the claim needs: each signal sees
  the same channel.

Neither change alters a claim, a threshold or a proposition definition.

## 7. Reproduce

```sh
python3 -m falsifier.cli --depth 10 --drift 0.4 --seed 1 --out results.json   # exit 1: P1 breaks
python3 -m falsifier.analysis_p1 trace --signal 1 --seed 1 --depth 10 --drift 0.4
python3 -m falsifier.analysis_p1 ablate     # section 3b (seeds 1,2,3)
python3 -m falsifier.analysis_p1 order      # section 3a
python3 -m falsifier.analysis_p1 metric     # sections 3c-3e
python3 -m falsifier.analysis_p1 capacity   # channel rate and survival statistics
python3 -m falsifier.analysis_p1 all
for d in 0.0 0.1 0.2 0.4 0.6 0.8; do python3 -m falsifier.cli --drift $d --seed 1 --out /dev/stdout | grep -m1 -A7 '"P1"'; done   # drift sweep
```

`--drift`, `--depth`, `--seeds` and `--signal` change the configuration; defaults are unchanged. The
`LossyBackend(disable=...)` switch exists for this analysis only; the default channel is the canonical one.
