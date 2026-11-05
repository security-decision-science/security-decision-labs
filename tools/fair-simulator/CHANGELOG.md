# Changelog

## [1.1.0] - 2026-11-05

First public release on PyPI; 1.0.0 was internal. Method details: [docs/MODEL_REFERENCE.md](docs/MODEL_REFERENCE.md).

### What moves
- **Annual loss is a compound sum by default:** each loss event draws its own magnitude (`aggregation='compound'`). The old `LEF × one LM draw` stays as `aggregation='product'`; it overstates the tail and almost never gives a loss-free year.
- **Loss events are threat events thinned by susceptibility** (binomial or Poisson), not a fractional count `TEF × susceptibility`.
- **Secondary loss occurs per event with probability SLEF,** not as `SLEF × secondary` on every event.
- **Beta fit uses P10, P50 and P90** (it took P50 as a PERT mode and ignored P10/P90).
- **Poisson and zero-inflated Poisson fits match P10/P50/P90** (the ZIP rate was set to P50), with a warning when the range is wider or narrower than a Poisson allows.
- **Lognormal-TEF floor:** 1% of P50, at most 0.01 (was a fixed 0.01); only lognormal TEF inputs below 0.01 change.
- **A loss form's p_zero above 0.49 is capped before fitting,** so fit and sampler agree; only inputs with p_zero > 0.49 change.
- **Sensitivity scales P10, P50 and P90 together by default** (`mode='scale_all'`; `mode='single'` keeps the old behaviour). Elasticities from earlier versions are not comparable.
- **Sensitivity elasticity is on mean annual loss by default** (`metric='mean'`); on P50 it was NaN whenever P50 is 0.
- **App:** decomposed TEF, entered P10/P90 ranges and the chosen TEF model now reach the engine, so those scenarios give different results.

### New
- **Bursty threat event frequency:** `tef_model='negbin'`, or `tef_dispersion` on a lognormal rate (takes tef-estimator's `annual_shape`). Opt-in; without it, results are bit-identical.
- **Expected shortfall** (`ale_es95`, `ale_es99`) and **Monte Carlo standard errors** (`ale_mean_se`, `ale_es95_se`, `ale_es99_se`).
- **Loss exceedance curve and share of years without loss** (`exceedance_curve()`, `lec`, `p_no_loss`); **loss by form** (`ale_by_form`).
- **Clamp log** (`FAIRResults.clamps`): every input the engine changes before use.
- **Provenance in every result:** seed, engine version, inputs, fitted frequency parameters (`tef_fit`).
- **Sensitivity curve and tornado** (`sensitivity_curve`, `tornado`; API `/sensitivity/curve`, `/sensitivity/tornado`).
- **Limit on simulated loss events** (`max_loss_events`, default 20 million) instead of running out of memory.
- **Frequency input checks:** unknown `tef_model` and invalid combinations are rejected; `/validate` applies the same checks as `/calculate`.
- **CRQ validation self-assessment** ([docs/CRQ_VALIDATION.md](docs/CRQ_VALIDATION.md)) and a test inventory ([docs/TESTING.md](docs/TESTING.md)).
- **PyPI page** from a short package README; extras `test`, `ui-test`, `api`.

### Changed (app)
- Every risk number comes from the engine: headline ALE, percentiles, exceedance curve, drivers, wizard review step. The browser-side approximations are removed.
- The sensitivity panel uses the engine's curve and tornado; the invented Monte Carlo and "Global" bands are removed.
- The P10–P90 band is drawn (it never rendered).
- The wizard keeps TEF and susceptibility ranges (only P50s were saved) and offers Poisson, negative binomial and lognormal.
- Default spreads are named on the scenario page when a factor has no range.
- Offline, the dashboard shows median-input point estimates with a notice, not invented percentiles.
- Portfolio wording: correlation changes spread, percentiles and tail; correlated percentiles assume a Gaussian copula.
- Removed unused UI scaffolding and `BenchmarkComparison.tsx` (invented "Industry Avg" figures); `npm run build` passes.
- `npm run check:engine-only` fails if the frontend computes risk numbers.

### Fixed
- Sensitivity didn't clip susceptibility, SLEF and probability-of-action percentiles to [0, 100] (it checked field names that never match).
- `random_state=0` was treated as unseeded in some draws.
- Independent portfolio aggregation used one seed for every scenario, so "independent" scenarios were nearly perfectly correlated.
- Count fits on large counts took seconds; now under 0.1 s, same values.
- `__version__` was a hardcoded literal; now read from package metadata.

### Tests
- Compound annual loss checked against an exact FFT oracle; exact means for SLEF, the product path and lognormal TEF; fitter recovery; UI-vs-engine consistency (Playwright).

## [1.0.0] - 2026-07-02 (internal, not published)

- Monte Carlo engine: Poisson, zero-inflated Poisson and lognormal frequency; six FAIR loss forms fitted from P10/P50/P90; Beta-PERT susceptibility; SLEF gating; one-at-a-time sensitivity; portfolio aggregation with a Gaussian copula; IRIS 2025 benchmarks.
- React + FastAPI app (`risk_service/`) wrapping the engine.
