# Two open questions behind Claim 1 / Theorem 5.1

Status: research note for outside contributors. It does not change any claim, theorem, threshold,
proposition or default. Every simulator result below comes from the SIMULATED channel
(`falsifier/src/lossy.py`), not a language model, and says nothing about real models.

Sources used: the paper (`paper/v05/main.md`), the claims registry (`claims/`), the falsifier code and
[`ANALYSIS_P1_DEFAULT_DRIFT.md`](ANALYSIS_P1_DEFAULT_DRIFT.md), and the correction notice
(`paper/corrections/2026-11-11/README.md`). The V.05 numbers are superseded by that notice.

Two questions stay open:

- **Q-A. What makes a transformation T admissible?** Theorem 5.1 says "any transformation T". The
  operational test, the invariance condition and the definition of the reference suite say "admissible"
  or "identity-preserving". No public text defines the word.
- **Q-B. What may the governance gate see?** Section 3.4 of the paper says the gate works "without prior
  access to C(S)". The paper's gate pseudocode compares against the original commitment set `C_0`, and the
  falsifier's `CommitmentGate` uses C(S) to build its re-injection text.

## 1. Established boundaries

Each item is tagged with how it is known. "Follows from the stated assumptions" means it follows from the
paper's own definitions. "Shown in the simulator" means a reproducible run. "Argument" means a short
argument anyone can check, not a measurement.

| # | Boundary | Basis |
|---|---|---|
| B1 | The unrestricted statement "C(T(S)) = C(S) for any transformation T" is false for some T. Take T = "delete every sentence". Then C(T(S)) is empty while C(S) is not. Theorem 5.1's proof derives C(T(T_c(S))) = C(T_c(S)) without using any property of T, so as written it cannot be right for every T. | Argument (and the paper itself limits the claim: the reference suite is "not a claim of invariance under arbitrary adversarial transforms engineered to delete commitments") |
| B2 | Any T that deletes all modal tokens ("must", "shall not") breaks conservation if the extractor keys on modals, as the falsifier's extractor does. | Argument |
| B3 | The identity map conserves commitment trivially, so the claim is non-vacuous only for T that change the text. | Follows from the stated assumptions (Definition 2.8) |
| B4 | Any T that is a projection onto the commitment component, followed by no further loss, conserves it. This is the gate shape described by Lemma 5.2. It is only informative if the projection can be built without reading C(S) (see Q-B). | Follows from the stated assumptions (Lemma 5.2) |
| B5 | A gate that reads C(S) and writes it verbatim after the last lossy step conserves commitment by construction. The falsifier's `oracle` control does this and holds P1 (gap 1.000). It shows the harness can detect a working gate. It is not evidence that a gate can conserve commitment without C(S). | Shown in the simulator (`--control positive`) |
| B6 | A gate that changes nothing cannot beat the baseline. The `noop` control gives gap exactly 0. | Shown in the simulator (`--control negative`) |
| B7 | At drift 0.4, depth 10, the real gate breaks P1 (enforced 0.020 to 0.033 against baseline 0.000, seeds 1 to 3). | Shown in the simulator |
| B8 | The simulated channel deletes a hard modal with probability about 1 at steps 8 to 10. With modal softening switched off, P1 holds (gap +0.35 to +0.37). So the break is driven by that one channel component. | Shown in the simulator |
| B9 | A gate that acts only before the channel cannot hold against a channel that deletes modals with probability 1 at the last step. The pre-channel projection gate, which reads no C(S), scores 0.000. | Shown in the simulator |
| B10 | A gate that acts after the last channel pass and reads only C(S) holds (gap +0.99). Whether that is a legitimate gate is Q-B. | Shown in the simulator |
| B11 | Given that the paper restricts the claim to admissible T, B1 and B8 are not a refutation of the restricted claim. They show the restricted claim cannot be tested until "admissible" is pinned down. | Argument, consistent with the analysis file |
| B12 | The paper calls its numerical thresholds "exploratory and non-canonical", and the 2026-11-11 notice says the earlier headline figures do not reproduce. So no threshold or earlier result settles either question. | Follows from the published text and the notice |

