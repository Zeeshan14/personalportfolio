from concurrent.futures import ThreadPoolExecutor
import json
import unittest

from simulator import Simulator, SOURCE, replay


class TestSimulator(unittest.TestCase):
    def setUp(self):
        self.book = json.loads((SOURCE / "casebook.json").read_text(encoding="utf-8"))
        self.api = Simulator(self.book)

    def test_replay(self):
        events = replay(self.book)["events"]
        self.assertEqual(len(events), 8)
        for event, case in zip(events, self.book["cases"]):
            self.assertEqual(event["issues"], case["issues"])
            self.assertEqual(event["status"], case["state"])
            self.assertEqual(event["after"], case["available_after"])
        self.assertEqual([e["after"] for e in events[-3:]], [0, 20, 0])

    def test_recompute(self):
        case = self.book["cases"][0]
        case.update(state="simulated_draft", issues=[])
        result = Simulator(self.book).request("1", "park", case["case_id"])
        self.assertEqual(result["issues"], ["QUANTITY"])
        self.assertIn("partial-delivery:L6", result["evidence"])

    def test_retry_after_release(self):
        first = self.api.request("1", "park", "matched")
        release = self.api.request("2", "release", "1")
        self.assertEqual(self.api.request("1", "park", "matched"), first)
        self.assertEqual(self.api.request("2", "release", "1"), release)
        self.assertEqual(self.api.snapshot()["available"], 20)
        self.assertEqual(len(self.api.snapshot()["events"]), 2)

    def test_key_conflict(self):
        self.api.request("1", "park", "matched")
        with self.assertRaises(ValueError):
            self.api.request("1", "park", "overlapping-claim")
        self.assertEqual(self.api.snapshot()["active"], ["1"])

    def test_competing_claims(self):
        with ThreadPoolExecutor(2) as pool:
            events = list(pool.map(lambda c: self.api.request(c, "park", c),
                                   ["matched", "overlapping-claim"]))
        self.assertCountEqual([e["status"] for e in events], ["held", "simulated_draft"])
        self.assertEqual(self.api.snapshot()["available"], 0)

    def test_parallel_retry(self):
        with ThreadPoolExecutor(4) as pool:
            list(pool.map(lambda _: self.api.request("1", "park", "matched"), range(20)))
        self.assertEqual(len(self.api.snapshot()["events"]), 1)
        duplicate = self.api.request("2", "park", "matched")
        self.assertEqual(duplicate["issues"], ["DUPLICATE"])

    def test_invalid_release(self):
        with self.assertRaises(ValueError):
            self.api.request("1", "release", "missing")
        self.assertEqual(self.api.snapshot()["events"], [])

    def test_schema(self):
        self.book["synthetic"] = False
        with self.assertRaises(ValueError):
            Simulator(self.book)


if __name__ == "__main__":
    unittest.main()
