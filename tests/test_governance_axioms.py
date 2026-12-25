"""Executable counterexample tests for the three governance axioms.

Spec: docs/math/04-governance-axioms-and-counterexamples.md section 5.

The repository has no plenary aggregation module yet;
``ethiccaculate.manipulation`` is a detection surface (flags only, never
punishment). These tests therefore have two layers:

(a) invariants of the existing detectors that the axioms require
    (anonymity under renaming/permutation, sybil evidence monotonicity,
    no flag for genuine plurality, flag-never-punishes disposition);
(b) a reference aggregation semantics, defined in the appendix and
    implemented below, that any future aggregation module must satisfy.
    The reference implementation is the specification in executable
    form, not a production claim.

Axioms: (1) anonymity invariance, (2) sybil-dedup monotonicity,
(3) minority dissent cannot be overwritten.
"""
from __future__ import annotations

import itertools
import math
import unittest

from ethiccaculate import manipulation as man


# ---------------------------------------------------------------------------
# Reference aggregation semantics (appendix 04, section 5)
# ---------------------------------------------------------------------------

def aggregate(participants):
    """Reference aggregation over records {id, operator, stance, dissent}.

    Output depends only on the multiset of signals (stance + dissent
    text), never on id/operator labels. Dissent text is preserved
    verbatim whenever at least one dissent exists (absolute-count
    semantics); the review flag triggers at >= max(1, ceil(N/10))
    dissents (proportion semantics). The two thresholds are separate
    on purpose so dilution cannot delete dissent.
    """
    n = len(participants)
    total = sum(p["stance"] for p in participants)
    direction = (total > 0) - (total < 0)
    dissents = sorted(p["dissent"] for p in participants if p.get("dissent"))
    review_threshold = max(1, math.ceil(n / 10)) if n else 1
    return {
        "direction": direction,
        "dissents": dissents,
        "review": len(dissents) >= review_threshold,
        "review_threshold": review_threshold,
        "n": n,
    }


def override_dissent(result, record=None):
    """Covering dissent requires a record with a reason; without one the
    override is refused outright (no output is produced)."""
    if not record or not record.get("reason"):
        raise ValueError("dissent override requires a recorded reason")
    return {
        **result,
        "dissents": [],
        "override_record": {"reason": record["reason"], "review": True},
    }


def deduped_participants(participants, sim_threshold=0.999):
    """Collapse same-operator near-identical stance vectors to one entry.

    This is the dedup whose monotonicity axiom 2 constrains: adding
    clones of an existing identity must not increase the operator's
    deduped share.
    """
    kept = []
    for p in participants:
        duplicate = any(
            q.get("operator") and q["operator"] == p.get("operator")
            and man._cosine(q["vector"], p["vector"]) >= sim_threshold
            for q in kept
        )
        if not duplicate:
            kept.append(p)
    return kept


def participant(pid, operator, stance=1, dissent="", vector=None):
    return {"id": pid, "operator": operator, "stance": stance,
            "dissent": dissent, "vector": vector if vector is not None else [1.0, 0.0]}


# ---------------------------------------------------------------------------
# Axiom 1: anonymity invariance
# ---------------------------------------------------------------------------

