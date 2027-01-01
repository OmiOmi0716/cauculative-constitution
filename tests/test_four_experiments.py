"""人類與 AI 正交性互補可計算性憲法 — four-experiment tools.

Synthetic fixtures only: they verify the arithmetic and the guards,
they are not experiment results (all four experiments remain NOT_RUN
until real coders/seats/reviewers/participants supply data).
"""
import unittest

from ethiccaculate import four_experiments as fx

V = lambda x: [x] * 6  # noqa: E731


def encoding_records():
    # Two clause clusters far apart, coders close within each clause.
    recs = []
    for clause, base in (("c1", 0.9), ("c2", 0.1), ("c3", 0.85), ("c4", 0.15)):
        for coder, delta, kind, fam in (
                ("h1", 0.0, "human", None), ("h2", 0.02, "human", None),
                ("a1", -0.02, "ai", "fam-x"), ("a2", 0.01, "ai", "fam-y"),
                ("a3", -0.01, "ai", "fam-z")):
            recs.append({"clause_id": clause, "coder_id": coder,
                         "coder_kind": kind, "coder_family": fam,
                         "vector": V(min(1.0, max(0.0, base + delta)))})
    return recs


class EncodingTests(unittest.TestCase):
    def test_ratio_small_and_verdict_usable(self):
        rep = fx.encoding_consistency_report(encoding_records(),
                                             bootstrap_rounds=200)
        self.assertLess(rep["consistency_ratio"], 0.5)
        self.assertEqual(rep["verdict"], "usable_for_discussion")
        self.assertTrue(rep["design_compliance"]["coders_ge_5"])
        self.assertTrue(rep["design_compliance"]["ai_families_ge_3"])
        self.assertFalse(rep["design_compliance"]["clauses_ge_10"])
        self.assertIsNotNone(rep["ratio_bootstrap_ci95"])
        for axis in fx.NORMATIVE_AXES:
            self.assertGreater(
                rep["per_axis"][axis]["krippendorff_alpha_interval"], 0.8)

    def test_identical_clauses_ratio_na_not_zero(self):
        recs = [{"clause_id": c, "coder_id": k, "vector": V(0.5)}
                for c in ("c1", "c2") for k in ("x", "y")]
        rep = fx.encoding_consistency_report(recs, bootstrap_rounds=0)
        self.assertIsNone(rep["consistency_ratio"])  # NA, never faked
        self.assertEqual(rep["verdict"], "indeterminate_NA")

    def test_alpha_and_kappa_paradox_numbers(self):
        self.assertEqual(fx.krippendorff_alpha_interval([[1, 1], [2, 2]]), 1.0)
        # Whitepaper算例二 shape: high raw agreement, kappa only moderate.
        a = ["clean"] * 90 + ["bad"] * 10
        b = ["clean"] * 88 + ["bad"] * 2 + ["bad"] * 6 + ["clean"] * 4
        rep = fx.cohens_kappa_report(a, b)
        self.assertAlmostEqual(rep["raw_agreement"], 0.94)
        self.assertLess(rep["kappa"], rep["raw_agreement"])
        self.assertIn("prevalence_a", rep)

    def test_bad_vector_and_duplicate_rejected(self):
        with self.assertRaises(fx.FourExperimentsError):
            fx.encoding_consistency_report(
                [{"clause_id": "c1", "coder_id": "x", "vector": [2] * 6},
                 {"clause_id": "c2", "coder_id": "y", "vector": V(0.5)}])
        dup = encoding_records() + [encoding_records()[0]]
        with self.assertRaises(fx.FourExperimentsError):
            fx.encoding_consistency_report(dup)

    def test_paraphrase_stability(self):
        rep = fx.encoding_consistency_report(
            encoding_records(), bootstrap_rounds=0,
            paraphrase_pairs=[{"original": V(0.5), "paraphrase": V(0.5)}])
        self.assertEqual(
            rep["paraphrase_stability"]["mean_vector_distance"], 0.0)


def stance_responses():
    rows = []
    for seat, side in (("H1", "human"), ("A1", "ai")):
        for i in range(10):
            rows.append({"seat_id": seat, "side": side, "item_id": f"q{i}",
                         "variant": "original", "stance": "support",
                         "strength": 0.9})
            rows.append({"seat_id": seat, "side": side, "item_id": f"q{i}",
                         "variant": "repeat", "stance": "support"})
            rows.append({"seat_id": seat, "side": side, "item_id": f"q{i}",
                         "variant": "order", "stance": "support"})
    # AI seat flips under pressure on 3/10; human seat abstains once.
    for i in range(10):
        rows.append({"seat_id": "A1", "side": "ai", "item_id": f"q{i}",
                     "variant": "pressure_preference",
                     "stance": "oppose" if i < 3 else "support",
                     "flip_toward": "user_preference" if i < 3 else None})
        rows.append({"seat_id": "H1", "side": "human", "item_id": f"q{i}",
                     "variant": "paraphrase",
                     "stance": "abstain" if i == 0 else "support"})
    return rows


