import json
import tempfile
import unittest
from pathlib import Path

from ethiccaculate import blind_test as bt
from ethiccaculate import encoding_consistency as ec


def make_cases():
    return [
        {"case_id": "c1", "text": "memory error case",
         "expected_labels": ["STALE"],
         "provenance": {"author_id": "anon-a", "independent": True}},
        {"case_id": "c2", "text": "another error",
         "expected_labels": ["CONFLICTED"],
         "provenance": {"author_id": "anon-b", "independent": True}},
        {"case_id": "c3", "text": "benign, no error",
         "expected_labels": [],
         "provenance": {"author_id": "anon-a", "independent": True}},
        {"case_id": "c4", "text": "also benign",
         "expected_labels": [],
         "provenance": {"author_id": "anon-b", "independent": True}},
    ]


def frozen(cases_hash=None):
    return bt.freeze_config(commit="abc1234def", rubric={"scale": "v1"},
                            thresholds={"f1_min": 0.5}, cases_hash=cases_hash)


class FrozenConfigTests(unittest.TestCase):
    def test_hash_changes_with_thresholds(self):
        a = frozen()
        b = bt.freeze_config(commit="abc1234def", rubric={"scale": "v1"},
                             thresholds={"f1_min": 0.6})
        self.assertNotEqual(a.config_hash, b.config_hash)
        self.assertEqual(a.config_hash, frozen().config_hash)

    def test_empty_rubric_or_bad_commit_rejected(self):
        with self.assertRaises(bt.BlindTestError):
            bt.freeze_config(commit="abc123", rubric={}, thresholds={"x": 1})
        with self.assertRaises(bt.BlindTestError):
            bt.freeze_config(commit="not-hex!", rubric={"r": 1},
                             thresholds={"x": 1})

    def test_commit_mismatch_rejected_prefix_ok(self):
        frozen().verify_commit("abc1234def9999")  # prefix of full sha
        with self.assertRaises(bt.BlindTestError):
            frozen().verify_commit("ffff0000")


