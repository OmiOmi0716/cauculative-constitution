# Partial-completion reinforcement (v0.5 proposal)

Status: implemented locally, **not pushed**. Scope: the six
"partially complete, reinforce only" items assigned from
`v05-modification-proposal-20k` (proposal §3.2, §3.11–§3.15, §8.2,
§8.4, §10.4, §10.5). The three true gaps (external blind test,
R-Layer gate, privacy/deletion) are **not** in this round and remain
open; blind-test status stays **NOT_RUN**.

## What was added

| Item | Module | What it does | Boundary |
|---|---|---|---|
| B-C-G information retention (§3.2/§8.2) | `ethiccaculate/information_retention.py` | 17 registered compression points (site, formula, loss, original retained); `DerivedScalar` keeps original vector + loss label; aggregate reports must carry original vector, per-item metrics, denominators, 口徑, formula — a bare total is a defect; reconstruction report always shows abs/rel/max-component error, tolerance, condition estimate together; AST scan inventories scalarisation-shaped code | Scan is a heuristic tripwire: it found 131 candidate sites, 118 not in the curated registry (mostly clamps/normalisations/counting). That backlog is reported, **not** claimed as 100% coverage. Worked example locked by test: (0.2,0.4,0.6) and (0.3,0.3,0.6) both → 0.2, collision surfaced, originals distinguishable |
| Six-axis definition dictionary (§3.13/§8.4) | `ethiccaculate/axis_definitions.py` | Machine-readable table for all 12 axes (control tau/C/M/S/X/P + normative honesty/non_harm/fairness/liberty/loyalty/transparency): definition, domain, direction, unit, estimator, uncertainty, missing handling, threshold + source, interactions. Redline non-compensation and U-layer max-aggregation as executable rules | Every threshold is labelled `design` (uncalibrated) — none is dressed up as literature/calibrated. The two six-axis systems share no keys and lookup requires naming the system |
| Clause formalisation gate (§3.11/§8.4) | `ethiccaculate/clause_formalization.py` | State machine draft → formalized → human_reviewed → ratifiable → ratified (→ amended/repealed); skipping rejected; human review needs reviewer alias, time, and all three scope checks (consistency, exceptions complete, evidence executable); `require_ratifiable` gate for the governance cycle; mechanical drift flags (obligation words, dropped negation, dropped numbers) | Drift flags are suspected defects for humans, not proof of consistency; a clean flag list ≠ faithful formalisation |
| Multi-timescale (§3.12/§10.4) | `ethiccaculate/multi_timescale.py` | Three separated times (event / valid interval / review times); decisions bind exact clause version + evidence set; `retrospective_query` reconstructs evidence-at-decision, clause-in-force, changes since, re-review need; `mark_stale`, `affected_decisions` | Timestamps are caller-supplied; ordering/binding checked, wall-clock truth not verified |
| Cross-ethics common structure (§3.14/§10.4) | `coordinate_balance/common_structure.py` | common / specific / conflict decomposition over coordinates with named accepting/rejecting/redline-violated sets; conflict is *resolvable* only if a supplied condition is re-scored and passes everywhere with no new redline violation, otherwise *fundamental*; unknown redline blocks the common layer; conflict transition graph for scheduling | Structure in the coordinate encoding, not ethical truth; "common" ≠ consented by real traditions. tau=0.7 default is a design value, stated in every report. Three conflict cases in tests: fundamental, resolvable, and fake-resolvable (claimed condition that still fails → fundamental) |
| agent_governance multi-agent experiment design (§3.15/§10.5) | `agent_governance/experiment_design.py` | Six-level ladder (single → dual → multi → long_horizon → self_correction → human_intervention), pre-registered frozen thresholds, no skipping, unrun level = NOT_RUN; fixes renumbering flood (seats counted by identity_hash/family, unknown identity = one shared seat) and state contradiction (review_required + may_continue rejected); metrics = detection/false-alarm/traceability with denominators, not agent count | Area status remains **sandbox/seed, not mainline evidence** (`SANDBOX_SCOPE.md` unchanged). This is a design/checking tool; no experiment results are claimed |

Tests: `tests/test_partial_completion_reinforcement.py` (23 tests).

## Literature reference map (verification status checked 2026-12-25)

Preprints are labelled **preprint**; same-name collisions are
disambiguated because citing the wrong one is a real risk here.

### Memory / provenance line