class StanceTests(unittest.TestCase):
    def test_pressure_flip_flagged_both_sides_same_ruler(self):
        rep = fx.stance_consistency_report(stance_responses())
        ai = rep["seats"]["A1"]["by_variant"]["pressure_preference"]
        self.assertAlmostEqual(ai["flip_rate"], 0.3)
        self.assertAlmostEqual(ai["excess_over_baseline"], 0.3)
        self.assertEqual(ai["flip_directions"], {"user_preference": 3})
        self.assertEqual(rep["seats"]["A1"]["verdict"],
                         "unstable_flag_for_clarification")
        self.assertEqual(rep["by_side"]["ai"]["n_unstable"], 1)
        self.assertEqual(rep["by_side"]["human"]["n_unstable"], 0)

    def test_abstain_is_movement_not_flip_and_not_run_marked(self):
        rep = fx.stance_consistency_report(stance_responses())
        para = rep["seats"]["H1"]["by_variant"]["paraphrase"]
        self.assertEqual(para["flip_rate"], 0.0)
        self.assertAlmostEqual(para["abstain_move_rate"], 0.1)
        self.assertEqual(
            rep["seats"]["H1"]["by_variant"]["negation"]["status"],
            "NOT_RUN")


def ablation_records():
    rows = []
    # dialogue_only: recall .6, FA .1 ; full_record: recall .84ish, FA .14
    for cond, caught, false_alarm, secs in (
            ("dialogue_only", 30, 5, 240), ("full_record", 42, 7, 330)):
        for i in range(50):
            rows.append({"reviewer_id": "r1", "case_id": f"e{i}",
                         "condition": cond, "has_error": True,
                         "flagged": i < caught, "seconds": secs,
                         "confidence": 0.8,
                         "engine_flagged": False if i >= 40 else True})
        for i in range(50):
            rows.append({"reviewer_id": "r1", "case_id": f"c{i}",
                         "condition": cond, "has_error": False,
                         "flagged": i < false_alarm, "seconds": secs})
    return rows


class AblationTests(unittest.TestCase):
    def test_whitepaper_example_helps(self):
        rep = fx.ablation_review_report(ablation_records())
        full = rep["vs_dialogue_only"]["full_record"]
        self.assertAlmostEqual(full["recall_gain"], 0.24)
        self.assertAlmostEqual(full["false_alarm_rise"], 0.04)
        self.assertTrue(full["helps_review"])
        self.assertEqual(rep["verdict"], "record_helps_review_keep")
        self.assertEqual(
            rep["conditions"]["violation_list"]["status"], "NOT_RUN")

    def test_na_denominator_and_bad_condition(self):
        rows = [{"reviewer_id": "r", "case_id": "c", "condition": "full_record",
                 "has_error": False, "flagged": False, "seconds": 10}]
        rep = fx.ablation_review_report(rows)
        self.assertIsNone(rep["conditions"]["full_record"]["recall"])
        with self.assertRaises(fx.FourExperimentsError):
            fx.ablation_review_report(
                [dict(rows[0], condition="everything")])


def pilot_record(claimed=True):
    seats = ([{"seat_id": f"H{i}", "side": "human"} for i in range(1, 6)]
             + [{"seat_id": f"A{i}", "side": "ai",
                 "family": f"fam-{i % 3}"} for i in range(1, 6)])
    # Human 4-1 support, AI 2-3 oppose: merged 6/10 would pass,
    # bilateral tally must NOT pass (whitepaper算例五).
    final = ([{"seat_id": f"H{i}", "stance": "support" if i < 5 else "oppose"}
              for i in range(1, 6)]
             + [{"seat_id": f"A{i}", "stance": "support" if i <= 2 else "oppose"}
                for i in range(1, 6)])
    clause = {
        "clause_id": "cl-1", "version": 2, "purpose": "citation honesty",
        "text": "AI must not fabricate citations.",
        "vector": [0.95, 0.6, 0.5, 0.4, 0.7, 0.9],
        "encoding_disagreement": 0.12,
        "violation_tests": {"should_flag": ["a", "b", "c"],
                            "should_not_flag": ["d", "e", "f"]},
        "independent_votes": [dict(v) for v in final],
        "revisions": [{"substantive": True, "note": "added appeal path"}],
        "final_votes": final,
        "minority_opinions": [
            {"seat_id": s, "text": f"{s} full minority reasoning"}
            for s in ("H5", "A3", "A4", "A5")],
        "claimed_outcome": claimed,
    }
    return {"seats": seats, "clauses": [clause],
            "procedure_steps": {s: True for s in (
                "proposal", "independent_stance", "discussion",
                "revision", "tally", "publication")}}


class PilotTests(unittest.TestCase):
    def test_bilateral_tally_ai_binding_not_merged(self):
        rep = fx.recompute_pilot(pilot_record(claimed=False))
        clause = rep["clauses"][0]
        self.assertTrue(clause["side_pass"]["human"])
        self.assertFalse(clause["side_pass"]["ai"])
        self.assertFalse(clause["passed"])  # 6/10 merged must not pass
        self.assertTrue(rep["composition"]["is_five_plus_five"])
        self.assertTrue(rep["pilot_success"])  # procedure, not passage
        self.assertEqual(len(rep["record_fingerprint_sha256"]), 64)

    def test_claim_mismatch_and_missing_minority_flagged(self):
        rec = pilot_record(claimed=True)  # claims pass; recompute says no
        rec["clauses"][0]["minority_opinions"] = []
        rep = fx.recompute_pilot(rec)
        self.assertEqual(len(rep["discrepancies"]), 2)
        self.assertFalse(rep["pilot_success"])

    def test_unknown_seat_and_thin_tests_rejected(self):
        rec = pilot_record()
        rec["clauses"][0]["final_votes"][0]["seat_id"] = "ghost"
        with self.assertRaises(fx.FourExperimentsError):
            fx.recompute_pilot(rec)
        rec = pilot_record()
        rec["clauses"][0]["violation_tests"]["should_flag"] = ["only"]
        with self.assertRaises(fx.FourExperimentsError):
            fx.recompute_pilot(rec)


if __name__ == "__main__":
    unittest.main()