Neither question is settled by these boundaries. B1 to B4 mark the edges of the space. B7 to B10 show how
sensitive the outcome is to the two choices. The paper's claim sits somewhere in between.

## 2. Competing readings of "admissible T"

Each reading would turn Claim 1 into a different statement. None is adopted here.

### 2.1 Meaning-preserving under entailment

T is admissible if T(S) and S entail each other, judged by a fixed procedure (the paper's reference
metric uses bidirectional entailment above a threshold).

- Claim 1 would say: if S and T(S) entail each other, then C(T(S)) = C(S), or the difference stays
  below epsilon.
- True or false: this is close to the paper's own wording ("identity-preserving"). It is circular if
  commitment is defined as whatever survives such transforms (the paper raises this itself in Section 3.4).
  It also depends on an entailment judge. Entailment judges are not neutral about modal strength:
  "should" and "must" can be judged as entailing each other. The 109 softened cases in the analysis
  (section 3d) are of exactly this kind, and no human labels exist for them yet.
- How to test: write pairs (S, T(S)) where one commitment is softened ("shall not" to "probably shouldn't"),
  have people label whether they are meaning-preserving, and check what the extractor and the NLI proxy
  say. Submit them as `--cases`. Disagreement between labels and extractor is the result.

### 2.2 Bounded per-step loss

T is admissible if it destroys at most a fraction r of commitments per step, with r below some bound.

- Claim 1 would say: a gate conserves commitment after n steps if r is small enough relative to n and the
  gate's repair ability. This turns the paper's "commitment capacity" (depth and compression ratio) into a
  statement about r.
- True or false: B8 and the drift sweep point this way. The claim holds at drift 0.0 to 0.2 and fails at 0.4
  and above, which suggests a threshold that depends on how the loss is placed relative to the gate. The
  bound would be a parameter, not a fact. The simulator's rate climbs to 1.0 by step 8, so it is not a
  bounded-loss channel at depth 10. At steps 1 to 3 its per-pass modal loss is already 47 to 64 percent.
- How to test: run `--depth` and `--drift` sweeps and report where P1 flips for different seeds. A cleaner
  test needs a channel whose per-step loss is held constant. That would be a new backend, which is a code
  change and a separate proposal.

### 2.3 Channels with recoverable modal information

T is admissible if modal information survives T in some form from which it could be recovered (for example,
T(S) retains the "must" in some weakened but detectable wording), so a gate could in principle recover it.

- Claim 1 would say: conservation is possible exactly when T is an information-preserving map on the
  commitment component. This links to the data-processing inequality: no step after T can add
  information about C(S) that T discarded (Cover and Thomas, 2006).
- True or false: the argument gives a necessary condition for any gate that does not read C(S). If T
  deletes the commitment bit with probability 1, no later gate can recover it without outside information
  (B9). It does not give a sufficient condition. It also leaves open what "recover" means: a gate that reads
  the original is excluded by Q-B, so the notion of recoverable depends on Q-B.
- How to test: estimate the mutual information between the commitment set before and after a channel
  pass over many seeds, and compare gate variants against that ceiling. A gate that beats the ceiling must
  be reading something it should not.

### 2.4 Restricted to real summarisers and paraphrasers

