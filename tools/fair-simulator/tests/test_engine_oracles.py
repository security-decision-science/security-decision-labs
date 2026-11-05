"""Exact-answer regression tests for fair_risk_engine.

The compound path (default) is a mixed compound Poisson: given susceptibility
s, loss events are Poisson(lambda * s) and each carries its own lognormal
magnitude. Its annual-loss distribution is computed exactly (up to a grid
step) by FFT in fft_oracle.py and compared with the Monte Carlo output.
"""

import dataclasses
import warnings

import numpy as np
import pytest
from scipy import stats

from fair_risk_engine.aggregation import FAIRAggregator
from fair_risk_engine.calculator import FAIRCalculator, FAIRInputs
from fair_risk_engine.distributions import DistributionFitter
from fft_oracle import CompoundLoss, mixed_poisson_pgf, negbin_pgf

N_SIM = 200_000
BASE = FAIRInputs(
    tef_p10=2, tef_p50=5, tef_p90=8, tef_model="poisson",
    susc_p10=10, susc_p50=30, susc_p90=60,
    response_p10=30_000, response_p50=95_000, response_p90=250_000,
)


def _lognormal_cdf(p10, p50, p90):
    _, mu, sigma = DistributionFitter.fit_lognormal(p10, p50, p90)
    return lambda x: stats.lognorm.cdf(x, s=sigma, scale=np.exp(mu))


def _oracle(inputs, h=1_000.0, nodes=400):
    """Poisson(lambda * s) mixed over the fitted susceptibility Beta, lognormal severity."""
    lam = DistributionFitter.fit_poisson_from_percentiles(inputs.tef_p10, inputs.tef_p50, inputs.tef_p90)
    a, b = DistributionFitter.fit_beta_pert(inputs.susc_p10, inputs.susc_p50, inputs.susc_p90, 0, 100)
    s = stats.beta.ppf((np.arange(nodes) + 0.5) / nodes, a, b)
    severity = _lognormal_cdf(inputs.response_p10, inputs.response_p50, inputs.response_p90)
    oracle = CompoundLoss(severity, mixed_poisson_pgf(lam * s, np.ones(nodes)), h=h, n=1 << 16)
    assert oracle.severity_tail < 1e-6
    return oracle


@pytest.fixture(scope="module")
def compound():
    return FAIRCalculator(N_SIM, random_state=11).calculate(BASE)


class TestCompoundAgainstFFT:
    def test_mean(self, compound):
        assert compound.ale_mean == pytest.approx(_oracle(BASE).mean, rel=0.01)

    def test_probability_of_no_loss(self, compound):
        assert np.mean(compound.ale_samples == 0) == pytest.approx(_oracle(BASE).prob_zero(), abs=0.005)

    @pytest.mark.parametrize("q,rel", [(0.50, 0.02), (0.90, 0.02), (0.99, 0.03)])
    def test_quantiles(self, compound, q, rel):
        assert np.quantile(compound.ale_samples, q) == pytest.approx(_oracle(BASE).quantile(q), rel=rel)

    def test_oracle_stable_under_wider_grid(self):
        assert _oracle(BASE).quantile(0.99) == pytest.approx(_oracle(BASE, h=2_000.0).quantile(0.99), rel=0.01)


class TestExactMeans:
    def test_secondary_occurs_per_event_with_probability_slef(self):
        inputs = dataclasses.replace(
            BASE, fines_p10=100_000, fines_p50=400_000, fines_p90=1_500_000,
            slef_p10=10, slef_p50=30, slef_p90=60)
        r = FAIRCalculator(N_SIM, random_state=3).calculate(inputs)
        lam = DistributionFitter.fit_poisson_from_percentiles(2, 5, 8)
        s = stats.beta(*DistributionFitter.fit_beta_pert(10, 30, 60, 0, 100)).mean()
        slef = stats.beta(*DistributionFitter.fit_beta_pert(10, 30, 60, 0, 100)).mean()
        primary = _lognormal_mean(30_000, 95_000, 250_000)
        secondary = _lognormal_mean(100_000, 400_000, 1_500_000)
        assert r.ale_mean == pytest.approx(lam * s * (primary + slef * secondary), rel=0.02)

    def test_product_and_compound_share_the_mean(self, compound):
        product = FAIRCalculator(N_SIM, random_state=11).calculate(dataclasses.replace(BASE, aggregation="product"))
        assert product.ale_mean == pytest.approx(compound.ale_mean, rel=0.02)

    def test_lognormal_tef_rate_path_mean(self):
        inputs = dataclasses.replace(BASE, tef_model="lognormal")
        r = FAIRCalculator(N_SIM, random_state=5).calculate(inputs)
        rate = _lognormal_mean(2, 5, 8)
        s = stats.beta(*DistributionFitter.fit_beta_pert(10, 30, 60, 0, 100)).mean()
        assert r.ale_mean == pytest.approx(rate * s * _lognormal_mean(30_000, 95_000, 250_000), rel=0.02)


