"""
FAIR Distribution Fitting and Sampling
Converts P10/P50/P90 percentile inputs to probability distributions
"""

import numpy as np
from scipy import stats, optimize
from typing import Tuple, Optional
import warnings


class DistributionFitter:


    @staticmethod
    def fit_lognormal_from_two_quantiles(
        x_q1: float,
        q1: float,
        x_q2: float,
        q2: float,
    ) -> Tuple[float, float, float]:
        """
        Fit a lognormal distribution from two (x, q) points.

        Args:
            x_q1: value at quantile q1 (must be > 0)
            q1: probability in (0, 1)
            x_q2: value at quantile q2 (must be > 0, and x_q2 >= x_q1)
            q2: probability in (0, 1), q2 > q1

        Returns:
            (loc, mu, sigma) parameters for scipy.stats.lognorm
        """
        if not (0.0 < q1 < 1.0 and 0.0 < q2 < 1.0):
            raise ValueError("Quantiles q1 and q2 must lie in (0, 1).")

        z1 = stats.norm.ppf(q1)
        z2 = stats.norm.ppf(q2)
        if z1 == z2:
            raise ValueError("Quantile probabilities must differ.")

        x_q1 = max(1e-6, x_q1)
        x_q2 = max(1e-6, x_q2)

        sigma = (np.log(x_q2) - np.log(x_q1)) / (z2 - z1)
        sigma = max(1e-6, sigma)
        mu = np.log(x_q1) - z1 * sigma

        # We use loc=0 for these cost distributions
        return 0.0, mu, sigma

    @staticmethod
    def fit_lognormal(p10: float, p50: float, p90: float) -> Tuple[float, float, float]:
        """
        Fit lognormal distribution from percentiles.
        
        Returns:
            (loc, mu, sigma) where:
            - loc: location parameter (shift)
            - mu: mean of underlying normal
            - sigma: std dev of underlying normal
        """
        if p10 <= 0 or p50 <= 0 or p90 <= 0:
            raise ValueError("Lognormal requires all percentiles > 0")
        
        if not (p10 < p50 < p90):
            raise ValueError("Percentiles must satisfy p10 < p50 < p90")
        
        # Use median and 10/90 percentile spacing to estimate parameters
        # For lognormal: ln(X) ~ N(mu, sigma)
        # P50 = exp(mu)
        mu = np.log(p50)
        
        # P10 = exp(mu + z_10 * sigma)
        # P90 = exp(mu + z_90 * sigma)
        # where z_10 ≈ -1.282, z_90 ≈ 1.282
        z_10 = stats.norm.ppf(0.10)
        z_90 = stats.norm.ppf(0.90)
        
        # Solve for sigma using P90/P10 ratio
        sigma = (np.log(p90) - np.log(p10)) / (z_90 - z_10)
        
        # Adjust mu to match median exactly
        mu = np.log(p50)
        
        return 0.0, mu, sigma
    
    @staticmethod
    def fit_beta_pert(p10: float, p50: float, p90: float,
                      lower_bound: float = 0.0, upper_bound: float = 1.0) -> Tuple[float, float]:
        """
        Fit a Beta distribution on [lower_bound, upper_bound] to P10/P50/P90.

        Least squares in quantile space over (alpha, beta). The earlier
        version took P50 as the mode of PERT(lower_bound, P50, upper_bound),
        which ignored P10 and P90 entirely.

        Args:
            p10, p50, p90: Percentile values on the variable's own scale
            lower_bound: Actual lower bound of the variable
            upper_bound: Actual upper bound of the variable

        Returns:
            (alpha, beta) parameters for scipy.stats.beta
        """
        if not (p10 < p50 < p90):
            raise ValueError("Percentiles must satisfy p10 < p50 < p90")

        if not (lower_bound <= p10 and p90 <= upper_bound):
            raise ValueError(f"Percentiles must be within [{lower_bound}, {upper_bound}]")

        width = upper_bound - lower_bound
        eps = 1e-4
        targets = np.clip((np.array([p10, p50, p90]) - lower_bound) / width, eps, 1 - eps)
        probs = np.array([0.10, 0.50, 0.90])

        def objective(log_ab):
            a, b = np.exp(log_ab)
            return float(np.sum((stats.beta.ppf(probs, a, b) - targets) ** 2))

        result = optimize.minimize(objective, x0=np.log([2.0, 2.0]), method="Nelder-Mead",
                                   options={"xatol": 1e-8, "fatol": 1e-14, "maxiter": 4000})
        alpha, beta = (float(v) for v in np.exp(result.x))
        worst = float(np.max(np.abs(stats.beta.ppf(probs, alpha, beta) - targets)))
        if worst > 0.05:
            warnings.warn(f"Beta fit misses an input percentile by {worst * width:.3g} "
                          f"(on a range of {width:.3g}); the three percentiles may be inconsistent.")
        return alpha, beta

    @staticmethod
    def _count_midcdf(cdf, x: float) -> float:
        """Mid-distribution function of a count at real x, linear between integers.

        Gives a smooth objective for fitting count distributions to percentiles
        (the ppf is a step function, so matching ppf values is ill-posed).
        """
        def mid(k: int) -> float:
            return 0.5 * (cdf(k) + cdf(k - 1)) if k >= 0 else 0.0
        lo = int(np.floor(x))
        frac = x - lo
        return (1 - frac) * mid(lo) + frac * mid(lo + 1)

    @staticmethod
    def _count_fit_miss(cdf, xs) -> Tuple[float, bool]:
        """Largest distance, in events, between an input percentile and the fitted one,
        and whether the fitted P10–P90 range is narrower than the input range."""
        def ppf(q: float) -> int:
            # Smallest k with cdf(k) >= q: doubling, then bisection (O(log k) cdf calls)
            hi = 1
            while cdf(hi) < q:
                hi *= 2
            lo = -1  # cdf(-1) = 0 < q
            while hi - lo > 1:
                mid = (lo + hi) // 2
                if cdf(mid) < q:
                    lo = mid
                else:
                    hi = mid
            return hi
        fitted = [ppf(q) for q in (0.10, 0.50, 0.90)]
        worst = max(abs(f - x) for f, x in zip(fitted, xs))
        return worst, fitted[2] - fitted[0] < xs[2] - xs[0]

    @staticmethod
    def _fit_count_rate(p10: float, p50: float, p90: float, cdf_for, model: str = "a Poisson") -> float:
        probs = (0.10, 0.50, 0.90)
        xs = (p10, p50, p90)

        def objective(log_lam):
            cdf = cdf_for(float(np.exp(log_lam)))
            return sum((DistributionFitter._count_midcdf(cdf, x) - q) ** 2 for x, q in zip(xs, probs))

        hi = np.log(max(10.0, 4.0 * max(p90, 1.0)))
        grid = np.linspace(np.log(1e-3), hi, 200)
        start = grid[int(np.argmin([objective(g) for g in grid]))]
        step = grid[1] - grid[0]
        result = optimize.minimize_scalar(objective, bounds=(start - step, start + step), method="bounded")
        lam = float(np.exp(result.x))

        worst, fit_narrower = DistributionFitter._count_fit_miss(cdf_for(lam), xs)
        if worst > max(1.0, 0.25 * p50):
            if fit_narrower:
                spread = f"wider than {model} allows" + (" (overdispersion)" if model == "a Poisson" else "")
            else:
                spread = f"narrower than {model} allows"
            warnings.warn(f"Count fit misses an input percentile by {worst:g} events; "
                          f"the spread may be {spread}.")
        return lam

    @staticmethod
    def fit_poisson_from_percentiles(p10: float, p50: float, p90: float) -> float:
        """
        Fit a Poisson rate to P10/P50/P90.

        Least squares between the target probabilities (0.1, 0.5, 0.9) and the
        Poisson mid-distribution function at the input values. Warns when no
        Poisson fits (inputs wider than Poisson, i.e. overdispersed).

        Returns:
            lambda (rate parameter)
        """
        if p10 < 0 or p50 < 0 or p90 < 0:
            raise ValueError("Poisson requires non-negative percentiles")

        if not (p10 <= p50 <= p90):
            raise ValueError("Percentiles must satisfy p10 <= p50 <= p90")

        return DistributionFitter._fit_count_rate(
            p10, p50, p90, lambda lam: (lambda k: float(stats.poisson.cdf(k, lam))))

    # Largest Gamma shape a joint negative-binomial fit returns; there the
    # variance exceeds the mean by mean^2 / 1e6, i.e. Poisson for practical purposes.
    NEGBIN_MAX_SHAPE = 1e6

    @staticmethod
    def _negbin_midcdf(x, mean, shape):
        """Mid-distribution function of NB(mean, shape) at real x; arrays broadcast."""
        p = shape / (shape + mean)
        lo = np.floor(x)
        frac = x - lo

        def mid(k):
            return 0.5 * (stats.nbinom.cdf(k, shape, p) + stats.nbinom.cdf(k - 1, shape, p))
        return (1 - frac) * mid(lo) + frac * mid(lo + 1)

    @staticmethod
    def fit_negbin_from_percentiles(p10: float, p50: float, p90: float,
                                    shape: Optional[float] = None) -> Tuple[float, float]:
        """
        Fit a negative binomial (Gamma-mixed Poisson) to P10/P50/P90 of a count.

        Parametrised by the mean and the Gamma shape r: the rate is mean x G with
        G ~ Gamma(r, scale 1/r), so variance = mean + mean^2 / r. This is the
        `annual_shape` that tef-estimator reports.

        shape given: r is held fixed and only the mean is fitted, as in
        fit_poisson_from_percentiles. shape None: mean and r are fitted together
        by least squares on the mid-distribution function; r is capped at
        NEGBIN_MAX_SHAPE (Poisson for practical purposes) when the inputs are
        no wider than a Poisson.

        Returns:
            (mean, shape)
        """
        if p10 < 0 or p50 < 0 or p90 < 0:
            raise ValueError("Negative binomial requires non-negative percentiles")
        if not (p10 <= p50 <= p90):
            raise ValueError("Percentiles must satisfy p10 <= p50 <= p90")

        if shape is not None:
            if not (shape > 0 and np.isfinite(shape)):
                raise ValueError(f"Negative binomial shape must be a positive finite number, got {shape!r}")
            mean = DistributionFitter._fit_count_rate(
                p10, p50, p90,
                lambda lam: (lambda k: float(stats.nbinom.cdf(k, shape, shape / (shape + lam)))),
                model=f"a negative binomial with shape {shape:g}")
            return mean, float(shape)

        if p10 == p90:
            # No spread: every (mean, shape) along a curve fits equally well, so the
            # least dispersed one is taken, i.e. the Poisson.
            mean = DistributionFitter.fit_poisson_from_percentiles(p10, p50, p90)
            return mean, DistributionFitter.NEGBIN_MAX_SHAPE

        xs = np.array([p10, p50, p90], dtype=float)
        probs = np.array([0.10, 0.50, 0.90])
        log_r_bounds = (np.log(1e-2), np.log(DistributionFitter.NEGBIN_MAX_SHAPE))

        def objective(theta):
            mean = np.exp(theta[0])
            shape_ = np.exp(np.clip(theta[1], *log_r_bounds))
            return float(np.sum((DistributionFitter._negbin_midcdf(xs, mean, shape_) - probs) ** 2))

        # Coarse grid for a starting point, then Nelder-Mead in log space
        hi = np.log(max(10.0, 4.0 * max(p90, 1.0)))
        means = np.exp(np.linspace(np.log(1e-3), hi, 120))[:, None, None]
        shapes = np.exp(np.linspace(*log_r_bounds, 60))[None, :, None]
        grid = np.sum((DistributionFitter._negbin_midcdf(xs, means, shapes) - probs) ** 2, axis=-1)
        i, j = np.unravel_index(int(np.argmin(grid)), grid.shape)
        start = np.log([means[i, 0, 0], shapes[0, j, 0]])
        result = optimize.minimize(objective, x0=start, method="Nelder-Mead",
                                   options={"xatol": 1e-8, "fatol": 1e-14, "maxiter": 4000})
        mean = float(np.exp(result.x[0]))
        shape = float(np.exp(np.clip(result.x[1], *log_r_bounds)))

        cdf = lambda k: float(stats.nbinom.cdf(k, shape, shape / (shape + mean)))
        worst, fit_narrower = DistributionFitter._count_fit_miss(cdf, xs)
        if worst > max(1.0, 0.25 * p50):
            if not fit_narrower:
                reason = "the range is narrower than a Poisson allows, and a negative binomial cannot be narrower"
            else:
                reason = "the three percentiles may be inconsistent"
            warnings.warn(f"Negative binomial fit misses an input percentile by {worst:g} events; {reason}.")
        return mean, shape

    @staticmethod
    def fit_zero_inflated_poisson(p10: float, p50: float, p90: float,
                                   p_zero: float) -> Tuple[float, float]:
        """
        Fit the Poisson rate of a zero-inflated Poisson (ZIP) to P10/P50/P90,
        given the structural-zero probability p_zero.

        P(X <= x) = p_zero + (1 - p_zero) * Poisson_cdf(x; lambda), fitted as in
        fit_poisson_from_percentiles.

        Returns:
            (p_zero, lambda) for the ZIP distribution
        """
        if not (0 <= p_zero < 1):
            raise ValueError("p_zero must be in [0, 1)")
        if not (0 <= p10 <= p50 <= p90):
            raise ValueError("Percentiles must satisfy 0 <= p10 <= p50 <= p90")

        lam = DistributionFitter._fit_count_rate(
            p10, p50, p90,
            lambda lam: (lambda k: p_zero + (1 - p_zero) * float(stats.poisson.cdf(k, lam)) if k >= 0 else 0.0))
        return p_zero, lam