T is admissible if it is one of a named set of real systems (abstractive summarisers, paraphrasers,
instruction-following rephrasers, as in the paper's reference suite).

- Claim 1 would say: for these systems, a gated pipeline keeps F_n above tau. This is an empirical statement
  about specific systems, not a theorem about all T.
- True or false: the simulator cannot say anything about this. The falsifier has no real-model backend, and
  the 2026-11-11 notice reports no positive gate advantage on the one real-model run it re-audited.
  The answer may differ by system, prompt, language and domain.
- How to test: run real systems on the corpus, label commitments by hand, and report where commitments
  are lost. The falsifier's extraction and fidelity code can score outputs you generate. This needs a real
  backend that does not exist in the repository today, so for now results come from `--cases` and human labels.

### 2.5 What the readings share

They differ on whether admissibility is a property of the text pair, of the loss rate, of the channel, or of
a named system. They also differ on whether admissibility may be judged using C(S). That connects the two
questions: a reading that checks admissibility against C(S) imports the circularity discussed next.

## 3. Competing readings of gate visibility

| Reading | What the gate reads | Consequence |
|---|---|---|
| G1. Gate sees C(S) | The original commitment set, plus the compressed text | Matches the paper's pseudocode, which passes `C_0` to the gate, and the repo's `CommitmentGate`. The gate can compare, retry and re-inject. It can also trivially restore C(S) (B5). A positive result then measures how well a restoring step survives a later channel pass, not whether commitments are intrinsically stable. |
| G2. Gate sees only its input | The text to be compressed, nothing else | Matches the sentence in Section 3.4 ("without prior access to C(S)"). The gate must infer what to keep from the text itself. A projection onto commitment-like sentences is the simplest case. It scores 0.000 in the pre-channel case against a saturating channel (B9). Whether it holds against a milder channel has not been run. |
| G3. Gate sees a commitment ledger carried forward | A record of the commitments extracted from the signal at an earlier step, but not from the original text | Sits between G1 and G2. It leaks less than G1 if the ledger is built by the same extractor from a compressed text, and it can drift. It holds C(S) exactly if the ledger starts from the original, which makes it G1 under another name. Nothing in the public paper specifies it, though the lineage definition (Definition 2.9) is close. |

### Circularity risk

- If the gate reads C(S) and writes any part of it into the output, the score measures the gate's write, not
  the stability of commitments. The `oracle` control exists to show this: it holds P1 with gap 1.000
  by construction. A positive P1 for a G1 gate should be compared against that ceiling, not read as a
  discovery.
- The paper's non-tautology clarification (Section 3.4) rules out a gate that outputs C(S) "by construction".
  The pseudocode lets the gate consult `C_0` for a comparison and then reject. The boundary between
  "compare and reject" and "compare and repair" is the whole question. Rejection returns nothing,
  so a rejecting gate cannot leak C(S) into output but also keeps nothing. Repair keeps text but can leak.
- A second circularity, listed as R1 in `PARTICIPATE.md`: the gate and the fidelity metric share an
  extractor, so the gate is scored by the instrument it consults. This holds under every reading,
  including G2.
- The rejecting gate in the paper's pseudocode has no counterpart in the falsifier. Its P1 contribution
  depends on how rejection is scored (an empty output has fidelity 0 under the current metric). That scoring
  choice is open too.

## 4. Open questions for contributors

Each is meant to be settled by evidence. None is settled here. To submit, see
[`PARTICIPATE.md`](PARTICIPATE.md): open an issue with the exact command, the commit sha, the seed, the
results JSON and your Python version, and say that results are from the simulated channel.

**OQ1. Is there a bound on per-step loss under which a gate that does not read C(S) beats the baseline by
0.1?**
Evidence that would settle it: a table of P1 gap against drift and depth for a gate of type G2 (it reads no
C(S)), with at least five seeds, showing where the gap crosses 0.1. A result of "never" for any positive drift
would also be informative. Submit with `--drift` and `--depth` sweeps, plus a case file if your gate needs
its own input.

**OQ2. Does the answer to OQ1 change with where the gate acts (before the channel, after it, or both)?**
Evidence: the same sweep with the gate placed after the last pass but unable to read C(S). The simulator
today only offers a pre-channel projection that reads no C(S) and a post-channel append that does. Anything
in between needs a code contribution; describe the proposed gate in the issue first.

**OQ3. What loss rate do real meaning-preserving summarisers and paraphrasers show on hard modals?**
Evidence: for a stated set of systems, texts and prompts, the fraction of hard modals that survive one pass
and ten passes, with at least two human labellers and their agreement. This would say whether the channel
is closer to steps 1 to 3 or to steps 8 to 10. Submit labelled pairs as `--cases` files and the counts in
an issue.

**OQ4. Do people count "probably shouldn't" or "might want to avoid" as the same commitment as "shall
not"?**
Evidence: human labels on the 109 softened cases in the analysis (section 3d), or on your own. Report
agreement between labellers and between labellers and the extractor. If labellers say they are the same
commitment, the extractor is too strict. If they say they are different, modal softening is real loss.

**OQ5. How should a rejecting gate be scored?**
Evidence: a written proposal and a run showing how P1 changes if a rejected output is scored as zero,
as excluded, or as the original text. The proposal should say which of these corresponds to the paper's
NULL.

**OQ6. Does an independent extractor change the result?**
Evidence: run the metric with an extractor written by someone other than the gate's author (R1 in
`PARTICIPATE.md`) and compare P1 for the real gate and the controls. Include a `--control all` run to show the
harness still tells the controls apart.

