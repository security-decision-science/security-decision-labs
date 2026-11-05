# tests/test_fair_math_guards.py

import numpy as np
import pytest

from fair_risk_engine import FAIRInputs, FAIRCalculator


def test_secondary_losses_drop_out_when_slef_zero():
    """
    If SLEF = 0, secondary losses should not contribute to LM or ALE.
    SLEF=0 gates secondary via multiplication (LM = primary + secondary * 0).
    """
    inputs_with_secondary = FAIRInputs(
        tef_p10=1.0, tef_p50=2.0, tef_p90=4.0,
        tef_model="poisson",
        susc_p10=20.0, susc_p50=40.0, susc_p90=60.0,
        productivity_p10=100_000, productivity_p50=200_000, productivity_p90=400_000,
        response_p10=50_000, response_p50=100_000, response_p90=200_000,
        replacement_p10=10_000, replacement_p50=20_000, replacement_p90=40_000,
        fines_p10=50_000, fines_p50=100_000, fines_p90=200_000,
        competitive_adv_p10=25_000, competitive_adv_p50=50_000, competitive_adv_p90=100_000,
        reputation_p10=75_000, reputation_p50=150_000, reputation_p90=300_000,
        slef_p10=0.0, slef_p50=0.0, slef_p90=0.0,
        time_horizon_years=1.0, currency="USD",
    )

    inputs_primary_only = FAIRInputs(
        tef_p10=1.0, tef_p50=2.0, tef_p90=4.0,
        tef_model="poisson",
        susc_p10=20.0, susc_p50=40.0, susc_p90=60.0,
        productivity_p10=100_000, productivity_p50=200_000, productivity_p90=400_000,
        response_p10=50_000, response_p50=100_000, response_p90=200_000,
        replacement_p10=10_000, replacement_p50=20_000, replacement_p90=40_000,
        time_horizon_years=1.0, currency="USD",
    )

    calc = FAIRCalculator(n_simulations=50_000, random_state=123)
    results_gated = calc.calculate(inputs_with_secondary)

    calc2 = FAIRCalculator(n_simulations=50_000, random_state=123)
    results_primary = calc2.calculate(inputs_primary_only)

    # LM should match: secondary × 0 = 0
    assert abs(results_gated.lm_mean - results_primary.lm_mean) / results_primary.lm_mean < 0.01
    assert abs(results_gated.ale_mean - results_primary.ale_mean) / results_primary.ale_mean < 0.01


def test_low_susceptibility_reduces_lef():
    """
    Very low susceptibility should produce LEF much lower than TEF.
    With susc ~0.1% and TEF ~3, LEF should be very small.
    """
    inputs = FAIRInputs(
        tef_p10=1.0, tef_p50=3.0, tef_p90=5.0,
        tef_model="poisson",
        susc_p10=0.01, susc_p50=0.1, susc_p90=0.5,
        productivity_p10=100_000, productivity_p50=200_000, productivity_p90=400_000,
        response_p10=50_000, response_p50=100_000, response_p90=200_000,
        replacement_p10=10_000, replacement_p50=20_000, replacement_p90=40_000,
        time_horizon_years=1.0, currency="USD",
    )

    calc = FAIRCalculator(n_simulations=50_000, random_state=456)
    results = calc.calculate(inputs)

    # LEF should be much smaller than TEF (susc is <1%)
    assert results.lef_mean < results.lm_mean * 0.01
    # ALE should be substantially reduced compared to full-susceptibility
    assert results.ale_mean < 500_000


def test_clamps_empty_when_inputs_used_as_given():
    """Inputs that need no adjustment leave the clamp log empty."""
    inputs = FAIRInputs(
        tef_p10=1.0, tef_p50=2.0, tef_p90=4.0,
        susc_p10=20.0, susc_p50=40.0, susc_p90=60.0,
        productivity_p10=100_000, productivity_p50=200_000, productivity_p90=400_000,
    )
    results = FAIRCalculator(n_simulations=5_000, random_state=1).calculate(inputs)
    assert results.clamps == []
    assert results.to_dict()["clamps"] == []


def test_clamps_record_engine_adjustments():
    """Each input the engine changes is logged with rule, before and after."""
    inputs = FAIRInputs(
        tef_p10=0.0, tef_p50=2.0, tef_p90=4.0, tef_model="lognormal",
        susc_p10=20.0, susc_p50=40.0, susc_p90=60.0,
        fines_p10=0, fines_p50=50_000, fines_p90=500_000, fines_p_zero=0.6,
        reputation_p10=0, reputation_p50=50_000, reputation_p90=500_000,
        slef_p10=20.0, slef_p50=35.0, slef_p90=60.0,
    )
    results = FAIRCalculator(n_simulations=5_000, random_state=1).calculate(inputs)
    log = {(c["field"], c["rule"]): (c["before"], c["after"]) for c in results.clamps}

    assert log[("tef_p10", "lognormal_tef_floor")] == (0.0, 0.01)
    assert log[("reputation_p_zero", "default_p_zero_when_p10_is_0")] == (None, 0.10)
    assert log[("fines_p_zero", "p_zero_cap_0.49")] == (0.6, 0.49)
    # The fit uses the capped p_zero, so its conditional quantiles stay valid
    assert ("fines_q50_conditional", "zero_inflated_quantile_clip") not in log
    # Untouched inputs are not logged
    assert not any(field.startswith("tef_p50") for field, _ in log)