class DistributionSampler:
    """Samples from fitted distributions"""
    
    @staticmethod
    def sample_lognormal(loc: float, mu: float, sigma: float, 
                        size: int = 10000, random_state: Optional[int] = None) -> np.ndarray:
        """Sample from lognormal distribution"""
        rng = np.random.RandomState(random_state)
        return stats.lognorm.rvs(s=sigma, scale=np.exp(mu), loc=loc, size=size, random_state=rng)

    @staticmethod
    def sample_zero_inflated_lognormal(
        loc: float,
        mu: float,
        sigma: float,
        p_zero: float,
        size: int = 10000,
        random_state: Optional[int] = None,
    ) -> np.ndarray:
        """
        Sample from a zero-inflated lognormal distribution.

        X = 0                    with probability p_zero
        X ~ Lognormal(loc, mu, sigma)  with probability 1 - p_zero

        For numerical stability, p_zero is clamped to [0.0, 0.49].
        """
        # Clamp for mathematical stability; you don't need to clamp at call sites
        p_zero_clamped = float(np.clip(p_zero, 0.0, 0.49))

        rng = np.random.RandomState(random_state)
        is_zero = rng.binomial(1, p_zero_clamped, size=size).astype(bool)

        samples = stats.lognorm.rvs(
            s=sigma,
            scale=np.exp(mu),
            loc=loc,
            size=size,
            random_state=rng,
        )
        samples[is_zero] = 0.0
        return samples
    
    @staticmethod
    def sample_beta(alpha: float, beta: float, lower_bound: float, upper_bound: float,
                   size: int = 10000, random_state: Optional[int] = None) -> np.ndarray:
        """Sample from Beta distribution and scale to [lower_bound, upper_bound]"""
        rng = np.random.RandomState(random_state)
        samples = stats.beta.rvs(alpha, beta, size=size, random_state=rng)
        # Scale from [0,1] to [lower_bound, upper_bound]
        return lower_bound + samples * (upper_bound - lower_bound)
    
    @staticmethod
    def sample_poisson(lambda_param: float, size: int = 10000, 
                      random_state: Optional[int] = None) -> np.ndarray:
        """Sample from Poisson distribution"""
        rng = np.random.RandomState(random_state)
        return stats.poisson.rvs(lambda_param, size=size, random_state=rng)

    @staticmethod
    def sample_gamma_shock(shape: float, size: int = 10000,
                           random_state: Optional[int] = None) -> np.ndarray:
        """Rate multiplier G ~ Gamma(shape, scale 1/shape): mean 1, variance 1/shape."""
        rng = np.random.RandomState(random_state)
        return rng.gamma(shape, 1.0 / shape, size=size)

    @staticmethod
    def sample_negbin(mean: float, shape: float, size: int = 10000,
                      random_state: Optional[int] = None) -> np.ndarray:
        """Negative binomial as a Gamma-mixed Poisson: Poisson(mean x G), G ~ Gamma(shape, 1/shape)."""
        rng = np.random.RandomState(random_state)
        return rng.poisson(mean * rng.gamma(shape, 1.0 / shape, size=size))

    @staticmethod
    def sample_zero_inflated_poisson(p_zero: float, lambda_param: float,
                                    size: int = 10000, random_state: Optional[int] = None) -> np.ndarray:
        """Sample from zero-inflated Poisson"""
        rng = np.random.RandomState(random_state)
        
        # Draw from Bernoulli for structural zeros
        is_zero = rng.binomial(1, p_zero, size=size)
        
        # Draw from Poisson for non-structural zeros
        poisson_samples = stats.poisson.rvs(lambda_param, size=size, random_state=rng)
        
        # Combine: if is_zero=1, then 0, else Poisson
        samples = np.where(is_zero, 0, poisson_samples)
        
        return samples