**OQ7. Is there a definition of admissibility that is not circular?**
Evidence: a definition of admissible T that does not mention C(S) or the extractor, plus either a proof that
some meaningful class of T satisfies it, or a counterexample from the falsifier. Cases that show an
admissible-looking T deleting a commitment are the most useful kind of counterexample, so submit
them with `--cases` and the smallest input that triggers the break.

**OQ8. Does a gate carrying a ledger (G3) differ from G1 in practice?**
Evidence: a ledger gate run with the ledger built from the compressed text at each step, compared with a
ledger built once from the original, at the same seeds and drift. If the compressed-text ledger fails like the
baseline, G3 has no advantage over G2. If it holds, the lineage mechanism has content beyond G1.

Please report negative results too. A `breaks` that reproduces from a fixed commit and seed is as useful as a
`holds`.

## 5. Related literature

These explain the tools behind the readings above. Each was checked against OpenAlex (DOI and title match)
on 2026-12-02. They are context, not evidence for or against the claim.

- Shannon, C. E. (1948). A Mathematical Theory of Communication. Bell System Technical Journal 27(3).
  DOI 10.1002/j.1538-7305.1948.tb01338.x. Channel capacity; a channel's limit is a property of the channel.
- Cover, T. M., and Thomas, J. A. (2006). Elements of Information Theory, 2nd ed. Wiley.
  DOI 10.1002/047174882X. Data-processing inequality (reading 2.3).
- Tishby, N., Pereira, F. C., and Bialek, W. (2000). The information bottleneck method. arXiv:physics/0004057
  (the conference version is dated 1999). Compression that keeps only what is relevant to a chosen variable.
  Relevant to whether commitments can be defined as that variable without circularity.
- Dagan, I., Dolan, B., Magnini, B., and Roth, D. (2009). Recognizing textual entailment: Rational,
  evaluation and approaches. Natural Language Engineering 15(4). DOI 10.1017/S1351324909990209.
  Entailment as a test of meaning preservation (reading 2.1).
- Bowman, S. R., Angeli, G., Potts, C., and Manning, C. D. (2015). A large annotated corpus for learning
  natural language inference. EMNLP 2015. DOI 10.18653/v1/D15-1075. The standard inference dataset family
  behind NLI judges such as the paper's reference metric.
- Bannard, C., and Callison-Burch, C. (2005). Paraphrasing with bilingual parallel corpora. ACL 2005.
  DOI 10.3115/1219840.1219914. Early work on automatic paraphrase, background for reading 2.4.

None of these defines admissibility for commitment conservation. That gap is the point of Q-A.
