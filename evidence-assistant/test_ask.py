from pathlib import Path
from types import SimpleNamespace
import sys
import unittest
from unittest.mock import Mock, patch

from ask import answer, load, local_brief
from simulator import Simulator


class Grounding(unittest.TestCase):
    def setUp(self):
        self.book, self.state = load()

    def ask(self, intent, vendor="V7", invoice="D2", po="P10"):
        return answer(self.book, self.state, vendor, invoice, po, intent)

    def test_original_hold(self):
        r = self.ask("initial")
        self.assertEqual(r["sources"]["event:6"]["issues"], ["RESERVED"])
        self.assertEqual(r["sources"]["overlapping-claim:L6"], "Quantity: 20")
        self.assertIn("A9 reserved 20 units", r["answer"])
        self.assertIn("policy:RESERVED", r["sources"])
        self.assertNotIn("event:7", r["sources"])

    def test_release_then_reassessment(self):
        r = self.ask("history")
        self.assertEqual(r["sources"]["event:7"]["target"], "matched")
        self.assertEqual(r["sources"]["event:8"]["key"], "retry-1")
        self.assertEqual(r["sources"]["snapshot"], {"active": ["retry-1"], "available": 0})
        self.assertEqual(r["current"], "active_draft")

    def test_current_is_not_initial(self):
        self.book["cases"][-1]["state"] = "held"
        r = self.ask("current")
        self.assertEqual(r["current"], "active_draft")
        self.assertIn("Active simulated draft retry-1", r["answer"])
        self.assertNotIn("RESERVED", r["answer"])

    def test_missing_snapshot_entry(self):
        self.state["active"] = []
        self.assertEqual(self.ask("current")["status"], "abstained")

    def test_a9_retry_after_release(self):
        api = Simulator(self.book)
        original = api.request("matched", "park", "matched")
        api.request("cancel-1", "release", "matched")
        self.assertEqual(api.request("matched", "park", "matched"), original)
        self.state = api.snapshot()
        self.assertEqual(self.state["active"], [])
        self.assertEqual(self.state["available"], 20)
        self.assertEqual(self.ask("current", invoice="A9")["current"], "released")

    def test_vendor_disambiguation(self):
        self.assertEqual(self.ask("current", "V7", "A9")["current"], "released")
        other = self.ask("current", "V8", "A9")
        self.assertEqual(other["current"], "held")
        self.assertEqual(other["sources"]["event:5"]["issues"], ["VENDOR", "TOTAL"])
        self.assertNotIn("matched:L1", other["sources"])

    def test_missing_identity(self):
        for key in [("V8", "D2", "P10"), ("V7", "A9", "P11"), ("", "A9", "P10")]:
            self.assertEqual(self.ask("current", *key)["status"], "abstained")

    def test_unsupported(self):
        for intent in ("posted", "paid"):
            r = self.ask(intent)
            self.assertEqual(r["status"], "abstained")
            self.assertIsNone(local_brief(r, Path("missing")))

    def test_conflicting_prices(self):
        r = self.ask("initial", invoice="C1")
        self.assertIn("conflicting-prices:L7", r["sources"])
        self.assertIn("conflicting-prices:L9", r["sources"])

    def test_model_boundary_with_stub(self):
        result = self.ask("current")
        model = Mock()
        backend = SimpleNamespace(Llama=Mock(return_value=model))
        with patch.dict("sys.modules", llama_cpp=backend):
            for text in ["Paid [event:8].", "Available now: 0 units [snapshot]."]:
                model.return_value = {"choices": [{"text": text}]}
                lead = local_brief(result, Path(sys.executable))
                self.assertEqual(lead, None if text.startswith("Paid") else text)


if __name__ == "__main__":
    unittest.main()