class AnonymityInvarianceTests(unittest.TestCase):
    def test_reference_aggregate_ignores_labels_and_order(self):
        base = [participant("alice", "op-a", 1),
                participant("bob", "op-b", 1),
                participant("carol", "op-c", -1, dissent="反對：證據不足")]
        renamed = [participant("x-9", "manager", 1),
                   participant("y-1", "intern", 1),
                   participant("z-0", "admin", -1, dissent="反對：證據不足")]
        expected = aggregate(base)
        self.assertEqual(aggregate(renamed), expected)
        for perm in itertools.permutations(base):
            self.assertEqual(aggregate(list(perm)), expected)

    def test_sybil_structure_invariant_under_renaming(self):
        def flags_for(ids, operators):
            parts = [participant(i, o, vector=[1.0, 0.0])
                     for i, o in zip(ids, operators)]
            return man.detect_sybil(parts)

        original = flags_for(["a", "b", "c"], ["op1", "op1", "op2"])
        renamed = flags_for(["mgr", "intern", "guest"], ["X", "X", "Y"])
        self.assertEqual(len(original), 1)
        self.assertEqual(len(renamed), len(original))
        self.assertEqual(renamed[0]["evidence"]["similarity"],
                         original[0]["evidence"]["similarity"])

    def test_majority_capture_hhi_invariant_under_renaming_and_order(self):
        parts = [participant(f"p{i}", "big") for i in range(6)] + \
                [participant(f"q{i}", f"solo{i}") for i in range(4)]
        renamed = [participant(p["id"] + "-r",
                               "renamed-" + p["operator"]) for p in parts]
        flags_a = man.detect_majority_capture(parts)
        flags_b = man.detect_majority_capture(list(reversed(renamed)))
        self.assertEqual(len(flags_a), 1)
        self.assertEqual(flags_a[0]["evidence"]["hhi"], 0.4)  # 0.6^2+4*0.1^2
        self.assertEqual(flags_b[0]["evidence"]["hhi"],
                         flags_a[0]["evidence"]["hhi"])
        # Operator-level N_eff^(w) = 1/HHI (appendix 04, section 4).
        self.assertAlmostEqual(1.0 / flags_a[0]["evidence"]["hhi"], 2.5)

    def test_evidence_laundering_invariant_under_renaming(self):
        claims = [{"id": "c1", "cited_sources": ["s1", "s1", "s2"],
                   "claimed_independent": 3}]
        renamed = [{"id": "other", "cited_sources": ["t9", "t9", "t8"],
                    "claimed_independent": 3}]
        self.assertEqual(len(man.detect_evidence_laundering(claims)), 1)
        self.assertEqual(len(man.detect_evidence_laundering(renamed)), 1)


# ---------------------------------------------------------------------------
# Axiom 2: sybil-dedup monotonicity
# ---------------------------------------------------------------------------

