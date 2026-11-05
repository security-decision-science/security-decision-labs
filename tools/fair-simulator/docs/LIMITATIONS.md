# FAIR Risk Quantification Tool – Scope & Limitations

A learning and exploration tool for FAIR practitioners: transparent, but not a governed production risk engine. Using it for decisions needs governance, model risk management and calibration to your environment.

## 1. Scope

The analyst still does:
- **Scenario scoping:** adverse outcome, asset, threat community, path.
- **Deriving inputs** from telemetry (logs, scans, phishing data); there is no integration with CMDB, SIEM, BAS or ticketing.
- **Control modelling:** mapping a control or project to changes in TEF, susceptibility or loss magnitude.
- **Decisions:** outputs are inputs to a decision, not recommendations.

## 2. Calibration and Input Data

- **Not calibrated to any environment.** Every input is the analyst's; check modelled frequencies and magnitudes against your own experience, and use the IRIS benchmarks as anchors, not ground truth.
- **Public loss data is incomplete:** under-reported, left-censored (below deductibles and reporting thresholds) and right-truncated (capped at policy limits). The engine makes no adjustment; correcting for it is part of choosing the inputs.

## 3. Time Horizons

Over a horizon of *h* years, expected loss events and mean loss scale with *h*; percentiles do not (a 2-year P90 is not twice the 1-year P90). This assumes a stationary profile: the same threat activity, susceptibility, loss per event and controls throughout. For horizons with planned control changes, model "before" and "after" as separate scenarios.

## 4. Secondary Loss

One SLEF gates all three secondary forms (fines and judgments, competitive advantage, reputation) together. The model can't give each form its own probability (e.g. 10% chance of a fine, 30% of a lawsuit) or correlate them.

## 5. Rare Scenarios

Years without loss come straight from the simulated counts (with a loss-event rate λ, a share e^(−λ) of years has none; reported as `p_no_loss`). For rare scenarios the median annual loss is 0 and a few bad years carry the mean: read the mean with the tail (P95, P99, expected shortfall) and `p_no_loss`. The tail then rests on few simulated loss years; if its standard errors are wide, raise the number of iterations.

## 6. Bursty Frequency

Real attack counts are burstier than a Poisson.

| Setting | Burstiness |
|---|---|
| `tef_model='poisson'` (default) | Not represented; the tail is understated when counts are bursty. The engine warns when your range is wider than a Poisson allows: then use `negbin` |
| `tef_model='negbin'` | Represented (shape given or fitted) |
| `tef_model='lognormal'` | Partly: uncertainty about the rate only |
| `tef_model='lognormal'` + `tef_dispersion` | Represented; tef-estimator's own model |

Not covered:
- **No automatic import in the app:** tef-estimator's inputs are entered by hand (in Python, `FAIRInputs(**result.fair_risk_engine_inputs(), ...)`).
- **One shape per scenario:** use tef-estimator's total, not its per-vector shapes.
- **Shocks are independent from year to year** (no carry-over, no trend). tef-estimator also reports a trend-included shape (`fair_risk_engine_inputs(basis="raw")`); running both shows how much this matters.
- **Shocks are independent between scenarios:** a wave hitting several scenarios at once is represented only through the portfolio correlation ([MODEL_REFERENCE](MODEL_REFERENCE.md) §6).
- **A fitted shape rests on three numbers:** small changes to P10 or P90 can move it a lot. A shape estimated from data is more reliable than one fitted to an elicited range.

## 7. Very Frequent Loss Events

The compound model draws a loss for every simulated loss event, so memory and time grow with years × loss events per year. Above `max_loss_events` (default 20 million) the engine stops with an error instead of running out of memory. For hundreds of loss events a year: fewer simulations, `aggregation='product'` (same mean, overstated tail), or a higher limit on a machine with enough memory.

## 8. Reading the Results

- ALE and percentiles are scenario-level expectations, not forecasts; treat P95/P99 as stress tests.
- Monte Carlo standard errors measure simulation precision only, not whether inputs or model are right.
- The model has no feedback loops (e.g. controls improving after an incident) and no time-varying exposure (e.g. seasonality).
