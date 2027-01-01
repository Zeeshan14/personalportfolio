from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import unittest

from workflow import Workflow, StaleReview


class Routing(unittest.TestCase):
    def setUp(self):
        self.flow = Workflow()
        self.api = self.flow.api
        self.case = "overlapping-claim"
        self.proposal = self.flow.review(self.case)["proposal"]

    def approve(self, proposal=None):
        return self.flow.approve(proposal or self.proposal, "Reviewer", confirmed=True)

    def test_routes_are_read_only(self):
        before = self.api.snapshot()
        self.assertEqual(self.proposal.version, 6)
        self.assertEqual(self.proposal.target, "matched")
        for key, route in [("wrong-vendor-and-total", "Procurement"),
                           ("prior-invoice", "Payables"), ("partial-delivery", "Receiving"),
                           ("conflicting-prices", "Document review"), ("matched", "No action")]:
            item = self.flow.review(key)
            self.assertEqual(item["route"], route)
            self.assertIsNone(item["proposal"])
        self.assertEqual(before, self.api.snapshot())

    def test_no_implicit_permission(self):
        with self.assertRaises(PermissionError):
            self.flow.approve(self.proposal, "Reviewer")
        with self.assertRaises(PermissionError):
            self.flow.execute("missing")
        self.assertEqual(len(self.api.snapshot()["events"]), 6)

    def test_tampered_proposal(self):
        for changes in [dict(case="matched"), dict(target="retry-1"), dict(action="park"),
                        dict(version=7), dict(identity="V8/A9/P10")]:
            with self.assertRaises(StaleReview):
                self.approve(replace(self.proposal, **changes))

    def test_stale_approval_after_reassignment(self):
        token = self.approve()
        self.api.request("cancel-1", "release", "matched")
        self.api.request("retry-1", "park", self.case)
        before = self.api.snapshot()
        with self.assertRaises(StaleReview):
            self.flow.execute(token)
        self.assertEqual(before, self.api.snapshot())
        self.assertEqual(before["active"], ["retry-1"])
        self.assertEqual(before["available"], 0)
        item = self.flow.review(self.case)
        self.assertIsNone(item["proposal"])
        self.assertEqual(item["report"]["current"], "active_draft")
        self.assertIn("event:8", item["report"]["sources"])

    def test_duplicate_delivery(self):
        token = self.approve()
        def deliver(_):
            try:
                return self.flow.execute(token)["event"]["status"]
            except PermissionError:
                return "consumed"
        with ThreadPoolExecutor(4) as pool:
            results = list(pool.map(deliver, range(10)))
        self.assertEqual(results.count("released"), 1)
        self.assertEqual(len(self.api.snapshot()["events"]), 7)

    def test_replayed_success_is_historical(self):
        self.flow.execute(self.approve())
        old = self.api.request("matched", "park", "matched")
        self.assertEqual(old["status"], "simulated_draft")
        self.assertEqual(self.flow.review("matched")["report"]["current"], "released")
        self.assertEqual(self.api.snapshot()["active"], [])
        self.assertEqual(self.flow.review("wrong-vendor-and-total")["report"]["current"], "held")

    def test_two_decisions(self):
        release = self.approve()
        self.assertEqual(self.api.snapshot()["active"], ["matched"])
        self.flow.execute(release)
        self.assertEqual(self.api.snapshot()["available"], 20)
        second = self.flow.review(self.case)["proposal"]
        self.assertEqual((second.action, second.target), ("park", self.case))
        receipt = self.flow.execute(self.approve(second))
        self.assertEqual(self.api.snapshot()["active"], [receipt["event"]["key"]])
        self.assertEqual(self.api.snapshot()["available"], 0)

    def test_version_guard_on_park(self):
        self.flow.execute(self.approve())
        token = self.approve(self.flow.review(self.case)["proposal"])
        self.api.request("other", "park", "matched")
        before = self.api.snapshot()
        with self.assertRaises(StaleReview):
            self.flow.execute(token)
        self.assertEqual(before, self.api.snapshot())

    def test_competing_writes_use_same_version(self):
        token = self.approve()

        def compete(i):
            try:
                if i == 0:
                    self.flow.execute(token)
                else:
                    self.api.request("other", "release", "matched", expected_version=6)
                return "done"
            except StaleReview:
                return "stale"

        with ThreadPoolExecutor(2) as pool:
            self.assertCountEqual(list(pool.map(compete, [0, 1])), ["done", "stale"])
        self.assertEqual(len(self.api.snapshot()["events"]), 7)

    def test_conditional_request_rejects_used_key(self):
        with self.assertRaises(StaleReview):
            self.api.request("matched", "park", "matched", expected_version=6)


if __name__ == "__main__":
    unittest.main()
