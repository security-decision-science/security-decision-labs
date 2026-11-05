# FAIR Risk Quantification – Model Reference

How the engine turns inputs into loss estimates: variables, one simulated period, fitted
distributions, outputs. No hidden scores or multipliers: everything derives from TEF,
susceptibility, SLEF and the six loss forms. Code: `fair_risk_engine/`; tests: [TESTING.md](TESTING.md).

---

## 1. Core Variables & Units

- **TEF** – Threat Event Frequency
  - Unit: `events per year`
  - Interpretation: how many times per year relevant threat events **reach the asset** and attempt the described adverse outcome.
  - Input as percentiles: **P10, P50, P90**.
  - Optionally decomposed as **Contact Frequency × Probability of Action** (`tef_decompose=True`).

- **Susceptibility**
  - Unit: `%` (0–100)
  - Interpretation: conditional probability that a threat event **becomes a loss event**, given that it occurs.
  - Input as percentiles: **P10, P50, P90**.

- **Loss Magnitude (LM)** – loss per loss event
  - Unit: currency per loss event (e.g. USD/event).
  - Decomposed into the **six FAIR loss forms**:
    - Primary: Productivity, Response, Replacement
    - Secondary: Fines & Judgments, Competitive Advantage, Reputation
  - Each form is input as P10, P50, P90 and modeled as its own distribution.

- **SLEF** – Secondary Loss Event Frequency
  - Unit: `%` (0–100)
  - Interpretation: probability that **secondary losses occur**, given that a loss event has occurred.
  - Input as percentiles: **P10, P50, P90**.

- **Time horizon** (`time_horizon_years`, default 1). Frequencies are per year; the simulated
  period is the horizon.

Derived:

- **LEF** – Loss Event Frequency (events per year): TEF × Susceptibility.
- **Annual loss** (currency per period): the sum of losses from all loss events in the period.
  Its mean is the ALE (annualized loss expectancy).

---

## 2. How One Simulated Period Is Built (default: `aggregation='compound'`)

Each of the *n* iterations simulates one period:

1. **Threat events.** Draw the number of threat events in the period.
   - Poisson / zero-inflated Poisson / negative binomial TEF: an integer count.
   - Lognormal TEF: a rate *r* (times the dispersion shock, if `tef_dispersion` is set); the count
     is drawn later as Poisson(*r* × *p*).
   - Decomposed TEF: contacts are drawn as above; each becomes a threat event with probability PoA.
2. **Susceptibility.** Draw one susceptibility value *s* for the period.
3. **Loss events.** Thin the threat events:
   - count TEF: loss events ~ Binomial(threat events, PoA × *s*)
   - rate TEF: loss events ~ Poisson(*r* × PoA × *s*)
4. **Loss per event.** For **each** loss event, draw its own magnitude:
   - Primary = Productivity + Response + Replacement
   - Secondary = Fines + Competitive Advantage + Reputation, which occurs with probability SLEF
     (one SLEF value is drawn per period)

$$
\text{LM}_{e} = \text{Primary}_{e} + \text{Secondary}_{e} \cdot \mathbf{1}\{U_{e} < p_{\text{SLEF}}\}
$$

5. **Annual loss** = the sum over the period's loss events. A period with no loss events has a loss of 0.

$$
L_i = \sum_{e=1}^{N_i} \text{LM}_{e}
$$

This is a **compound frequency–severity** model. Periods with zero loss and periods with several
events of different sizes both occur naturally.

### 2.1 The product form (kept for comparison: `aggregation='product'`)

$$
\text{ALE}_i = \text{TEF}_i \cdot \frac{s_i}{100} \cdot \left(\text{Primary}_i + \text{Secondary}_i \cdot p_{\text{SLEF},i}\right)
$$

One loss magnitude per period, scaled by a fractional loss-event count: same mean as the compound
form, wrong shape (almost every period has a loss; every event in a period has the same size, which
overstates the tail). Use it only to compare with spreadsheet-style FAIR tools.

---

## 3. Distributions & Fitting

All inputs are percentiles (P10, P50, P90). This section describes how each is turned into a distribution.

### 3.1 TEF