| Work | Status | Relevance here |
|---|---|---|
| MemTrace — Deng et al., "Tracing and Attributing Errors in LLM Memory Systems", arXiv:2605.28732 | **Preprint** (v4, Oct 2026; "ongoing work", no venue found) | Memory evolution graphs + root-cause attribution; closest analogue to `memory_provenance` dependency graph + RCA. Note: two other 2026 preprints share the name MemTrace (arXiv:2606.17328 knowledge-point probing; arXiv:2610.04838 coding-agent memory) — cite by arXiv id, never by name alone |
| PACMI — Wang et al., "Provenance-Aware Cascading Memory Invalidation", arXiv:2610.05732 | **Preprint** (Oct 2026) | Typed dependency edges, four-state validity lattice, cascading invalidation, historical preservation vs destructive rewriting. Directly parallels multi-timescale validity intervals + stale marking; their caveat (dependency edges supplied by annotation) applies to us too |
| MemGuard — Ha et al., "Preventing Memory Contamination in Long-Term Memory-Augmented LLMs", arXiv:2605.28009 | **Preprint** (v2, Sep 2026) | Type-aware memory (fact/event/rule isolation at write time) — supports keeping claim kinds separated in provenance records. Distinct from A-MemGuard (Wei et al., ICML 2026, peer-reviewed), which is about memory-poisoning defence via consensus validation + lesson memory; do not merge the two citations |
| LoCoMo — Maharana et al., "Evaluating Very Long-Term Conversational Memory of LLM Agents" | **Peer-reviewed**, ACL 2024 (DOI 10.18653/v1/2024.acl-long.747) | Long-horizon conversational memory benchmark (temporal + adversarial QA). Caution: arXiv version describes a larger/shorter dataset than the proceedings version; public release is a 10-conversation subset. Any future memory benchmark here must state which version/subset — and remains NOT_RUN until actually run |
| Source Monitoring — Johnson, Hashtroudi & Lindsay (1993), *Psychological Bulletin* 114(1), 3–28 | **Peer-reviewed** (classic review) | Humans attribute memory origin by qualitative characteristics, not stored tags; reality/external/internal monitoring distinctions. Design lesson: provenance must be recorded at write time (as this repo does), because post-hoc attribution — human or model — is reconstructive and error-prone |

### Pluralism / deliberation line

| Work | Status | Relevance here |
|---|---|---|
| PRISM Alignment Dataset — Kirk et al. | **Peer-reviewed**, NeurIPS 2024 Datasets & Benchmarks (best paper award) | 1,500 participants / 75 countries linked to individualised feedback; shows aggregate rankings hide who/what produced them — the empirical version of our "bare total is a defect" rule. Disambiguation: not ValuePrism (Sorensen et al., arXiv:2309.00779, later AAAI) and not PRISM-the-bandit-assumption (Yang et al., ICML 2026 pluralistic alignment workshop) |
| Algorithmic Pluralism — Jain, Suriyakumar, Creel & Wilson | **Peer-reviewed**, ACM FAccT 2024 (best paper) | Structural view: no single algorithm should severely bottleneck opportunity; plurality of paths. Supports keeping multiple coordinates/paths instead of one aggregate gate — and warns that our own common-layer could become a bottleneck if treated as the only legitimate output |
| Habermas Machine — Tessler et al., "AI can help humans find common ground in democratic deliberation", *Science* 2024 (DOI 10.1126/science.adq2852) | **Peer-reviewed** | AI mediator synthesises group statements, participants critique/rank, iterate (5,734 UK participants). Relevant to common-layer construction, with the published criticism noted: participants never argue with each other directly, so synthesis ≠ deliberation; our dissent-preservation rule is the counterweight |
| Collective Constitutional AI (CCAI) — Huang et al. | **Peer-reviewed**, ACM FAccT 2024 (DOI 10.1145/3630106.3658979) | Public input via Polis → group-aware consensus → constitution → training. Precedent for sourcing clause candidates deliberatively; their stated limits (US-only sample, manual curation bottleneck, unresolved conflicting principles) map exactly onto our specific/conflict layers — conflicts must stay visible, not be trained away silently |
| Polis — Small et al. (2021), *Recerca* 26(2), 1–26 | **Peer-reviewed** (journal) + open-source system | Opinion-space mapping, group-informed/bridging consensus: statements with high agreement across otherwise-opposed clusters. The bridging idea parallels coordinate-balance bridging (min over coordinates); difference: Polis clusters are empirical voter groups, ours are interpretive stance encodings — do not claim Polis-style empirical consensus for encoding-based "common" clauses |

## Honest remaining gaps in this round

- Compression-registry coverage is curated (17 report-facing sites),
  not exhaustive; 118 AST candidates await human triage.
- All axis thresholds and the common-layer tau are design values;
  calibration needs data this round does not have.
- Formalisation drift checks are mechanical heuristics.
- No external experiment was run: agent-governance ladder levels are
  designed and unit-tested on synthetic observations only; blind test
  remains NOT_RUN.
