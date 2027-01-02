import io
import json
import unittest

from forecast import HERE, SOURCE, Simulator, evaluate, metrics, predict, read_series, report


class ForecastTests(unittest.TestCase):
    def setUp(self):
        self.api = Simulator(json.loads((SOURCE / "casebook.json").read_text()))
        self.data = (HERE / "consumption.csv").read_text()

    def test_rolling_origin(self):
        dates, values = read_series(io.StringIO(self.data), "BOLT")
        expected = evaluate(dates, values)
        for j in range(12):
            changed = values.copy()
            changed[len(values)-12+j:] = [999] * (12-j)
            row = evaluate(dates, changed)[j]
            for k in ("baseline", "adjusted"):
                self.assertEqual(row[k], expected[j][k])

    def test_known_growth(self):
        self.assertEqual(predict([10]*12 + [13]*12), (13, 16))
        self.assertEqual(predict([100]*12 + [5]*12), (5, 0))

    def test_metrics(self):
        rows = [{"actual": 2, "pred": 1}, {"actual": 8, "pred": 10}]
        self.assertEqual(metrics(rows, "pred"), {"mae": 1.5, "wape": 30})
        self.assertIsNone(metrics([{"actual": 0, "pred": 1}], "pred")["wape"])

    def test_input(self):
        for old, new in [("2022-02", "2022-01"), ("BOLT", "OTHER"), (",74", ",-1")]:
            with self.assertRaises(ValueError):
                read_series(io.StringIO(self.data.replace(old, new, 1)), "BOLT")

    def test_planning_inputs(self):
        for args in [("OTHER", 10, 0, 0, 0), ("BOLT", 10, 0, 0, 21),
                     ("BOLT", 10, -1, 0, 0), ("BOLT", 10, 0, 0.5, 0)]:
            with self.assertRaises(ValueError):
                self.api.preview_replenishment(*args)

    def test_scenarios(self):
        r = report(self.api, io.StringIO(self.data))
        self.assertEqual(r["horizon"], "2027-01")
        self.assertEqual(r["plan"]["forecast"], 105)
        self.assertEqual(r["plan"]["proposed"], 59)
        self.assertEqual(report(self.api, io.StringIO(self.data), inbound=0)["plan"]["proposed"], 79)
        self.assertEqual(report(self.api, io.StringIO(self.data), on_hand=180)["plan"]["proposed"], 0)

    def test_billing_is_independent(self):
        before = report(self.api, io.StringIO(self.data))
        self.api.request("a", "park", "matched")
        state = self.api.snapshot()
        self.assertEqual(state["available"], 0)
        self.assertEqual(report(self.api, io.StringIO(self.data)), before)
        self.assertEqual(self.api.snapshot(), state)


if __name__ == "__main__":
    unittest.main()