| Option | Distribution | Fit |
|---|---|---|
| `tef_model='poisson'` (default) | Poisson(λ) | λ minimizes the squared distance between the target probabilities (0.1, 0.5, 0.9) and the Poisson mid-distribution function at the input values. Warns when no Poisson fits, and says whether the inputs are wider (overdispersion) or narrower than a Poisson allows. |
| `zero_inflation=True` | Zero-inflated Poisson | Structural-zero probability `p_zero` is an input; λ fitted as above. Defined per year only. Not combinable with a negative binomial or `tef_dispersion`. |
| `tef_model='negbin'` | Negative binomial (mean *m*, shape *r*) | P10/P50/P90 are of the yearly count. With `tef_dispersion=r` the shape is held fixed and *m* is fitted as for the Poisson. Without it, *m* and *r* are fitted together (least squares on the mid-distribution function, Nelder–Mead in log space); *r* is capped at 10⁶, which is a Poisson for practical purposes. |
| `tef_model='lognormal'` | Lognormal rate | μ = ln P50, σ from the P10–P90 spread. A lognormal needs P10 > 0: inputs below 1% of P50 (at most 0.01) are raised to it (logged, §5.4). The floor scales with the median so that it does not depend on the unit of time; rare rates such as 0.008 a year are used as given. With `tef_dispersion=r`, each period's rate is multiplied by a shock *G* (below). |
| `tef_decompose=True` | Contact frequency (Poisson, negative binomial or lognormal) × PoA (Beta on 0–100) | Each part fitted as in its row; the dispersion applies to contact frequency. The lognormal floor applies to contact frequency. `zero_inflation` is ignored. |

**Dispersion (`tef_dispersion`).** Real attack counts are burstier than a Poisson: campaign waves and
mass exploitation shake the rate from year to year. The engine models this as a shock on the rate,

$$
G \sim \text{Gamma}(r,\ \text{scale}=1/r), \qquad \mathbb{E}[G]=1,\quad \text{Var}[G]=1/r,
$$