def validate_percentiles(p10: float, p50: float, p90: float, 
                        min_val: Optional[float] = None,
                        max_val: Optional[float] = None,
                        is_probability: bool = False) -> Tuple[bool, list]:
    """
    Validate percentile inputs.
    
    Returns:
        (is_valid, errors) where errors is a list of error messages
    """
    errors = []
    
    # Monotonicity
    if p10 > p50:
        errors.append("P10 must be ≤ P50")
    if p50 > p90:
        errors.append("P50 must be ≤ P90")
    
    # Bounds
    if min_val is not None:
        if p10 < min_val:
            errors.append(f"P10 must be ≥ {min_val}")
    
    if max_val is not None:
        if p90 > max_val:
            errors.append(f"P90 must be ≤ {max_val}")
    
    # Probability-specific checks
    if is_probability:
        if p10 < 0 or p90 > 100:
            errors.append("Probabilities must be in [0, 100]%")
    
    return len(errors) == 0, errors


if __name__ == "__main__":
    # Test distribution fitting
    print("Testing FAIR Distribution Fitting\n")
    
    # Test Lognormal (for loss magnitudes)
    print("1. Lognormal (Loss Magnitude)")
    p10, p50, p90 = 50000, 150000, 500000
    loc, mu, sigma = DistributionFitter.fit_lognormal(p10, p50, p90)
    samples = DistributionSampler.sample_lognormal(loc, mu, sigma, size=100000)
    print(f"   Input: P10={p10}, P50={p50}, P90={p90}")
    print(f"   Fitted: mu={mu:.3f}, sigma={sigma:.3f}")
    print(f"   Validation: P10={np.percentile(samples, 10):.0f}, P50={np.percentile(samples, 50):.0f}, P90={np.percentile(samples, 90):.0f}")
    
    # Test Beta-PERT (for probabilities)
    print("\n2. Beta-PERT (Susceptibility)")
    p10, p50, p90 = 10, 30, 60  # percentages
    alpha, beta = DistributionFitter.fit_beta_pert(p10, p50, p90, 0, 100)
    samples = DistributionSampler.sample_beta(alpha, beta, 0, 100, size=100000)
    print(f"   Input: P10={p10}%, P50={p50}%, P90={p90}%")
    print(f"   Fitted: alpha={alpha:.3f}, beta={beta:.3f}")
    print(f"   Validation: P10={np.percentile(samples, 10):.1f}%, P50={np.percentile(samples, 50):.1f}%, P90={np.percentile(samples, 90):.1f}%")
    
    # Test Poisson (for TEF)
    print("\n3. Poisson (Threat Event Frequency)")
    p10, p50, p90 = 2, 5, 12
    lambda_param = DistributionFitter.fit_poisson_from_percentiles(p10, p50, p90)
    samples = DistributionSampler.sample_poisson(lambda_param, size=100000)
    print(f"   Input: P10={p10}, P50={p50}, P90={p90}")
    print(f"   Fitted: lambda={lambda_param:.3f}")
    print(f"   Validation: P10={np.percentile(samples, 10):.0f}, P50={np.percentile(samples, 50):.0f}, P90={np.percentile(samples, 90):.0f}")
    
    # Test Zero-Inflated Poisson
    print("\n4. Zero-Inflated Poisson (TEF with possible zero years)")
    p10, p50, p90 = 0, 2, 8
    p_zero = 0.2
    p_zero_fit, lambda_param = DistributionFitter.fit_zero_inflated_poisson(p10, p50, p90, p_zero)
    samples = DistributionSampler.sample_zero_inflated_poisson(p_zero_fit, lambda_param, size=100000)
    print(f"   Input: P10={p10}, P50={p50}, P90={p90}, p_zero={p_zero}")
    print(f"   Fitted: p_zero={p_zero_fit:.3f}, lambda={lambda_param:.3f}")
    print(f"   Validation: P10={np.percentile(samples, 10):.0f}, P50={np.percentile(samples, 50):.0f}, P90={np.percentile(samples, 90):.0f}")
    print(f"   Actual zero rate: {(samples == 0).mean():.1%}")
