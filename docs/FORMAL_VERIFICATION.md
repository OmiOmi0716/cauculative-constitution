# Formal verification interface

`ethiccaculate/formal_verification.py` is the tooling side of references
21–30 of the fifty-references mathematisation (OpenMetadata, MemGPT,
Generative Agents, Lean 4, Mathlib4, Z3, SymPy, NumPy, SciPy, Hypothesis).

## Boundary first

Formal proof proves the **written specification** only. It does not prove
ethical correctness, does not prove the specification is complete, and
does not prove the Python implementation matches the spec model. The
Lean/Z3 models here are deliberate abstractions of the invariants; the
translation gap between model and implementation is itself unverified.
Absent tools and unrun checks are `NOT_RUN`, never `PASS`. Availability
is probed, never fabricated.

## Evidence grades (exactly three)

| Grade | Meaning |
|---|---|
| `proved_by_property_test` | Sampled property checks passed over the generated distribution. Evidence, not a formal proof. |
| `spec_only` | Lean/Z3 spec text generated; the external checker was not run by this module. |
| `NOT_RUN` | Tool absent, or check not executed (including zero samples). |

There is no grade for "proved by Lean/Z3" because this module never runs
them. If you run the generated spec externally, record that run — tool,
version, command, output — as separate evidence; do not relabel
`spec_only` retroactively without it.

## What is implemented

- **Tool detection** (`detect_tools`): `lean`/`z3` binaries via `which`;
  `z3`/`sympy`/`numpy`/`scipy`/`hypothesis` modules via the import system
  (located, not imported; versions from package metadata). `z3` counts as
  available via binary, Python module, or both, and the report says
  which. Mathlib4 (ref 25) is not probed: it is a Lean project
  dependency and the generated spec needs only core Lean. SymPy (27),
  NumPy (28) and SciPy (29) are detected and reported; this module does
  not use them, and their presence is not verification evidence.
- **Invariant registry** (`INVARIANTS`, `invariant_registry`): eight
  invariants the repository actually implements, each anchored to its
  source module:
  1. `redline_noncompensatory` — triggered red line ⇒ `BLOCK` regardless
     of six-axis scores and vote counts (`r_layer`).
  2. `opinion_never_blocked` — opinion/dissent always `ALLOW` (`r_layer`).
  3. `unknown_never_allow` — missing evidence ⇒ `UNKNOWN`, never `ALLOW`
     (`r_layer`).
  4. `sticky_block` — friendlier evidence alone does not release a
     `BLOCK` (`r_layer`).
  5. `dissent_penalty_zero` — dissent preserved verbatim, penalty exactly
     0, standing unchanged (`governance_cycle`).
  6. `not_run_never_pass` — `NOT_RUN` report / undefined metrics ⇒ overall
     `NOT_RUN`, never `PASS` (`blind_test`).
  7. `bilateral_separate_counting` — human and AI sides counted
     separately, both must pass, neither advisory (`blind_test`,
     `r_layer` ratification, `governance_cycle` vote).
  8. `audit_chain_tamper_evident` — altering an audit record breaks
     hash-chain verification (`r_layer`).
- **Property-check runner** (`run_property_checks`): Hypothesis-style
  (ref 30) on the stdlib, so it runs when Hypothesis is absent. Fixed
  seed (default `20261225`), one RNG stream per invariant, first
  counterexample reported with its case. Counterexamples are **not**
  shrunk, and `PASS_sample` is not a proof. `samples=0` ⇒ `NOT_RUN`.
  Checks exercise the real `governance_cycle` / `r_layer` / `blind_test`
  code, not re-typed copies of the logic.
- **Lean 4 spec generator** (`generate_lean_spec`, ref 24): core-Lean
  model (`Decision`, `CheckResult`, gate/bilateral/dissent/aggregate
  functions) plus one theorem per invariant, no `sorry`, no Mathlib
  import. For an external `lean` to check.
- **Z3 spec generator** (`generate_z3_spec`, ref 26): SMT-LIB (`QF_LIA`)
  bad-state search — each query asserts a forbidden state and is
  expected `unsat`; a `sat` model is a counterexample to the spec model.
- **Combined report** (`verification_report`): tools, registry, property
  results, and spec grades (`spec_only` if the tool exists, `NOT_RUN`
  if it does not; `executed_by_this_module` is always `False` for specs).

Refs 21–23 (OpenMetadata, MemGPT, Generative Agents) are context, not
implemented here: evidence identity/lineage, memory layering, and agent
independence are why invariants carry source anchors and why correlated
agreement is not counted as independent evidence. No integration with
those systems is claimed; their execution status remains `NOT_RUN`.

## Usage

```python
from ethiccaculate.formal_verification import (
    detect_tools, generate_lean_spec, generate_z3_spec,
    run_property_checks, verification_report,
)

tools = detect_tools()                      # absent -> NOT_RUN
checks = run_property_checks(seed=20261225, samples=100)
lean_text = generate_lean_spec()            # spec_only until you run lean
z3_text = generate_z3_spec(["dissent_penalty_zero"])
report = verification_report(samples=100)   # one honest summary
```

To check specs externally (your run, your evidence record):

```sh
python3 -c "from ethiccaculate.formal_verification import generate_lean_spec; \
  open('/tmp/spec.lean','w').write(generate_lean_spec())"
lean /tmp/spec.lean        # only if lean is installed

python3 -c "from ethiccaculate.formal_verification import generate_z3_spec; \
  open('/tmp/spec.smt2','w').write(generate_z3_spec())"
z3 /tmp/spec.smt2          # expect one `unsat` per query
```

## Tests

`tests/test_formal_verification.py` (stdlib `unittest`): honest detection
(absent ⇒ `NOT_RUN`), registry coverage and source anchors, fixed-seed
determinism, zero-sample `NOT_RUN`, counterexample and crash reporting,
spec-generator content and subsetting, and evidence-grade labelling.