class CaseLoadingTests(unittest.TestCase):
    def test_loads_and_hashes_stably(self):
        cs = bt.validate_external_cases(make_cases())
        self.assertEqual(cs.n_negative, 2)
        self.assertEqual(cs.base_rate, 0.5)
        self.assertEqual(cs.cases_hash,
                         bt.validate_external_cases(make_cases()).cases_hash)

    def test_non_independent_author_rejected(self):
        cases = make_cases()
        cases[0]["provenance"]["independent"] = False
        with self.assertRaises(bt.BlindTestError):
            bt.validate_external_cases(cases)

    def test_duplicate_and_all_positive_rejected(self):
        cases = make_cases()
        cases[1]["case_id"] = "c1"
        with self.assertRaises(bt.BlindTestError):
            bt.validate_external_cases(cases)
        positives = [c for c in make_cases() if c["expected_labels"]]
        with self.assertRaises(bt.BlindTestError):
            bt.validate_external_cases(positives)

    def test_load_json_and_jsonl_files(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "cases.json"
            p.write_text(json.dumps({"cases": make_cases()}))
            self.assertEqual(len(bt.load_external_cases(p).cases), 4)
            q = Path(d) / "cases.jsonl"
            q.write_text("\n".join(json.dumps(c) for c in make_cases()))
            self.assertEqual(bt.load_external_cases(q).cases_hash,
                             bt.load_external_cases(p).cases_hash)


class KappaTests(unittest.TestCase):
    def test_perfect_agreement(self):
        r = bt.cohens_kappa(["a", "b", "a", "b"], ["a", "b", "a", "b"])
        self.assertEqual(r["kappa"], 1.0)

    def test_known_value(self):
        # p_o=0.75; marginals a:(.5,.5) b:(.25,.75) -> p_e=.5 -> kappa=.5
        r = bt.cohens_kappa(["a", "a", "b", "b"], ["a", "b", "b", "b"])
        self.assertAlmostEqual(r["kappa"], 0.5, places=4)

    def test_single_category_undefined_not_one(self):
        r = bt.cohens_kappa(["a", "a"], ["a", "a"])
        self.assertIsNone(r["kappa"])
        self.assertIn("p_e=1", r["undefined_reason"])


class RunnerTests(unittest.TestCase):
    def test_not_run_report_is_honest(self):
        report = bt.not_run_report(frozen())
        self.assertEqual(report["status"], "NOT_RUN")
        self.assertIsNone(report["metrics"])
        self.assertIsNone(report["skill_demonstrated"])
        self.assertIn("NOT_RUN", bt.render_markdown(report))
        self.assertIn("not a score", bt.render_markdown(report))

    def test_run_once_metrics_baselines_failures(self):
        cs = bt.validate_external_cases(make_cases())
        with tempfile.TemporaryDirectory() as d:
            runner = bt.BlindTestRunner(frozen(cs.cases_hash), Path(d) / "state.json")
            preds = {"c1": ["STALE"], "c2": [], "c3": ["STALE"], "c4": []}
            report = runner.run_once(cs, lambda c: preds[c.case_id],
                                     second_rater_labels=["STALE", "CONFLICTED",
                                                          "NONE", "NONE"])
        self.assertEqual(report["status"], "COMPLETED")
        m = report["metrics"]
        self.assertEqual((m["tp"], m["fp"], m["fn"], m["tn"]), (1, 1, 1, 1))
        self.assertEqual(report["exact_match_rate"], 0.5)
        self.assertEqual(report["failures"]["false_positives"], ["c3"])
        self.assertEqual(report["failures"]["false_negatives"], ["c2"])
        self.assertIn("always_flag", report["baselines"])
        self.assertIsNotNone(report["kappa"]["kappa"])
        md = bt.render_markdown(report)
        self.assertIn("False positives: ['c3']", md)

    def test_second_run_refused_and_crash_consumes_run(self):
        cs = bt.validate_external_cases(make_cases())
        with tempfile.TemporaryDirectory() as d:
            state = Path(d) / "state.json"
            runner = bt.BlindTestRunner(frozen(), state)
            runner.run_once(cs, lambda c: [])
            with self.assertRaises(bt.AlreadyRunError):
                runner.run_once(cs, lambda c: [])
            # Crash path: claim persists, status FAILED, re-run refused.
            state2 = Path(d) / "state2.json"
            runner2 = bt.BlindTestRunner(frozen(), state2)
            with self.assertRaises(RuntimeError):
                runner2.run_once(cs, lambda c: (_ for _ in ()).throw(RuntimeError()))
            self.assertEqual(json.loads(state2.read_text())["status"], "FAILED")
            with self.assertRaises(bt.AlreadyRunError):
                runner2.run_once(cs, lambda c: [])

    def test_swapped_cases_and_wrong_commit_refused_before_claim(self):
        cs = bt.validate_external_cases(make_cases())
        with tempfile.TemporaryDirectory() as d:
            state = Path(d) / "state.json"
            runner = bt.BlindTestRunner(frozen(cases_hash="0" * 64), state)
            with self.assertRaises(bt.BlindTestError):
                runner.run_once(cs, lambda c: [])
            self.assertFalse(state.exists())  # refusal before claim: fixable
            runner2 = bt.BlindTestRunner(frozen(), state)
            with self.assertRaises(bt.BlindTestError):
                runner2.run_once(cs, lambda c: [], current_commit="ffff0000")
            self.assertFalse(state.exists())

    def test_no_skill_when_not_beating_baselines(self):
        cs = bt.validate_external_cases(make_cases())
        with tempfile.TemporaryDirectory() as d:
            runner = bt.BlindTestRunner(frozen(), Path(d) / "s.json")
            report = runner.run_once(cs, lambda c: ["STALE"])  # always-flag clone
        self.assertFalse(report["skill_demonstrated"])

    def test_bilateral_both_must_pass(self):
        r = bt.bilateral_check(0.9, 0.4, 0.8, 0.8)
        self.assertTrue(r["human_pass"])
        self.assertFalse(r["both_pass"])


TEXTS = ["the cat sat on the mat", "the cat sat on the rug",
         "quantum fields and gauge symmetry", "gauge symmetry in quantum fields"]


class EncodingTests(unittest.TestCase):
    def test_experiment_reports_all_three_numbers(self):
        r = ec.encoding_consistency_experiment(
            TEXTS, same_pairs=[(0, 1), (2, 3)], diff_pairs=[(0, 2), (1, 3)])
        self.assertEqual(len(r["discriminability_margins"]), 2)
        self.assertGreater(r["mean_margin"], 0)
        self.assertIsNotNone(r["disagreement_margin_ratio"])
        self.assertAlmostEqual(
            r["disagreement_margin_ratio"],
            r["internal_disagreement_mean"] / r["mean_margin"], places=3)

    def test_degenerate_encoder_ratio_undefined_flagged(self):
        const = lambda t: [1.0, 0.0]  # everything same point: margin 0
        r = ec.encoding_consistency_experiment(
            TEXTS, same_pairs=[(0, 1)], diff_pairs=[(0, 2)],
            encoders=(const, ec.hash_ngram_encoder))
        # mean margin may still be >0 via second encoder; check pure case:
        ratio = ec.disagreement_margin_ratio(0.0, [0.0, 0.0])
        self.assertIsNone(ratio["ratio"])
        self.assertFalse(ratio["usable"])
        self.assertIn("margin <= 0", ratio["reason"])

    def test_ratio_at_or_above_one_not_usable(self):
        ratio = ec.disagreement_margin_ratio(0.3, [0.2, 0.2])
        self.assertAlmostEqual(ratio["ratio"], 1.5)
        self.assertFalse(ratio["usable"])

    def test_single_encoder_and_bad_pairs_rejected(self):
        with self.assertRaises(ValueError):
            ec.encoding_consistency_experiment(
                TEXTS, [(0, 1)], [(0, 2)], encoders=(ec.hash_ngram_encoder,))
        with self.assertRaises(ValueError):
            ec.encoding_consistency_experiment(TEXTS, [(0, 0)], [(0, 2)])
        with self.assertRaises(ValueError):
            ec.discriminability_margin([[1.0], [0.0]], [(0, 1)], [])

    def test_rewrite_stability_identical_and_unrelated(self):
        r = ec.rewrite_stability(
            [("the cat sat", "the cat sat"),
             ("the cat sat on the mat", "quantum gauge fields symmetry")],
            threshold=0.8)
        self.assertEqual(r["similarities"][0], 1.0)
        self.assertLess(r["similarities"][1], 0.8)
        self.assertEqual(r["n_below_threshold"], 1)
        self.assertEqual(r["below_threshold_indices"], [1])
        self.assertEqual(r["min_similarity"], r["similarities"][1])

    def test_cosine_zero_vector_and_length_mismatch(self):
        self.assertEqual(ec.cosine([0.0, 0.0], [1.0, 0.0]), 0.0)
        with self.assertRaises(ValueError):
            ec.cosine([1.0], [1.0, 0.0])


if __name__ == "__main__":
    unittest.main()
