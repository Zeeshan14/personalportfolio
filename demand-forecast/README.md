# Demand planning for BOLT

If the last 20 units on purchase order P10 arrive late, how much extra stock might the buyer need? Download the raw [dashboard](dashboard.html), open it offline and choose **Delay delivery**. The proposed quantity changes from 59 to 79. Use **Reset** to restore the original assumptions.

## Run locally

From the repository root with Python 3.10 or later, use the standard library for the forecast and tests.

```sh
python3 demand-forecast/forecast.py
python3 demand-forecast/forecast.py --inbound 0
python3 demand-forecast/forecast.py --html > planner.html
python3 demand-forecast/test_forecast.py -v
```

The browser checks additionally require Playwright and Chrome or Chromium. Run `python3 demand-forecast/browser_check.py` from the repository root.

## Evaluation

The [fictional monthly series](consumption.csv) covers 60 months from January 2022 to December 2026. Each forecast in the last 12 months uses only observations available before that month. The window expands after each observation. These are twelve one-month predictions, not a single year-ahead forecast.

| Method | Mean absolute error (units) | Weighted absolute percentage error |
| --- | ---: | ---: |
| Same month last year | 7.00 | 6.64% |
| Same month plus drift | 4.08 | 3.87% |

Drift is the median of the last 12 year-over-year changes. Predictions round to whole units and cannot fall below zero. WAPE divides the sum of absolute errors by total consumption. It is undefined at zero total volume. The adjusted method missed April by 17 units and performed worse that month than the seasonal baseline. This small, hand-built series illustrates a method and cannot establish real-world performance.

## Replenishment

January 2027 uses the full history. Last January's 100 units plus a drift of 5 give a forecast of 105. Add a 12-unit buffer and subtract 38 units assumed on hand and 20 assumed arrivals. The [ERP simulator](../erp-simulator/simulator.py) returns a read-only proposal for 59 units, floored at zero for surplus scenarios.

The order quantity of 100 less 80 received caps possible arrivals at 20. Physical stock and the buffer are scenario inputs. The simulator's invoice balance measures billing eligibility and never feeds the demand model. Changing an invoice reservation leaves this forecast unchanged.

The dashboard runs the same quantity calculation locally. It sends no requests and cannot place an order. Lead-time uncertainty, stockouts, minimum lots and multiple items are outside the example.