def _lognormal_mean(p10, p50, p90):
    _, mu, sigma = DistributionFitter.fit_lognormal(p10, p50, p90)
    return float(np.exp(mu + sigma ** 2 / 2))


class TestFitters:
    @pytest.mark.parametrize("lam", [2.0, 5.0, 20.0])
    def test_poisson_recovers_rate(self, lam):
        q = stats.poisson.ppf([0.1, 0.5, 0.9], lam)
        assert DistributionFitter.fit_poisson_from_percentiles(*q) == pytest.approx(lam, rel=0.05)

    def test_poisson_warns_when_inputs_are_overdispersed(self):
        with pytest.warns(UserWarning, match="overdispersion"):
            DistributionFitter.fit_poisson_from_percentiles(2, 5, 12)

    def test_beta_uses_all_three_percentiles(self):
        a, b = DistributionFitter.fit_beta_pert(10, 30, 60, 0, 100)
        assert stats.beta.ppf([0.1, 0.5, 0.9], a, b) * 100 == pytest.approx([10, 30, 60], abs=1.0)


def _mixed_negbin_pgf(means, weights, shape):
    """Negative binomial with a random mean, given as quadrature nodes and weights."""
    weights = np.asarray(weights, dtype=float) / np.sum(weights)
    return lambda z: sum(w * negbin_pgf(m, shape)(z) for m, w in zip(means, weights))


def _beta_quadrature(inputs, nodes=30):
    """Gauss-Jacobi nodes and weights for the fitted susceptibility Beta (on [0, 1])."""
    from scipy.special import roots_jacobi
    a, b = DistributionFitter.fit_beta_pert(inputs.susc_p10, inputs.susc_p50, inputs.susc_p90, 0, 100)
    x, w = roots_jacobi(nodes, b - 1, a - 1)
    return (1 + x) / 2, w


def _lognormal_quadrature(p10, p50, p90, nodes=30):
    """Gauss-Hermite nodes and weights for the fitted lognormal rate."""
    _, mu, sigma = DistributionFitter.fit_lognormal(p10, p50, p90)
    x, w = np.polynomial.hermite.hermgauss(nodes)
    return np.exp(mu + np.sqrt(2) * sigma * x), w


NEGBIN = dataclasses.replace(BASE, tef_p10=2, tef_p50=5, tef_p90=12, tef_model="negbin", tef_dispersion=2.0)
BURSTY = dataclasses.replace(BASE, tef_model="lognormal", tef_dispersion=2.0)


@pytest.fixture(scope="module")
def negbin():
    return FAIRCalculator(N_SIM, random_state=13).calculate(NEGBIN)


@pytest.fixture(scope="module")
def negbin_oracle():
    mean, shape = DistributionFitter.fit_negbin_from_percentiles(2, 5, 12, 2.0)
    s, w = _beta_quadrature(BASE)
    severity = _lognormal_cdf(BASE.response_p10, BASE.response_p50, BASE.response_p90)
    oracle = CompoundLoss(severity, _mixed_negbin_pgf(mean * s, w, shape), h=1_000.0, n=1 << 16)
    assert oracle.severity_tail < 1e-6
    return oracle


@pytest.fixture(scope="module")
def bursty_oracle():
    """Lognormal rate x Gamma(2) shock -> Poisson: tef-estimator's count model."""
    rates, w_rate = _lognormal_quadrature(2, 5, 8)
    s, w_s = _beta_quadrature(BASE)
    means = np.outer(rates, s).ravel()
    weights = np.outer(w_rate, w_s).ravel()
    severity = _lognormal_cdf(BASE.response_p10, BASE.response_p50, BASE.response_p90)
    return CompoundLoss(severity, _mixed_negbin_pgf(means, weights, 2.0), h=1_000.0, n=1 << 16)


