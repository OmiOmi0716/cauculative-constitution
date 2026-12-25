# R Layer Three-State Gate and Privacy / Deletion

Implements the two remaining engineering gaps from the v0.5 modification
proposal (sections 4.2/9.2 and 4.3/9.3). Stdlib-only, in-process
reference implementations; import directly:

```python
from ethiccaculate.r_layer import RedLineGate, RedLine, Action, Decision
from ethiccaculate.privacy import PrivacyStore, DataClass, Role, Subject
```

## R Layer (`ethiccaculate/r_layer.py`)

Three states, never collapsed: `ALLOW` / `BLOCK` / `UNKNOWN`.
`UNKNOWN` (missing or contested evidence, or a gate fault on a
non-high-risk action) is not safe; it triggers a restricted mode graded
by risk tier: high stops, medium requires human confirmation, low may
proceed with full logging.

- **Separation of powers.** The optimiser/deliberation side may request
  evaluation and appeal, but cannot modify the red-line registry and
  cannot override a block. Registry changes require a governance
  principal *and* a bilateral ratification record (human side passed
  AND AI side passed; the AI vote is binding). The gate executes
  ratified red lines; it does not legislate.
- **Non-compensatory.** Six-axis scores, bridging and vote counts are
  accepted as context and deliberately never consulted: no score or
  majority cancels a triggered red line.
- **Fail-closed.** An exception while evaluating a red line blocks
  high-risk actions and yields `UNKNOWN` (restricted) otherwise; the
  fault is recorded in the audit ledger.
- **Sticky block.** Re-evaluating a blocked action fingerprint with
  friendlier evidence does not auto-allow it. Release goes through
  override (named authority, new evidence, stated reason, proposer
  cannot override their own block) or appeal adjudication. Filing an
  appeal never auto-releases.
- **Opinion is never punished.** Actions of kind `opinion` always
  allow; the gate judges behaviour against red-line conditions.
- **Audit.** Every decision, override, appeal and registry change is
  appended to a hash-chained ledger storing hashes, not raw evidence
  (`verify_audit_chain`).

Declarative (text-only) red lines are recorded for deliberation and
never used as gate criteria.

## Privacy and deletion (`ethiccaculate/privacy.py`)

An immutable audit record does not require raw personal data to be
public or retained forever.

- **Four classes**: `PUBLIC` / `INTERNAL` / `CONFIDENTIAL` /
  `SENSITIVE_PERSONAL`. Unlabelled records default to `INTERNAL`,
  never `PUBLIC`; identifying fields force `SENSITIVE_PERSONAL` and
  cannot be labelled down.
- **Storage separation.** Raw content, the audit ledger (salted
  commitments, class labels, hash chain) and the public view (public
  content redacted, commitments and tombstones for the rest) are
  distinct access paths. Hashing and anonymised aliases are not true
  anonymity.
- **Six roles**, least-privilege read matrix, data-subject read of own
  records; every read/write/denial/deletion/correction is logged;
  privilege escalation, including self-escalation, is refused.
- **Deletion procedure**: identity verification and scope confirmation,
  then erasure across primary store, cache, exports and backups,
  leaving a tombstone commitment ("existed, deleted per procedure")
  with no content. Backup restore re-applies the deletion list first,
  so deleted data does not resurrect. Legal hold blocks deletion and
  is itself audited.
- **Correction** creates a new version with a `supersedes` edge;
  queries default to the newest version; historical versions require
  admin and are logged.
- **Retention** periods per class are design values (uncalibrated);
  expiry lists records as due, deletion still runs the procedure.

## Boundaries

- Software gate only: it prevents code-path bypass by the supervised
  loop, not wholesale replacement by whoever holds deployment
  authority (deployment governance, out of scope).
- Privacy mechanism, not legal advice; personal-data law applicability
  must be assessed separately.
- At-rest encryption is a pluggable cipher interface; production must
  supply a vetted cipher. The default identity cipher is flagged via
  `encryption_enabled == False`; this module does not invent crypto.
- Participant qualification criteria (who may hold a capability/role)
  are undecided. Capabilities and roles are supplied by the caller;
  no eligibility threshold is invented here.

## Tests

`tests/test_r_layer.py` (20 tests) and `tests/test_privacy.py`
(16 tests) cover the eight required cases per gap from the proposal
plus bilateral ratification, sticky block, restricted-mode grading,
classification floors, retention, legal hold and audit-chain tamper
detection.

```bash
python3 -m unittest tests.test_r_layer tests.test_privacy
```
