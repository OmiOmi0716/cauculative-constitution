import unittest

from ethiccaculate.prov_graph import (
    ProvGraph, ProvenanceAnnotation, apply_stale_to_memory_graph,
    prov_graph_from_memory_records,
)
from memory_provenance import MemoryGraph, MemoryRecord, SourceRegistry


def sample_graph():
    """votes -> tally activity -> statement; statement attributed to AI party."""
    g = ProvGraph()
    g.add_entity("votes", "raw votes")
    g.add_entity("statement", "joint statement")
    g.add_activity("tally", "tally and draft")
    g.add_agent("ai-1", role="party")
    g.add_agent("human-1", role="human-party")
    g.used("tally", "votes")
    g.was_generated_by("statement", "tally")
    g.was_derived_from("statement", "votes")
    g.was_attributed_to("statement", "ai-1")
    return g


class TestProvGraph(unittest.TestCase):
    def test_typed_nodes_and_relations(self):
        g = sample_graph()
        self.assertEqual(g.nodes["votes"].kind, "Entity")
        self.assertEqual(g.nodes["tally"].kind, "Activity")
        self.assertEqual(g.nodes["ai-1"].attributes["role"], "party")
        self.assertEqual(len(g.relations), 4)

    def test_type_mismatch_rejected(self):
        g = sample_graph()
        # wasAttributedTo must end at an Agent, not an Activity (PROV-O range).
        with self.assertRaises(TypeError):
            g.was_attributed_to("statement", "tally")
        with self.assertRaises(TypeError):
            g.used("votes", "statement")  # subject must be Activity
        with self.assertRaises(ValueError):
            g.add_relation("statement", "wasInventedBy", "ai-1")

    def test_unknown_and_duplicate_nodes_rejected(self):
        g = sample_graph()
        with self.assertRaises(KeyError):
            g.was_derived_from("statement", "ghost")
        with self.assertRaises(ValueError):
            g.add_entity("votes")
        with self.assertRaises(ValueError):
            g.add_node(type(g.nodes["votes"])("x", "Robot"))

    def test_ancestors_and_descendants(self):
        g = sample_graph()
        self.assertEqual(g.ancestors("statement"),
                         {"votes", "tally", "ai-1"})
        self.assertEqual(g.descendants("votes"), {"tally", "statement"})
        self.assertEqual(g.descendants("statement"), set())

    def test_retract_cascades_stale(self):
        g = sample_graph()
        out = g.retract("votes")
        self.assertEqual(out["stale"], ["statement", "tally"])
        self.assertEqual(g.nodes["votes"].status, "retracted")
        self.assertEqual(g.nodes["statement"].status, "stale")
        self.assertIn("does not prove", out["boundary"])

    def test_semiring_alternative_spares_downstream(self):
        # conclusion how = a*b + c : retracting a leaves c-only derivation.
        g = ProvGraph()
        for nid in ("a", "b", "c", "conclusion"):
            g.add_entity(nid)
        for src in ("a", "b", "c"):
            g.was_derived_from("conclusion", src)
        g.annotate("conclusion", ProvenanceAnnotation(
            where={"support_rate": "votes.csv:r12:c3"}, how="a*b + c"))
        self.assertEqual(g.nodes["conclusion"].annotation.why,
                         frozenset({"a", "b", "c"}))
        out = g.retract("a")
        self.assertEqual(out["stale"], [])
        self.assertEqual(out["spared"], ["conclusion"])
        out = g.retract("c")  # now both derivations are broken
        self.assertEqual(out["stale"], ["conclusion"])

    def test_annotation_validation_and_semiring_ops(self):
        with self.assertRaises(ValueError):  # why != how variables
            ProvenanceAnnotation(why=frozenset({"a"}), how="a*b")
        with self.assertRaises(ValueError):  # no negation in provenance poly
            ProvenanceAnnotation(how="a + -b")
        left = ProvenanceAnnotation(how="a*b", where={"x": "t1:c1"})
        right = ProvenanceAnnotation(how="c")
        alt = left.semiring_add(right)
        self.assertTrue(alt.still_supported({"a"}))
        self.assertFalse(alt.still_supported({"a", "c"}))
        joint = left.semiring_mul(right)
        self.assertFalse(joint.still_supported({"c"}))
        self.assertEqual(alt.where["x"], "t1:c1")

    def test_cycle_detection(self):
        g = ProvGraph()
        g.add_entity("e1")
        g.add_entity("e2")
        g.was_derived_from("e1", "e2")
        self.assertFalse(g.has_cycle())
        g.was_derived_from("e2", "e1")
        self.assertTrue(g.has_cycle())
        cycles = g.find_cycles()
        self.assertEqual(cycles[0][0], cycles[0][-1])
        out = g.retract("e1")  # cyclic downstream: all stale, cycle reported
        self.assertEqual(out["stale"], ["e2"])
        self.assertTrue(out["cycles"])

    def test_validate_reports_broken_chains(self):
        g = sample_graph()
        g.add_entity("orphan")  # no origin, no agent
        report = g.validate()
        self.assertEqual(report["entities_without_origin"], ["orphan", "votes"])
        self.assertIn("orphan", report["entities_without_agent"])
        self.assertLess(report["completeness"], 1.0)
        self.assertEqual(report["cycles"], [])

    def test_prov_json_subset_shape_and_roundtrip(self):
        g = sample_graph()
        g.annotate("statement", ProvenanceAnnotation(
            where={"support_rate": "votes.csv:r12:c3"}, how="votes"))
        data = g.to_prov_json()
        self.assertIn("subset", data["_subset_notice"])
        self.assertIn("no W3C conformance", data["_subset_notice"])
        self.assertEqual(set(data["entity"]), {"votes", "statement"})
        gen = next(iter(data["wasGeneratedBy"].values()))
        self.assertEqual(gen, {"prov:entity": "statement",
                               "prov:activity": "tally"})
        self.assertEqual(data["entity"]["statement"]["cc:how"], "votes")
        back = ProvGraph.from_prov_json(data)
        self.assertEqual(set(back.nodes), set(g.nodes))
        self.assertEqual(set(back.relations), set(g.relations))
        self.assertEqual(back.nodes["ai-1"].attributes["role"], "party")
        self.assertEqual(
            back.nodes["statement"].annotation.where["support_rate"],
            "votes.csv:r12:c3")

    def test_bridge_from_memory_records(self):
        reg = SourceRegistry()
        src = reg.register("axuan", "user", 0.0, "root claim")
        records = [
            MemoryRecord("m1", "root claim", src.source_id, 0.0, v="VALID"),
            MemoryRecord("m2", "derived", src.source_id, 1.0,
                         p=("m1", "ghost"), v="VALID"),
        ]
        g = prov_graph_from_memory_records(records, reg)
        self.assertEqual(g.nodes["m2"].kind, "Entity")
        self.assertEqual(g.nodes["ghost"].status, "unknown")  # visible break
        self.assertIn("agent:axuan", g.nodes)
        self.assertTrue(g.ancestors("m2") >= {"m1", "ghost"})
        self.assertEqual(g.nodes["m2"].annotation.how, "m1*ghost")
        self.assertEqual(
            g.nodes["m1"].attributes["confidence_uncalibrated"], 0.5)

    def test_bridge_stale_back_to_memory_graph(self):
        reg = SourceRegistry()
        src = reg.register("axuan", "user", 0.0, "root")
        mg = MemoryGraph()
        mg.add(MemoryRecord("m1", "root", src.source_id, 0.0, v="VALID"))
        mg.add(MemoryRecord("m2", "derived", src.source_id, 1.0,
                            p=("m1",), v="VALID"))
        g = prov_graph_from_memory_records(mg.records.values(), reg)
        out = g.retract("m1")
        changed = apply_stale_to_memory_graph(out, mg)
        self.assertIn("m2", changed)
        self.assertEqual(mg.records["m2"].v, "STALE")
        self.assertEqual(mg.records["m1"].v, "VALID")  # root untouched here


if __name__ == "__main__":
    unittest.main()