so counts given the rate *m* are negative binomial, with variance *m* + *m*²/*r*. The mean is
unchanged; the spread of the count, the share of years without loss, and the tail of annual loss
grow as *r* gets smaller. *r* is the Gamma shape **per year**: tef-estimator reports it as
`annual_shape`, already converted from its monthly fit. Shocks are independent from year to year,
so over a horizon of *h* years the shape is *h* × *r*.

| Inputs from | Use |
|---|---|
| tef-estimator | The line "For fair-risk-engine: …" in its report or UI, or `FAIRInputs(**result.fair_risk_engine_inputs(), ...)` in Python: `tef_model='lognormal'`, P10/P50/P90 of its lognormal, and `tef_dispersion` = its total `annual_shape`. Use these P10/P90, not its positioned low/high (about P5/P95). This is tef-estimator's own count model: lognormal rate × Gamma shock → Poisson. |
| Your own count range, with a shape you know | `tef_model='negbin'`, `tef_dispersion` = that shape |
| Your own count range, nothing else | `tef_model='negbin'` without `tef_dispersion`: the shape is fitted to your range. Use this when the Poisson fit warns about overdispersion. |

The two dispersion paths differ in what stays fixed. With `lognormal`, the shock multiplies a rate
fitted without it, so changing *r* leaves the mean exactly as it was. With `negbin`, P10/P50/P90
describe the count itself and the mean is refitted to them for each *r*, so a different *r* also
moves the mean a little.
When the three percentiles are equal, the joint fit returns the Poisson (*r* at its cap): with no
spread, every (*m*, *r*) along a curve fits equally well and the least dispersed one is taken.

`tef_dispersion` with `tef_model='poisson'` is rejected: a Poisson has no dispersion. See
LIMITATIONS.md §6 for what is still not covered.

### 3.2 Susceptibility, SLEF and PoA

Beta distribution on [0, 100]. α and β minimize the squared quantile error at P10, P50 and P90
(least squares in quantile space). The engine warns if the fit misses any input percentile by more
than 5% of the range, which usually means the three percentiles are inconsistent with each other.

### 3.3 Loss forms

- **P50 = 0:** the form is always 0.
- **P10 > 0:** lognormal with μ = ln P50 and σ = (ln P90 − ln P10) / (z₀.₉ − z₀.₁).
  The median is matched exactly. P10 and P90 are matched exactly only when they are symmetric
  around the median on a log scale (P50² = P10 × P90); otherwise the fit splits the difference.
- **P10 = 0 < P50:** zero-inflated lognormal ("often zero, sometimes large"):
  - with probability `p_zero` the loss is 0 (default 0.10 if not given, which is the smallest value consistent with P10 = 0);
  - otherwise lognormal, fitted so that the **overall** P50 and P90 land on the inputs:
    q* = (q − p_zero) / (1 − p_zero).
  - `p_zero` is capped at 0.49, because a positive P50 requires p_zero < 0.5. The cap is applied
    once, before fitting, so the fit and the sampler use the same value.

All loss-form samples are non-negative by construction.

---

## 4. Seeds & Reproducibility

`FAIRCalculator(random_state=k)`: each random draw (TEF, PoA, dispersion shock, susceptibility,
each loss form, SLEF, thinning) uses its own seed derived from *k* (offsets in `calculator.py`).
Same inputs and seed give **bit-identical** results. `random_state=None` draws fresh entropy, so
results vary from run to run. Seed 0 is a valid seed.

---

## 5. Outputs

### 5.1 Annual loss
Mean (ALE) and percentiles P10, P50, P90, P95, P99 of the simulated annual loss, all computed from
the samples (no parametric fit).

### 5.2 Tail
- **VaR_q**: the q-th percentile of annual loss (P95, P99).
- **Expected shortfall ES_q** (`ale_es95`, `ale_es99`): the mean annual loss at or above VaR_q,
  i.e. the average of the worst (1 − q) share of periods.
- "1-in-T year" means a loss with a 1/T probability of being exceeded in a given year. It is a
  long-run frequency, not a schedule.

### 5.3 Simulation precision
Monte Carlo standard errors (`ale_mean_se`, `ale_es95_se`, `ale_es99_se`) show how precise the
numbers are **at the chosen iteration count**:

- mean: sd(L) / √n
- ES_q: sd(Y) / √n with Y = v + (L − v) · 1{L ≥ v} / (1 − q), v = VaR_q (influence-function form)

They measure precision only. They say nothing about whether the inputs or the model structure are
right (accuracy). A narrow standard error on wrong inputs is still wrong.

### 5.4 Clamp log
`clamps` lists every input the engine changed or filled in before using it, as
`{field, rule, before, after}`:

| Rule | When |
|---|---|
| `lognormal_tef_floor` | a lognormal-TEF percentile below 1% of P50 (at most 0.01), e.g. a zero P10 |
| `default_p_zero_when_p10_is_0` | a loss form with P10 = 0 and no `p_zero` given |
| `p_zero_cap_0.49` | `p_zero` above 0.49 |
| `zero_inflated_quantile_clip` | a conditional quantile q* pushed into (0, 1) |
| `positive_part_floor_1` | a zero-inflated loss form with P50 or P90 below 1 |

Pure numerical guards that cannot move a result (ε clips inside fitters) are not logged.

### 5.5 Provenance
Every result stores `random_state`, `engine_version` and the full `inputs`, so any number can be
traced back to what produced it and re-run. For a negative-binomial TEF or a dispersion shock,
`tef_fit` (also in `to_dict()["metadata"]` and the API) holds the frequency parameters used: model,
mean (negative binomial), shape, and whether the shape was given or fitted. The API's `/calculate`
returns `inputs` as well.

### 5.6 Loss exceedance curve and years without loss
- `exceedance_curve()` (`lec` in `to_dict()` and the API): the annual loss exceeded with each
  probability from 99% down to 0.1% (more points in the tail). Each value is a percentile of the
  simulated annual losses.
- `p_no_loss`: the share of simulated years with no loss at all.

### 5.7 Loss by form
`ale_by_form`: each loss form's share of the mean annual loss, i.e. the mean over simulated years
of the loss that form caused that year (secondary forms only on loss events where the secondary
loss event occurred). The values add up to the mean annual loss exactly. This splits the average;
it says nothing about which input the result is most sensitive to (§7) or about the tail.

### 5.8 Intermediate distributions
- `lef_*`: TEF × PoA × susceptibility × horizon per iteration, i.e. the expected loss-event count, not the realized count.
- `lm_*` (compound): one value per **loss event** across all iterations, i.e. the distribution of single-event loss.

---

## 6. Portfolio Aggregation (`FAIRAggregator`)

- **Independent** (`aggregate_independent`): each scenario is simulated with its own seed, derived
  from (`random_state`, scenario id), and annual losses are summed iteration by iteration.
- **Correlated** (`aggregate_with_correlation`): a Gaussian copula with one common correlation ρ
  links the **ranks** of the scenarios' annual losses. ρ is a copula parameter, not the linear
  correlation of the losses themselves, and it is an assumption, not an estimate.
- Scenario "contributions" are each scenario's own P50. They do not add up to the portfolio P50,
  and a rare scenario can have P50 = 0 while still driving the tail.

---

## 7. Sensitivity Analysis

`sensitivity_analysis(inputs, factor, variation_pct=20, mode='scale_all')` runs the scenario
three times with the same seed: at baseline, with the factor lowered by `variation_pct` %, and
with it raised by `variation_pct` %. Because the seed is shared, the differences come from the
input change, not from sampling noise. It reports the annual-loss statistic `metric` of each run
(`'mean'` by default, or `'p50'`) and the elasticity:

$$
\text{elasticity} = \frac{\Delta \text{annual loss statistic} \,/\, \text{annual loss statistic}}{\text{variation\_pct} / 100}
$$

The two modes answer **different questions**:

| Mode | Question | What moves | `factor` |
|---|---|---|---|
| `'scale_all'` (default) | "What if the whole distribution were x% higher or lower?" | P10, P50 and P90 of the factor, by the same percentage. The level moves; the shape (relative spread) stays. | base name: `'tef'`, `'susc'`, `'slef'`, `'productivity'`, …; a percentile name such as `'tef_p50'` is read as its base |
| `'single'` | "What if this one percentile were x% higher or lower?" | Only the named percentile. Level **and** shape change. | percentile name: `'tef_p50'`, `'susc_p90'`, … |

Results from the two modes are not comparable: `'single'` mixes a level change with a shape change.
Use `'scale_all'` for tornado-style rankings of which factor matters most.

**Bounds and failure cases**
- Percent inputs (susceptibility, SLEF, PoA) are clipped to [0, 100]. Near 100% the actual change
  is smaller than `variation_pct`, so the elasticity understates the effect. If clipping pushes
  P50 and P90 onto the bound together, `'scale_all'` raises a `ValueError` asking for a smaller
  `variation_pct`.
- In `'single'` mode a large change can cross a neighbouring percentile (e.g. P50 above P90),
  and the run then fails validation.
- With `metric='p50'`, a scenario that expects fewer than about one loss event per period has
  P50 = 0, and the elasticity is undefined: it is returned as `None`. The default, the mean, is
  defined for every scenario with any loss.

### 7.1 Sensitivity curve

`sensitivity_curve(inputs, factors, scales, mode='scale_all')` runs the scenario with the given
factor(s) set to each scale in `scales` (percent of baseline, 100 = unchanged) and returns, per
point, the mean, P10, P50, P90, P95 and ES95 of annual loss. Several factors in `factors` are
scaled together by the same percentage (a coupled change, e.g. a control package that lowers TEF
and susceptibility). Every point uses the same seed. A point whose scaling is invalid (a percent
input pushed onto the 100% bound) carries an `error` instead of statistics; the other points still run.

The app's sensitivity panel draws this curve and derives from it:
- **elasticity** and **partial derivative** by central differences at 90% and 110% of baseline,
  on the metric selected (mean, P50 or P90). The partial derivative is per unit of the factor's P50,
  with its whole distribution scaled.
- **target solver**: the scale at which the metric reaches a target, by linear interpolation
  between tested points.

### 7.2 Tornado

`tornado(inputs, variation_pct=20)` scales each factor that is set (TEF, or contact frequency and
PoA when TEF is decomposed; susceptibility; SLEF; the six loss forms) down and up by
`variation_pct` % with the others at baseline, same seed, and ranks the factors by the swing in
**mean** annual loss. The mean is used because it is defined for rare scenarios.

It is a local, one-at-a-time ranking, **not** a variance decomposition: it ignores interactions
between factors and how uncertain each input is (a factor with a wide P10–P90 range is moved by
the same ±% as one with a narrow range).

API: `POST /sensitivity/curve`, `POST /sensitivity/tornado`.

---

## 8. Inputs Are the Analyst's

Every input is analyst-supplied: the engine contains no loss data and is not calibrated to any
organisation. The bundled IRIS 2025 benchmarks (`benchmarks.py`, `data/iris2025_benchmarks.json`)
are reference values to compare inputs against; the simulation does not use them.

---

## 9. Testing and Versioning

Tests and what each shows: [TESTING.md](TESTING.md); the CRQ self-assessment: [CRQ_VALIDATION.md](CRQ_VALIDATION.md).
Changes that move results are listed first in [CHANGELOG.md](../CHANGELOG.md) ("What moves").
