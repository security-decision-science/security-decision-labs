# Testing

Every test, what it shows, and which CRQ validation check it supports
([CRQ_VALIDATION.md](CRQ_VALIDATION.md)).

## Running the tests

```bash
pip install -e . pytest
pytest tests                       # engine, API-independent (~20 s)
npm run check:engine-only          # frontend shows engine results, never computes its own
pytest tests_ui                    # app vs engine; needs the app running (see below)
```

`tests_ui` needs Playwright (`pip install playwright && playwright install chromium`), the API
(`uvicorn risk_service.app:app --port 8000`, the port in `.env`) and the frontend (`npm run dev`).
It is skipped when the app is not reachable. Set `APP_URL` if the frontend is not on
`http://localhost:5173`.

---

## tests/test_engine_oracles.py: the math against exact answers

`tests/fft_oracle.py` computes the annual-loss distribution of the compound model exactly, by
FFT, for a scenario with fixed inputs.

| Test | Shows | CRQ |
|---|---|---|
| `TestCompoundAgainstFFT::test_mean` | Simulated mean annual loss matches the exact mean | 1.1, 3.2 |
| `TestCompoundAgainstFFT::test_quantiles[0.5/0.9/0.99]` | P50, P90 and P99 match the exact distribution (2–3% tolerance) | 1.1 |
| `TestCompoundAgainstFFT::test_probability_of_no_loss` | Share of years without loss matches the exact value | 1.1 |
| `TestCompoundAgainstFFT::test_oracle_stable_under_wider_grid` | The oracle itself does not depend on its grid | — |
| `TestExactMeans::test_secondary_occurs_per_event_with_probability_slef` | Secondary loss enters per event with probability SLEF | 1.6 |
| `TestExactMeans::test_product_and_compound_share_the_mean` | Both aggregation options give the same mean | 4.5 |
| `TestExactMeans::test_lognormal_tef_rate_path_mean` | Lognormal TEF path has the exact mean | 1.1 |
| `TestFitters::test_poisson_recovers_rate[2/5/20]` | The Poisson fit recovers a known rate from its percentiles | 1.2 |
| `TestFitters::test_poisson_warns_when_inputs_are_overdispersed` | A warning when the inputs are wider than a Poisson allows | 1.2 |
| `TestFitters::test_beta_uses_all_three_percentiles` | The Beta fit uses P10, P50 and P90 | 1.2 |
| `TestNegativeBinomial::test_negbin_mean_against_fft` | Negative-binomial TEF: mean annual loss matches the exact mean | 1.1, 3.2 |
| `TestNegativeBinomial::test_negbin_probability_of_no_loss_against_fft` | Negative-binomial TEF: share of years without loss matches the exact value | 1.1 |
| `TestNegativeBinomial::test_negbin_quantiles_against_fft[0.5/0.9/0.99]` | Negative-binomial TEF: P50, P90 and P99 match the exact distribution (2–3%) | 1.1 |
| `TestNegativeBinomial::test_lognormal_with_dispersion_quantiles_against_fft[0.5/0.9/0.99]` | Lognormal rate × dispersion shock (tef-estimator's model): P50, P90 and P99 match the exact distribution (3–4%) | 1.1 |
| `TestNegativeBinomial::test_negbin_reduces_to_poisson` | With a very large shape the negative binomial gives the Poisson fit and the Poisson's exact distribution | 1.1, 4.5 |
| `TestNegativeBinomial::test_dispersion_keeps_the_mean_and_widens_the_tail` | Dispersion leaves the mean unchanged and raises P99 and the share of years without loss | 3.2 |
| `TestNegativeBinomial::test_lognormal_shock_variance` | The shocked rate has the exact mean and variance E[R²](1 + 1/r) − E[R]² | 1.1 |
| `TestNegativeBinomial::test_negbin_horizon_sums_independent_years` | Over h years the count has mean h·m and variance h(m + m²/r) | 1.2 |
| `TestNegativeBinomial::test_joint_fit_reproduces_the_percentiles[4 cases]` | Fitting mean and shape together reproduces the input percentiles (±1 event) and the mean (10%) | 1.2 |
| `TestNegativeBinomial::test_fixed_shape_fit_recovers_the_mean` | With the shape given, the fit recovers a known mean | 1.2 |
| `TestNegativeBinomial::test_negbin_fits_where_poisson_warns` | A range too wide for a Poisson fits a negative binomial without a warning | 1.2 |
| `TestNegativeBinomial::test_poisson_like_inputs_give_a_large_shape` | A Poisson-width range gives a large shape and the Poisson rate | 1.2 |
| `TestNegativeBinomial::test_no_spread_gives_the_poisson[3 cases]` | With P10 = P50 = P90 the joint fit returns the Poisson instead of an arbitrary point on a flat objective | 1.2 |
| `TestNegativeBinomial::test_narrow_range_warning_names_the_cause` | A range narrower than a Poisson is reported as such | 1.2 |
| `TestNegativeBinomial::test_large_counts_fit_quickly` | Fits on counts around 10⁵ take well under 2 s | — |
| `TestNegativeBinomial::test_fitted_frequency_parameters_are_reported` | The fitted mean and shape, and whether the shape was given, are in the result (`tef_fit`); empty for a Poisson | 1.4, 2.6 |
| `TestNegativeBinomial::test_invalid_frequency_settings_are_rejected[6 cases]` | Unknown `tef_model`, invalid `tef_dispersion`, dispersion with a Poisson, zero inflation with a negative binomial or a dispersion shock: all rejected with a clear message | 1.2 |
| `test_seed_zero_is_deterministic` | Seed 0 is a real seed | 3.1 |
| `test_independent_aggregation_is_independent` | "Independent" portfolio scenarios are not secretly correlated | 4.5 |

## tests/test_fair_math_guards.py: behaviour and outputs

| Test | Shows | CRQ |
|---|---|---|
| `test_secondary_losses_drop_out_when_slef_zero` | SLEF = 0 removes secondary loss | 1.6 |
| `test_low_susceptibility_reduces_lef` | Lower susceptibility, fewer loss events | 3.2 |
| `test_clamps_empty_when_inputs_used_as_given` | No clamp entries when nothing is changed | 1.4 |
| `test_clamps_record_engine_adjustments` | Each input the engine changes is logged with before/after | 1.4, 2.6 |
| `test_clamp_log_does_not_change_results` | The log is a side record; results are unchanged and the log resets per run | 3.1 |
| `test_capped_p_zero_fit_matches_sampler` | A capped p_zero is used by both the fit and the sampler | 1.2 |
| `test_expected_shortfall_is_tail_mean` | ES is the mean of the tail and ≥ VaR | 4.2 |
| `test_standard_errors_match_spread_across_seeds` | Reported standard errors match the real run-to-run spread | 4.6 |
| `test_results_carry_provenance` | Seed, version and inputs are stored on every result | 2.6, 3.3 |
| `test_sensitivity_clips_percent_inputs` | Percent inputs stay within 0–100 under sensitivity | 4.4 |
| `test_sensitivity_default_scales_all_three_percentiles` | Default sensitivity scales P10, P50, P90 together | 4.4 |
| `test_sensitivity_single_moves_one_percentile` | Single-percentile mode moves only the named input | 4.4 |
| `test_scale_all_works_where_single_breaks_monotonicity` | Why scale-all is the default | 4.4 |
| `test_scale_all_reports_percent_bound_clearly` | A clear error at the 100% bound | 4.4 |
| `test_sensitivity_rejects_unknown_mode_and_factor` | Bad arguments fail loudly | — |
| `test_sensitivity_curve_baseline_point_matches_calculate` | The curve's 100% point is the scenario result | 1.3 |
| `test_sensitivity_curve_coupled_factors_and_point_errors` | Coupled factors; a bad point does not sink the curve | 4.4 |
| `test_tornado_ranks_set_factors_by_mean_swing` | Tornado ranks factors and moves loss forms linearly | 1.3 |
| `test_tornado_works_for_rare_scenarios` | Tornado is defined where P50 annual loss is 0 | 1.3 |
| `test_ale_by_form_sums_to_mean_on_both_paths` | Loss by form adds up to the mean, both aggregation options | 1.5 |
| `test_exceedance_curve_matches_percentiles` | The exceedance curve is the percentiles, and is monotone | 4.1 |
| `test_elasticity_on_mean_by_default_and_none_when_p50_is_zero` | Elasticity is defined for rare scenarios; P50-based returns None, not NaN | 4.4 |
| `test_lognormal_tef_floor_scales_with_the_median[2 cases]` | A zero P10 on a lognormal TEF is raised to 1% of P50, at most 0.01 | 1.4 |
| `test_small_lognormal_rates_are_used_as_given` | Rates below 0.01 a year are not raised | 1.2 |
| `test_decomposed_lognormal_contact_frequency_gets_the_floor` | A decomposed TEF applies the same floor to a lognormal contact frequency, so a zero P10 works there too | 1.4 |
| `test_too_many_loss_events_stops_before_allocating` | A run that would simulate more loss events than `max_loss_events` stops with a clear error; the product path and ordinary scenarios are unaffected | 4.3 |

## tests/test_crq_checks.py: evidence for the CRQ self-assessment

| Test | Shows | CRQ |
|---|---|---|
| `test_3_1_same_seed_gives_identical_results` | Same inputs and seed, identical results | 3.1 |
| `test_3_1_different_seeds_differ_only_by_sampling_noise` | Different seeds differ within Monte Carlo error | 3.1 |
| `test_2_6_result_reruns_from_its_own_provenance` | A stored result reproduces itself exactly from its own record | 2.6 |
| `test_3_2_raising_a_factor_raises_mean_loss[tef/susc/slef/productivity/fines]` | Direction: each factor up, mean loss up | 3.2 |
| `test_3_2_scaling_every_loss_form_scales_loss_exactly` | Magnitude: all loss forms ×1.2, loss ×1.2 exactly | 3.2 |
| `test_3_3_version_is_the_same_everywhere` | Package, pyproject and results report one version | 3.3 |
| `test_3_4_changelog_lists_result_changes` | The change log separates changes that move results | 3.4 |
| `test_4_1_ranges_are_reported_and_ordered` | Percentiles and ES are reported and consistent | 4.1 |
| `test_4_5_compound_and_product_agree_on_the_mean` | Alternative aggregation: same mean, different tail | 4.5 |
| `test_4_5_alternative_frequency_models_run` | Poisson, negative-binomial, lognormal and zero-inflated TEF all run, with and without dispersion | 4.5 |
| `test_assessment_answers_all_24_checks` | The assessment is complete | — |
| `test_assessment_cites_only_files_and_tests_that_exist` | Every cited document and test exists | — |
| `test_assessment_tier_follows_from_the_results` | The stated level follows from the recorded results | — |
| `test_assessment_tier_matches_crq_validator_when_installed` | Same, with the checklist's reference scoring (skipped if not installed) | — |
| `test_every_test_is_documented` | Every test function appears on this page | — |

## tests/test_version.py: `__version__` follows the running code

Never a hardcoded version literal.

| Test | Shows |
|---|---|
| `test_version_matches_pyproject` | In a source tree, `__version__` equals the tree's own pyproject version |
| `test_version_falls_back_to_metadata_without_pyproject` | A wheel install (no pyproject above the package) reads installed metadata |
| `test_version_unknown_without_pyproject_or_metadata` | With neither available, `__version__` is `"0+unknown"`, never a stale number |
| `test_no_version_literal_in_source` | No `__version__ = "..."` literal exists in the package source |

## tests_ui/test_ui_engine_consistency.py: the app shows engine numbers

| Test | Shows |
|---|---|
| `test_scenario_page_shows_engine_ale` | The scenario page displays exactly the engine's mean annual loss |
| `test_dashboard_and_scenario_page_agree` | The dashboard and the scenario page show the same engine result |
| `test_sensitivity_baseline_is_the_scenario_result` | Sensitivity curve and tornado start from that same result |
| `test_wizard_tef_model_reaches_the_engine` | A negative-binomial TEF with a burstiness shape chosen in the wizard is what the engine runs, and the scenario page names it |
| `test_wizard_decomposition_reaches_the_engine` | A decomposed TEF is sent as contact frequency and probability of action, and the sensitivity panel varies contact frequency |

## scripts/check_engine_only.sh: no risk arithmetic in the browser

Fails if any frontend file computes LEF, loss magnitude or annual loss, or uses random numbers.
Two files are allowed, each labelled in the app: the offline fallback
(`src/hooks/useFairCalculation.ts`) and an input-warning threshold (`src/components/SanityChecks.tsx`).

---

**Rule:** a new test is added to this page in the same commit.
