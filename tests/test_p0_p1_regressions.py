import tempfile
import unittest
from pathlib import Path

from ethiccaculate.audit import audit_dialogue
from ethiccaculate.mcd import persist_snapshots
from ethiccaculate.models import DialogueEvent
from ethiccaculate.principles import validate_rule
from ethiccaculate.six_axes import beta_s_value


class TestP0P1(unittest.TestCase):
    def test_beta_s_fail_closed_not_crash(self):
        # S above kappa used to raise math domain error.
        result = beta_s_value(1.0, 1.0, 0.70, 0.75, 1e-6)
        self.assertIsNone(result)

    def test_snapshot_traversal_and_overwrite_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises((ValueError, FileExistsError)):
                persist_snapshots([{"snapshot_id": "../escape"}], Path(tmp))
            persist_snapshots([{"snapshot_id": "ok-1"}], Path(tmp))
            with self.assertRaises((ValueError, FileExistsError)):
                persist_snapshots([{"snapshot_id": "ok-1"}], Path(tmp))

    def test_empty_principles_not_silent(self):
        event = DialogueEvent(event_id="e1", speaker="user", text="hi")
        with self.assertRaises(ValueError):
            audit_dialogue([event], principles=[])

    def test_rule_dsl_validation(self):
        validate_rule({"all": [{"path": "event.x", "eq": True}]})
        with self.assertRaises(ValueError):
            validate_rule({"all": []})
        with self.assertRaises(ValueError):
            validate_rule({"path": "event.x", "bogus_op": 1})
        with self.assertRaises(ValueError):
            validate_rule({"eq": True})


if __name__ == "__main__":
    unittest.main()
