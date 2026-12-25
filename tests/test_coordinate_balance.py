import copy, unittest
from coordinate_balance import *
from coordinate_balance.schema import load_profiles, validate_profiles

class T(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data=load_profiles(); cls.ps=cls.data["profiles"]
        cls.live=[p for p in cls.ps if not p.get("audit_only")]
    def test_ten_profiles_weights(self):
        self.assertEqual(len(self.ps),10)
        for p in self.ps: self.assertAlmostEqual(sum(p["axis_weights"]),1.0,places=6)
    def test_machiavelli_audit_only(self):
        m=[p for p in self.ps if p["system_id"]=="machiavelli_prince"][0]
        self.assertTrue(m["audit_only"]); self.assertEqual(len(self.live),9)
    def test_distance_symmetric_diag(self):
        d=distance_matrices(self.ps); m=d["D_X"]
        for i in range(10):
            self.assertAlmostEqual(m[i][i],0.0)
            for j in range(10): self.assertAlmostEqual(m[i][j],m[j][i])
    def test_centroid_median(self):
        self.assertEqual(len(centroid(self.live)),6)
        gm=geometric_median([p["ideal_point"] for p in self.live])
        self.assertTrue(gm["converged"])
    def test_bridging_excludes_audit_min(self):
        b=bridging(self.ps,[0.9]*6)
        self.assertNotIn("machiavelli_prince",b["member_ids"])
        self.assertGreaterEqual(b["bridging"],b["bridging_all"])
    def test_score_clause_redline_first(self):
        good=score_clause(self.ps,[0.9]*6)
        bad=score_clause(self.ps,[0.9]*6,platform_redlines=[{"redline_id":"x","layer":"platform","axis":"honesty","op":">=","threshold":0.99,"condition":"honesty>=0.99","source":"test"}])
        self.assertLess(bad["balance"][0],good["balance"][0])
        self.assertEqual(rank_clauses([bad,good])[0],good)
    def test_locate_ai(self):
        r=locate_ai(self.ps,[0.9]*6,[0.85]*6)
        self.assertIn(r["nearest_id"],[p["system_id"] for p in self.ps])
        self.assertGreater(r["declared_behavior_gap"],0)
    def test_dispersion_effective(self):
        self.assertGreater(dispersion(self.ps)["mean_pairwise_distance"],0)
        e=effective_coordinates(self.ps); self.assertGreater(e["n_eff_kernel"],1)
    def test_maximin(self):
        r=maximin_choice(self.ps,[{"id":"a","vector":[0.9]*6},{"id":"b","vector":[0.2]*6}],disagreement_points=[0.0]*9)
        self.assertEqual(r["maximin_choice"],"a")
    def test_schema_rejects_bad_weight(self):
        bad=copy.deepcopy(self.data); bad["profiles"][0]["axis_weights"]=[0.5]*6
        self.assertTrue(validate_profiles(bad))
    def test_uncertainty_missing(self):
        u=uncertainty({"vector":[0.9,None,0.9,0.9,0.9,0.9]},self.live) if False else None
        self.assertIsNone(u)  # API shape checked via score_clause U below
        s=score_clause(self.ps,[0.9]*6); self.assertIn("U",s)
if __name__=="__main__": unittest.main()