class TestNegativeBinomial:
    """Overdispersed frequency: tef_model='negbin', and tef_dispersion on a lognormal rate.

    Binomial thinning of NB(m, r) is NB(m * s, r), so given susceptibility s
    loss events are negative binomial with the same shape; the oracle mixes
    that over the fitted susceptibility Beta (and the lognormal rate).
    """

    def test_negbin_mean_against_fft(self, negbin, negbin_oracle):
        assert negbin.ale_mean == pytest.approx(negbin_oracle.mean, rel=0.01)

    def test_negbin_probability_of_no_loss_against_fft(self, negbin, negbin_oracle):
        assert np.mean(negbin.ale_samples == 0) == pytest.approx(negbin_oracle.prob_zero(), abs=0.005)

    @pytest.mark.parametrize("q,rel", [(0.50, 0.03), (0.90, 0.02), (0.99, 0.03)])
    def test_negbin_quantiles_against_fft(self, negbin, negbin_oracle, q, rel):
        assert np.quantile(negbin.ale_samples, q) == pytest.approx(negbin_oracle.quantile(q), rel=rel)

    @pytest.mark.parametrize("q,rel", [(0.50, 0.03), (0.90, 0.03), (0.99, 0.04)])
    def test_lognormal_with_dispersion_quantiles_against_fft(self, bursty_oracle, q, rel):
        r = FAIRCalculator(N_SIM, random_state=17).calculate(BURSTY)
        assert np.quantile(r.ale_samples, q) == pytest.approx(bursty_oracle.quantile(q), rel=rel)

    def test_negbin_reduces_to_poisson(self):
        """A very large shape gives the Poisson model: same fitted rate, same exact distribution."""
        inputs = dataclasses.replace(BASE, tef_model="negbin", tef_dispersion=1e8)
        mean, _ = DistributionFitter.fit_negbin_from_percentiles(2, 5, 8, 1e8)
        assert mean == pytest.approx(DistributionFitter.fit_poisson_from_percentiles(2, 5, 8), rel=1e-4)
        r = FAIRCalculator(N_SIM, random_state=19).calculate(inputs)
        oracle = _oracle(BASE)
        assert r.ale_mean == pytest.approx(oracle.mean, rel=0.01)
        assert np.quantile(r.ale_samples, 0.99) == pytest.approx(oracle.quantile(0.99), rel=0.03)

    def test_dispersion_keeps_the_mean_and_widens_the_tail(self):
        calm = FAIRCalculator(N_SIM, random_state=23).calculate(dataclasses.replace(BASE, tef_model="lognormal"))
        bursty = FAIRCalculator(N_SIM, random_state=23).calculate(BURSTY)
        assert abs(bursty.ale_mean - calm.ale_mean) < 4 * np.hypot(bursty.ale_mean_se, calm.ale_mean_se)
        assert bursty.ale_p99 > 1.1 * calm.ale_p99
        assert np.mean(bursty.ale_samples == 0) > np.mean(calm.ale_samples == 0)

    def test_lognormal_shock_variance(self):
        """Var(R G) = E[R^2] (1 + 1/r) - E[R]^2 for the shocked lognormal rate."""
        r = FAIRCalculator(400_000, random_state=29).calculate(BURSTY)
        _, mu, sigma = DistributionFitter.fit_lognormal(2, 5, 8)
        m1, m2 = np.exp(mu + sigma ** 2 / 2), np.exp(2 * mu + 2 * sigma ** 2)
        assert np.mean(r.tef_samples) == pytest.approx(m1, rel=0.01)
        assert np.var(r.tef_samples) == pytest.approx(m2 * (1 + 1 / 2.0) - m1 ** 2, rel=0.03)

    def test_negbin_horizon_sums_independent_years(self):
        """Over h years: mean h m, variance h (m + m^2 / r) (independent yearly shocks)."""
        mean, shape = DistributionFitter.fit_negbin_from_percentiles(2, 5, 12, 2.0)
        r = FAIRCalculator(400_000, random_state=31).calculate(
            dataclasses.replace(NEGBIN, time_horizon_years=3))
        counts = r.tef_samples * 3
        assert np.mean(counts) == pytest.approx(3 * mean, rel=0.01)
        assert np.var(counts) == pytest.approx(3 * (mean + mean ** 2 / shape), rel=0.03)

    @pytest.mark.parametrize("mean,shape", [(5, 2), (20, 3), (3, 0.8), (50, 10)])
    def test_joint_fit_reproduces_the_percentiles(self, mean, shape):
        q = stats.nbinom.ppf([0.1, 0.5, 0.9], shape, shape / (shape + mean))
        m, r = DistributionFitter.fit_negbin_from_percentiles(*q)
        assert stats.nbinom.ppf([0.1, 0.5, 0.9], r, r / (r + m)) == pytest.approx(q, abs=1)
        assert m == pytest.approx(mean, rel=0.1)

    def test_fixed_shape_fit_recovers_the_mean(self):
        q = stats.nbinom.ppf([0.1, 0.5, 0.9], 2.0, 2.0 / (2.0 + 8.0))
        m, r = DistributionFitter.fit_negbin_from_percentiles(*q, shape=2.0)
        assert (m, r) == (pytest.approx(8.0, rel=0.05), 2.0)

    def test_negbin_fits_where_poisson_warns(self):
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            m, r = DistributionFitter.fit_negbin_from_percentiles(2, 5, 12)
        assert r < 20

    def test_poisson_like_inputs_give_a_large_shape(self):
        m, r = DistributionFitter.fit_negbin_from_percentiles(2, 5, 8)
        assert r > 50
        assert m == pytest.approx(DistributionFitter.fit_poisson_from_percentiles(2, 5, 8), rel=0.02)

    @pytest.mark.parametrize("pct", [(5, 5, 5), (20, 20, 20), (0, 0, 0)])
    def test_no_spread_gives_the_poisson(self, pct):
        """Equal percentiles fit every (mean, shape) on a curve equally; the least dispersed is taken."""
        m, r = DistributionFitter.fit_negbin_from_percentiles(*pct)
        assert r == DistributionFitter.NEGBIN_MAX_SHAPE
        assert m == pytest.approx(DistributionFitter.fit_poisson_from_percentiles(*pct))

    def test_narrow_range_warning_names_the_cause(self):
        with pytest.warns(UserWarning, match="narrower than a Poisson"):
            DistributionFitter.fit_negbin_from_percentiles(4, 5, 6)

    def test_large_counts_fit_quickly(self):
        import time
        start = time.perf_counter()
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            DistributionFitter.fit_negbin_from_percentiles(5e4, 1e5, 2e5)
            DistributionFitter.fit_poisson_from_percentiles(5e4, 1e5, 2e5)
        assert time.perf_counter() - start < 2.0

    def test_fitted_frequency_parameters_are_reported(self, negbin):
        fit = negbin.to_dict()["metadata"]["tef_fit"]
        assert fit == {"model": "negbin", "mean": pytest.approx(
            DistributionFitter.fit_negbin_from_percentiles(2, 5, 12, 2.0)[0]), "shape": 2.0, "shape_source": "given"}
        assert FAIRCalculator(1_000, random_state=1).calculate(BASE).tef_fit == {}

    @pytest.mark.parametrize("overrides,match", [
        (dict(tef_model="poisson", tef_dispersion=2.0), "needs tef_model"),
        (dict(tef_model="negbin", tef_dispersion=0.0), "positive finite"),
        (dict(tef_model="negbin", tef_dispersion=float("inf")), "positive finite"),
        (dict(tef_model="negbin", zero_inflation=True, p_zero=0.2), "zero_inflation"),
        (dict(tef_model="lognormal", tef_dispersion=2.0, zero_inflation=True, p_zero=0.2), "zero_inflation"),
        (dict(tef_model="Poisson"), "Unknown tef_model"),
    ])
    def test_invalid_frequency_settings_are_rejected(self, overrides, match):
        with pytest.raises(ValueError, match=match):
            FAIRCalculator(1_000, random_state=1).calculate(dataclasses.replace(BASE, **overrides))


def test_seed_zero_is_deterministic():
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        a = FAIRCalculator(20_000, random_state=0).calculate(BASE)
        b = FAIRCalculator(20_000, random_state=0).calculate(BASE)
    assert np.array_equal(a.ale_samples, b.ale_samples)


def test_independent_aggregation_is_independent():
    agg = FAIRAggregator(n_simulations=100_000, random_state=42)
    x = agg._calculator_for("A").calculate(BASE).ale_samples
    y = agg._calculator_for("B").calculate(BASE).ale_samples
    assert abs(np.corrcoef(x, y)[0, 1]) < 0.02
    total = agg.aggregate_independent({"A": BASE, "B": BASE}).total_ale_samples
    assert np.var(total) == pytest.approx(np.var(x) + np.var(y), rel=0.05)