def test_clamp_log_does_not_change_results():
    """The log is a side record: same seed, same numbers, and it resets per run."""
    inputs = FAIRInputs(
        tef_p10=0.0, tef_p50=2.0, tef_p90=4.0, tef_model="lognormal",
        susc_p10=20.0, susc_p50=40.0, susc_p90=60.0,
        productivity_p10=0, productivity_p50=200_000, productivity_p90=400_000,
    )
    calc = FAIRCalculator(n_simulations=5_000, random_state=7)
    first = calc.calculate(inputs)
    second = calc.calculate(inputs)
    assert np.array_equal(first.ale_samples, second.ale_samples)
    assert first.clamps == second.clamps


def test_capped_p_zero_fit_matches_sampler():
    """p_zero above 0.49 is capped once, so the sampled zero rate and the
    positive part both follow the capped value (fit and sampler agree)."""
    inputs = FAIRInputs(
        tef_p10=1.0, tef_p50=2.0, tef_p90=4.0,
        susc_p10=20.0, susc_p50=40.0, susc_p90=60.0,
        productivity_p10=0, productivity_p50=100_000, productivity_p90=400_000,
        productivity_p_zero=0.6,
    )
    calc = FAIRCalculator(n_simulations=200_000, random_state=3)
    calc._clamps = []
    samples = calc._sample_loss_magnitudes(inputs)["productivity"]
    assert abs((samples == 0).mean() - 0.49) < 0.01
    # Overall P50 and P90 land on the inputs once fit and sampler share p_zero
    assert abs(np.percentile(samples, 50) / 100_000 - 1) < 0.05
    assert abs(np.percentile(samples, 90) / 400_000 - 1) < 0.05


BASE = dict(
    tef_p10=1.0, tef_p50=3.0, tef_p90=8.0,
    susc_p10=20.0, susc_p50=40.0, susc_p90=60.0,
    productivity_p10=50_000, productivity_p50=150_000, productivity_p90=600_000,
)


def test_expected_shortfall_is_tail_mean():
    """ES_q is the mean of annual losses at or above VaR_q, and ES >= VaR."""
    r = FAIRCalculator(n_simulations=50_000, random_state=11).calculate(FAIRInputs(**BASE))
    ale = r.ale_samples
    assert r.ale_es95 == np.mean(ale[ale >= np.percentile(ale, 95)])
    assert r.ale_es95 >= r.ale_p95 and r.ale_es99 >= r.ale_p99
    assert r.to_dict()["ale"]["es99"] == r.ale_es99


def test_standard_errors_match_spread_across_seeds():
    """Reported MC standard errors agree with the run-to-run spread (within 40%)."""
    runs = [FAIRCalculator(n_simulations=20_000, random_state=s).calculate(FAIRInputs(**BASE))
            for s in range(30)]
    for stat, se in (("ale_mean", "ale_mean_se"), ("ale_es95", "ale_es95_se")):
        spread = np.std([getattr(r, stat) for r in runs], ddof=1)
        reported = np.mean([getattr(r, se) for r in runs])
        assert 0.6 < reported / spread < 1.4, (stat, reported, spread)


def test_results_carry_provenance():
    """Seed, engine version and the full input set travel with the results."""
    from fair_risk_engine import __version__
    r = FAIRCalculator(n_simulations=2_000, random_state=5).calculate(FAIRInputs(**BASE))
    meta = r.to_dict()["metadata"]
    assert meta["random_state"] == 5 and meta["engine_version"] == __version__
    assert r.inputs["tef_p50"] == 3.0 and r.inputs["aggregation"] == "compound"


def test_sensitivity_clips_percent_inputs():
    """Varying a susceptibility percentile never pushes it above 100."""
    calc = FAIRCalculator(n_simulations=2_000, random_state=5)
    inputs = FAIRInputs(**{**BASE, "susc_p50": 90.0, "susc_p90": 100.0})
    assert calc._adjust_factor(inputs, "susc_p90", 20).susc_p90 == 100.0