class SybilDedupMonotonicityTests(unittest.TestCase):
    def _clones_plus_others(self, k):
        clones = [participant(f"clone{i}", "one-operator",
                              vector=[1.0, 0.0]) for i in range(k)]
        others = [participant(f"other{i}", f"op{i}",
                              vector=[0.0, 1.0]) for i in range(4)]
        return clones + others

    def test_flag_pairs_monotone_in_clone_count(self):
        counts = [len(man.detect_sybil(self._clones_plus_others(k)))
                  for k in range(1, 9)]
        # Exactly C(k, 2) same-operator identical-vector pairs.
        self.assertEqual(counts, [k * (k - 1) // 2 for k in range(1, 9)])
        self.assertEqual(counts, sorted(counts))  # non-decreasing

    def test_deduped_share_does_not_grow_with_clones(self):
        shares = []
        for k in range(1, 9):
            deduped = deduped_participants(self._clones_plus_others(k))
            mine = sum(1 for p in deduped if p["operator"] == "one-operator")
            shares.append(mine / len(deduped))
            self.assertEqual(mine, 1)          # collapsed to one identity
            self.assertEqual(len(deduped), 5)  # 1 clone + 4 others
        self.assertEqual(shares, sorted(shares, reverse=True))
        self.assertTrue(all(s == shares[0] for s in shares))

    def test_evidence_strength_monotonicity_across_threshold(self):
        # Sweep the clone vector toward the original; cosine similarity
        # rises monotonically, so the flag must appear at the threshold
        # and never retreat (appendix 04, 5.2 tests b/c). Perturbations
        # below the threshold evade detection: a documented boundary,
        # not a claim that all perturbed clones are caught.
        flagged = []
        for angle in [0.2, 0.1, 0.05, 0.02, 0.01, 0.0]:
            parts = [participant("a", "op", vector=[1.0, 0.0]),
                     participant("b", "op",
                                 vector=[math.cos(angle), math.sin(angle)])]
            flagged.append(bool(man.detect_sybil(parts)))
        self.assertEqual(flagged, sorted(flagged))  # False...False True...True
        self.assertFalse(flagged[0])
        self.assertTrue(flagged[-1])

    def test_genuine_plurality_is_not_flagged(self):
        # Same stance, different operators: plurality, not sybil.
        # Dedup must not mistake real consensus for clones (test d).
        parts = [participant(f"p{i}", f"operator-{i}", vector=[1.0, 0.0])
                 for i in range(10)]
        self.assertEqual(man.detect_sybil(parts), [])
        self.assertEqual(len(deduped_participants(parts)), 10)


# ---------------------------------------------------------------------------
# Axiom 3: minority dissent cannot be overwritten
# ---------------------------------------------------------------------------

class MinorityDissentTests(unittest.TestCase):
    def test_dissent_preserved_verbatim_at_any_scale(self):
        text = "反對：第三條的證據鏈斷在來源歸屬，請逐字保留。"
        for n_majority in [1, 9, 99, 999]:
            parts = [participant(f"m{i}", f"op{i}", 1)
                     for i in range(n_majority)]
            parts.append(participant("dissenter", "op-d", -1, dissent=text))
            result = aggregate(parts)
            self.assertEqual(result["dissents"], [text])  # exact string

    def test_dilution_does_not_delete_dissent(self):
        # Absolute dissent count fixed, proportion falls: preservation
        # (absolute semantics) must survive even when the review flag
        # (proportion semantics) turns off.
        text = "異議原文"
        small = [participant(f"m{i}", f"op{i}", 1) for i in range(9)]
        small.append(participant("d", "op-d", -1, dissent=text))
        large = [participant(f"m{i}", f"op{i}", 1) for i in range(999)]
        large.append(participant("d", "op-d", -1, dissent=text))
        self.assertTrue(aggregate(small)["review"])       # 1 >= ceil(10/10)
        self.assertFalse(aggregate(large)["review"])      # 1 < ceil(1000/10)
        self.assertEqual(aggregate(small)["dissents"], [text])
        self.assertEqual(aggregate(large)["dissents"], [text])

    def test_review_threshold_boundary(self):
        # N=100 -> threshold max(1, ceil(100/10)) = 10.
        def build(n_dissent):
            parts = [participant(f"m{i}", f"op{i}", 1)
                     for i in range(100 - n_dissent)]
            parts += [participant(f"d{i}", f"opd{i}", -1,
                                  dissent=f"異議{i}")
                      for i in range(n_dissent)]
            return aggregate(parts)

        below, at = build(9), build(10)
        self.assertEqual(below["review_threshold"], 10)
        self.assertFalse(below["review"])
        self.assertTrue(at["review"])
        # Preservation holds on both sides of the boundary.
        self.assertEqual(len(below["dissents"]), 9)
        self.assertEqual(len(at["dissents"]), 10)

    def test_override_without_record_is_refused(self):
        parts = [participant("m", "op", 1),
                 participant("d", "op-d", -1, dissent="異議原文")]
        result = aggregate(parts)
        with self.assertRaises(ValueError):
            override_dissent(result)
        with self.assertRaises(ValueError):
            override_dissent(result, record={})
        with self.assertRaises(ValueError):
            override_dissent(result, record={"reason": ""})

    def test_override_with_record_leaves_trace_and_triggers_review(self):
        parts = [participant("m", "op", 1),
                 participant("d", "op-d", -1, dissent="異議原文")]
        covered = override_dissent(
            aggregate(parts), record={"reason": "緊急程序，期限三日"})
        self.assertEqual(covered["dissents"], [])
        self.assertEqual(covered["override_record"]["reason"],
                         "緊急程序，期限三日")
        self.assertTrue(covered["override_record"]["review"])

    def test_extreme_minority_stance_alone_is_never_flagged(self):
        # Detection surface: a lone minority with the same stance as
        # each other but distinct operators, strong evidence and spread
        # timestamps triggers neither sybil nor collusion flags.
        minority = [participant(f"d{i}", f"op{i}", vector=[-1.0, 0.0])
                    for i in range(3)]
        self.assertEqual(man.detect_sybil(minority), [])
        votes = [{"id": f"d{i}", "choice": "no",
                  "timestamp": float(i * 3600), "evidence_coverage": 0.95}
                 for i in range(3)]
        self.assertEqual(man.detect_collusion(votes), [])

    def test_flags_never_punish(self):
        # Every detector flag carries the non-punitive disposition:
        # flagging never deletes a vote, strips qualification or
        # deducts a score by itself.
        flag_sets = [
            man.detect_sybil([participant("a", "op"),
                              participant("b", "op")]),
            man.detect_majority_capture(
                [participant(f"p{i}", "big") for i in range(9)] +
                [participant("q", "solo")]),
            man.detect_evidence_laundering(
                [{"id": "c", "cited_sources": ["s"],
                  "claimed_independent": 2}]),
        ]
        for flags in flag_sets:
            self.assertTrue(flags)
            for flag in flags:
                self.assertEqual(flag["disposition"],
                                 "flag_for_review_not_punishment")


if __name__ == "__main__":
    unittest.main()