def test_sensitivity_default_scales_all_three_percentiles():
    """Default mode scales P10, P50 and P90 together; a percentile name means its base."""
    calc = FAIRCalculator(n_simulations=5_000, random_state=5)
    fields = calc._sensitivity_fields(FAIRInputs(**BASE), "tef_p50", "scale_all")
    up = calc._adjust_fields(FAIRInputs(**BASE), fields, 20)
    assert np.allclose((up.tef_p10, up.tef_p50, up.tef_p90), (1.2, 3.6, 9.6))
    out = calc.sensitivity_analysis(FAIRInputs(**BASE), "tef")
    assert out["mode"] == "scale_all" and out["varied_fields"] == ["tef_p10", "tef_p50", "tef_p90"]


def test_sensitivity_single_moves_one_percentile():
    calc = FAIRCalculator(n_simulations=5_000, random_state=5)
    out = calc.sensitivity_analysis(FAIRInputs(**BASE), "tef_p50", mode="single")
    assert out["varied_fields"] == ["tef_p50"]


def test_scale_all_works_where_single_breaks_monotonicity():
    """P50 near P90: moving P50 alone crosses P90 and fails; scaling all three does not."""
    inputs = FAIRInputs(**{**BASE, "susc_p10": 40.0, "susc_p50": 80.0, "susc_p90": 82.0})
    calc = FAIRCalculator(n_simulations=5_000, random_state=5)
    calc.sensitivity_analysis(inputs, "susc", variation_pct=10)
    try:
        calc.sensitivity_analysis(inputs, "susc_p50", variation_pct=10, mode="single")
    except ValueError:
        pass
    else:
        raise AssertionError("single mode should fail when P50 crosses P90")


def test_scale_all_reports_percent_bound_clearly():
    inputs = FAIRInputs(**{**BASE, "susc_p10": 60.0, "susc_p50": 90.0, "susc_p90": 95.0})
    try:
        FAIRCalculator(n_simulations=1_000, random_state=5).sensitivity_analysis(inputs, "susc", 20)
    except ValueError as e:
        assert "100% bound" in str(e)
    else:
        raise AssertionError("expected a clear error at the 100% bound")


def test_sensitivity_rejects_unknown_mode_and_factor():
    calc = FAIRCalculator(n_simulations=1_000, random_state=5)
    for kwargs in ({"factor": "tef", "mode": "both"}, {"factor": "nonsense"}):
        try:
            calc.sensitivity_analysis(FAIRInputs(**BASE), **kwargs)
        except ValueError:
            continue
        raise AssertionError(kwargs)


def test_sensitivity_curve_baseline_point_matches_calculate():
    """The 100% point is the unchanged scenario, with the same seed."""
    calc = FAIRCalculator(n_simulations=5_000, random_state=8)
    points = calc.sensitivity_curve(FAIRInputs(**BASE), "tef", [80, 100, 120])
    base = FAIRCalculator(n_simulations=5_000, random_state=8).calculate(FAIRInputs(**BASE))
    assert points[1]["mean"] == base.ale_mean and points[1]["es95"] == base.ale_es95
    assert points[0]["mean"] < points[1]["mean"] < points[2]["mean"]


def test_sensitivity_curve_coupled_factors_and_point_errors():
    """Several factors scale together; an invalid point carries an error, others still run."""
    calc = FAIRCalculator(n_simulations=2_000, random_state=8)
    inputs = FAIRInputs(**{**BASE, "susc_p10": 60.0, "susc_p50": 90.0, "susc_p90": 95.0})
    points = calc.sensitivity_curve(inputs, ["tef", "susc"], [100, 130])
    assert "mean" in points[0] and "100% bound" in points[1]["error"]


def test_tornado_ranks_set_factors_by_mean_swing():
    calc = FAIRCalculator(n_simulations=5_000, random_state=8)
    out = calc.tornado(FAIRInputs(**BASE), variation_pct=20)
    names = [r["factor"] for r in out["factors"]]
    assert set(names) == {"tef", "susc", "productivity"}  # unset factors are skipped
    swings = [r["swing"] for r in out["factors"]]
    assert swings == sorted(swings, reverse=True)
    # Loss scales linearly with productivity here: ±20% moves the mean by ±20%
    prod = next(r for r in out["factors"] if r["factor"] == "productivity")
    assert abs(prod["mean_high"] / out["baseline_mean"] - 1.2) < 1e-9


def test_tornado_works_for_rare_scenarios():
    """Mean-based, so defined where P50 annual loss is 0."""
    inputs = FAIRInputs(**{**BASE, "tef_p10": 0.05, "tef_p50": 0.2, "tef_p90": 0.5, "tef_model": "lognormal"})
    out = FAIRCalculator(n_simulations=5_000, random_state=8).tornado(inputs)
    assert all(np.isfinite(r["swing"]) for r in out["factors"])


SECONDARY = dict(fines_p10=20_000, fines_p50=50_000, fines_p90=200_000,
                 slef_p10=14.0, slef_p50=20.0, slef_p90=26.0)


def test_ale_by_form_sums_to_mean_on_both_paths():
    for aggregation in ("compound", "product"):
        inputs = FAIRInputs(**BASE, **SECONDARY, aggregation=aggregation)
        r = FAIRCalculator(n_simulations=20_000, random_state=3).calculate(inputs)
        assert np.isclose(sum(r.ale_by_form.values()), r.ale_mean, rtol=1e-9), aggregation
        assert r.ale_by_form["fines"] > 0 and r.ale_by_form["reputation"] == 0


def test_exceedance_curve_matches_percentiles():
    r = FAIRCalculator(n_simulations=20_000, random_state=3).calculate(FAIRInputs(**BASE))
    lec = {p["exceedance_pct"]: p["loss"] for p in r.exceedance_curve()}
    assert lec[10] == r.ale_p90 and lec[1] == r.ale_p99
    losses = [p["loss"] for p in r.exceedance_curve()]
    assert losses == sorted(losses)  # rarer exceedance, larger loss
    assert 0 <= r.to_dict()["p_no_loss"] <= 1


def test_elasticity_on_mean_by_default_and_none_when_p50_is_zero():
    rare = FAIRInputs(**{**BASE, "tef_p10": 0.05, "tef_p50": 0.2, "tef_p90": 0.5, "tef_model": "lognormal"})
    calc = FAIRCalculator(n_simulations=5_000, random_state=3)
    out = calc.sensitivity_analysis(rare, "tef")
    assert out["metric"] == "mean" and np.isfinite(out["average_elasticity"])
    assert calc.sensitivity_analysis(rare, "tef", metric="p50")["average_elasticity"] is None


@pytest.mark.parametrize("p10,p50,p90,expected_floor", [
    (0.0, 2.0, 4.0, 0.01),            # P50 >= 1: the floor stays 0.01, as before
    (0.0, 0.2, 0.5, 0.002),           # rare rate: 1% of P50
])
def test_lognormal_tef_floor_scales_with_the_median(p10, p50, p90, expected_floor):
    inputs = FAIRInputs(**{**BASE, "tef_p10": p10, "tef_p50": p50, "tef_p90": p90, "tef_model": "lognormal"})
    results = FAIRCalculator(n_simulations=2_000, random_state=1).calculate(inputs)
    after = {c["field"]: c["after"] for c in results.clamps if c["rule"] == "lognormal_tef_floor"}
    assert after["tef_p10"] == pytest.approx(expected_floor)


def test_small_lognormal_rates_are_used_as_given():
    """tef-estimator-sized rates (P10 below 0.01) are no longer raised, so the fitted spread is theirs."""
    inputs = FAIRInputs(**{**BASE, "tef_p10": 0.0082, "tef_p50": 0.0139, "tef_p90": 0.0235, "tef_model": "lognormal"})
    results = FAIRCalculator(n_simulations=2_000, random_state=1).calculate(inputs)
    assert not [c for c in results.clamps if c["rule"] == "lognormal_tef_floor"]


def test_decomposed_lognormal_contact_frequency_gets_the_floor():
    """A decomposed TEF applies the same floor to a lognormal contact frequency (it used to fail on P10 = 0)."""
    inputs = FAIRInputs(**{**BASE, "tef_model": "lognormal", "tef_decompose": True,
                           "contact_freq_p10": 0.0, "contact_freq_p50": 4.0, "contact_freq_p90": 10.0,
                           "prob_action_p10": 20, "prob_action_p50": 40, "prob_action_p90": 60})
    results = FAIRCalculator(n_simulations=2_000, random_state=1).calculate(inputs)
    after = {c["field"]: c["after"] for c in results.clamps if c["rule"] == "lognormal_tef_floor"}
    assert after == {"contact_freq_p10": pytest.approx(0.01)}
    assert results.ale_mean > 0


def test_too_many_loss_events_stops_before_allocating():
    """The compound path refuses runs whose loss events would exhaust memory, with a usable message."""
    busy = FAIRInputs(**{**BASE, "tef_p10": 700, "tef_p50": 1000, "tef_p90": 1400})
    with pytest.raises(ValueError, match="loss events.*Use fewer simulations"):
        FAIRCalculator(n_simulations=2_000, random_state=3, max_loss_events=100_000).calculate(busy)
    # The product path draws one magnitude per year, so it has no such limit
    product = FAIRInputs(**{**BASE, "tef_p10": 700, "tef_p50": 1000, "tef_p90": 1400, "aggregation": "product"})
    assert FAIRCalculator(n_simulations=2_000, random_state=3, max_loss_events=100_000).calculate(product).ale_mean > 0
    # The default limit leaves ordinary scenarios alone
    assert FAIRCalculator(n_simulations=2_000, random_state=3).calculate(busy).ale_mean > 0
