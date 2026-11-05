"""
FAIR Risk Calculation Engine
Implements Monte Carlo simulation for FAIR risk quantification
"""

import copy

import numpy as np
from typing import Dict, Optional, Tuple, List
from dataclasses import dataclass, field, asdict
from fair_risk_engine.distributions import DistributionFitter, DistributionSampler, validate_percentiles


@dataclass
class FAIRInputs:
    """Structured inputs for FAIR calculation"""
    # TEF (Threat Event Frequency)
    tef_p10: float
    tef_p50: float
    tef_p90: float
    tef_model: str = 'poisson'  # 'poisson', 'negbin' or 'lognormal'
    # Burstiness: Gamma shape r of a year-to-year shock on the rate (mean 1,
    # variance 1/r), which makes counts negative binomial with
    # variance = mean + mean^2 / r. tef-estimator reports it as `annual_shape`.
    # 'negbin': r is held fixed, or fitted to the percentiles when None.
    # 'lognormal': the shock multiplies the lognormal rate (None = no shock).
    # 'poisson': must be None.
    tef_dispersion: Optional[float] = None
    tef_decompose: bool = False
    contact_freq_p10: Optional[float] = None
    contact_freq_p50: Optional[float] = None
    contact_freq_p90: Optional[float] = None
    prob_action_p10: Optional[float] = None
    prob_action_p50: Optional[float] = None
    prob_action_p90: Optional[float] = None
    zero_inflation: bool = False
    p_zero: float = 0.0
    
    # Susceptibility
    susc_p10: float = 0.0
    susc_p50: float = 50.0
    susc_p90: float = 100.0
    
    # Loss Magnitude - Primary
    productivity_p10: float = 0.0
    productivity_p50: float = 0.0
    productivity_p90: float = 0.0
    productivity_p_zero: Optional[float] = None

    response_p10: float = 0.0
    response_p50: float = 0.0
    response_p90: float = 0.0
    response_p_zero: Optional[float] = None

    replacement_p10: float = 0.0
    replacement_p50: float = 0.0
    replacement_p90: float = 0.0
    replacement_p_zero: Optional[float] = None
    
    # Loss Magnitude - Secondary
    fines_p10: float = 0.0
    fines_p50: float = 0.0
    fines_p90: float = 0.0
    fines_p_zero: Optional[float] = None

    competitive_adv_p10: float = 0.0
    competitive_adv_p50: float = 0.0
    competitive_adv_p90: float = 0.0
    competitive_adv_p_zero: Optional[float] = None

    reputation_p10: float = 0.0
    reputation_p50: float = 0.0
    reputation_p90: float = 0.0
    reputation_p_zero: Optional[float] = None
    
    # SLEF (Secondary Loss Event Frequency)
    slef_p10: float = 0.0
    slef_p50: float = 0.0
    slef_p90: float = 0.0
    
    # Metadata
    time_horizon_years: float = 1.0
    currency: str = 'USD'

    # How annual loss is formed from frequency and magnitude:
    # - 'compound': sum of a separate loss magnitude for every loss event in
    #   the period (default). Secondary loss occurs per event with
    #   probability SLEF.
    # - 'product': LEF x one loss magnitude per period, with secondary loss
    #   scaled by SLEF (the classic spreadsheet convention; kept for
    #   comparison). It treats every event in a year as having the same
    #   magnitude, which overstates the spread of annual loss.
    aggregation: str = 'compound'


@dataclass
class FAIRResults:
    """Results from FAIR Monte Carlo simulation"""
    # Raw samples
    tef_samples: np.ndarray
    susceptibility_samples: np.ndarray
    lef_samples: np.ndarray
    lm_samples: np.ndarray
    ale_samples: np.ndarray
    
    # Summary statistics
    ale_mean: float
    ale_p10: float
    ale_p50: float
    ale_p90: float
    ale_p95: float
    ale_p99: float

    # Expected shortfall: mean annual loss at or above the 95th / 99th percentile
    ale_es95: float
    ale_es99: float

    # Monte Carlo standard errors: the precision of the simulation itself,
    # not the accuracy of the model or its inputs
    ale_mean_se: float
    ale_es95_se: float
    ale_es99_se: float

    lef_mean: float
    lef_p10: float
    lef_p50: float
    lef_p90: float
    
    lm_mean: float
    lm_p10: float
    lm_p50: float
    lm_p90: float
    
    # Loss form breakdowns (P50 values)
    productivity_p50: float
    response_p50: float
    replacement_p50: float
    fines_p50: float
    competitive_adv_p50: float
    reputation_p50: float
    
    # Metadata
    n_simulations: int
    time_horizon_years: float
    currency: str

    # Inputs the engine changed before using them: one dict per change with
    # field, rule, before, after. Empty when every input was used as given.
    clamps: List[Dict] = field(default_factory=list)

    # Provenance: what produced these numbers
    random_state: Optional[int] = None
    engine_version: str = ''
    inputs: Dict = field(default_factory=dict)

    # Each loss form's share of mean annual loss; the values sum to ale_mean
    ale_by_form: Dict[str, float] = field(default_factory=dict)

    # Fitted frequency parameters when TEF is negative binomial or carries a
    # dispersion shock: model, mean (negbin), shape and whether the shape was
    # given or fitted. Empty otherwise.
    tef_fit: Dict = field(default_factory=dict)

    # Exceedance probabilities (%) at which the loss exceedance curve is reported
    LEC_EXCEEDANCE_PCT = (99, 95, 90, 80, 70, 60, 50, 40, 30, 25, 20, 15, 10,
                          7.5, 5, 4, 3, 2, 1.5, 1, 0.5, 0.2, 0.1)

    def exceedance_curve(self) -> List[Dict[str, float]]:
        """Annual loss that is exceeded with each probability in LEC_EXCEEDANCE_PCT."""
        return [
            {'exceedance_pct': float(p), 'loss': float(np.percentile(self.ale_samples, 100 - p))}
            for p in self.LEC_EXCEEDANCE_PCT
        ]

    def to_dict(self) -> Dict:
        """Convert to dictionary for JSON serialization"""
        return {
            'ale': {
                'mean': float(self.ale_mean),
                'p10': float(self.ale_p10),
                'p50': float(self.ale_p50),
                'p90': float(self.ale_p90),
                'p95': float(self.ale_p95),
                'p99': float(self.ale_p99),
                'es95': float(self.ale_es95),
                'es99': float(self.ale_es99),
                'mean_se': float(self.ale_mean_se),
                'es95_se': float(self.ale_es95_se),
                'es99_se': float(self.ale_es99_se),
            },
            'lef': {
                'mean': float(self.lef_mean),
                'p10': float(self.lef_p10),
                'p50': float(self.lef_p50),
                'p90': float(self.lef_p90),
            },
            'lm': {
                'mean': float(self.lm_mean),
                'p10': float(self.lm_p10),
                'p50': float(self.lm_p50),
                'p90': float(self.lm_p90),
            },
            'loss_forms': {
                'productivity': float(self.productivity_p50),
                'response': float(self.response_p50),
                'replacement': float(self.replacement_p50),
                'fines': float(self.fines_p50),
                'competitive_advantage': float(self.competitive_adv_p50),
                'reputation': float(self.reputation_p50),
            },
            'metadata': {
                'n_simulations': self.n_simulations,
                'time_horizon_years': self.time_horizon_years,
                'currency': self.currency,
                'random_state': self.random_state,
                'engine_version': self.engine_version,
                'tef_fit': dict(self.tef_fit),
            },
            'inputs': dict(self.inputs),
            'ale_by_form': dict(self.ale_by_form),
            'p_no_loss': float(np.mean(self.ale_samples == 0)),
            'lec': self.exceedance_curve(),
            'clamps': list(self.clamps),
        }


class FAIRCalculator:
    """FAIR risk calculation engine with Monte Carlo simulation"""
    PERCENT_FIELDS = {
        "susc_p10", "susc_p50", "susc_p90",
        "slef_p10", "slef_p50", "slef_p90",
        "prob_action_p10", "prob_action_p50", "prob_action_p90",
    }
    SECONDARY_FORMS = ('fines', 'competitive_advantage', 'reputation')
    TEF_MODELS = ('poisson', 'negbin', 'lognormal')


    # Memory needed by the compound path grows with the number of simulated loss
    # events (about 100 bytes each), not with the number of years.
    MAX_LOSS_EVENTS = 20_000_000

    def __init__(self, n_simulations: int = 100000, random_state: Optional[int] = None,
                 max_loss_events: Optional[int] = None):
        self.n_simulations = n_simulations
        self.random_state = random_state
        self.max_loss_events = self.MAX_LOSS_EVENTS if max_loss_events is None else max_loss_events
        self.rng = np.random.RandomState(random_state)
        self._clamps: List[Dict] = []
        self._tef_fit: Dict = {}

    def _seed(self, offset: int) -> Optional[int]:
        """Per-draw seed. `is not None`: seed 0 is a valid seed, not 'unseeded'."""
        return self.random_state + offset if self.random_state is not None else None

    @staticmethod
    def _tail_stats(samples: np.ndarray, q: float) -> Tuple[float, float]:
        """Expected shortfall at level q and its Monte Carlo standard error.

        ES_q = mean of samples at or above the q-quantile. The standard error
        uses the influence-function form: with v = VaR_q,
        Y = v + (X - v) * 1{X >= v} / (1 - q), SE = sd(Y) / sqrt(n).
        """
        var_q = np.percentile(samples, 100 * q)
        tail = samples[samples >= var_q]
        es = float(np.mean(tail))
        y = var_q + (samples - var_q) * (samples >= var_q) / (1 - q)
        return es, float(np.std(y, ddof=1) / np.sqrt(samples.size))

    def _record_clamp(self, field: str, rule: str, before: Optional[float], after: Optional[float]) -> None:
        """Log an input the engine changed (or filled in) before using it.

        Pure numerical guards that cannot move a result (epsilon clips inside
        fitters) are not logged.
        """
        if before != after:
            self._clamps.append({
                'field': field,
                'rule': rule,
                'before': None if before is None else float(before),
                'after': None if after is None else float(after),
            })

    def calculate(self, inputs: FAIRInputs) -> FAIRResults:
        """
        Run FAIR Monte Carlo simulation.

        Process (aggregation='compound', default):
        1. Sample threat events per period (count, or rate for lognormal TEF)
        2. Sample Susceptibility
        3. Loss events = threat events thinned by Susceptibility (and PoA)
        4. For every loss event, sample its own magnitude: primary forms, plus
           secondary forms with probability SLEF
        5. Loss for the period = sum over its loss events

        aggregation='product' keeps the classic ALE = LEF x one LM draw.
        """
        # Validate inputs
        self._validate_inputs(inputs)
        self._clamps = []
        self._tef_fit = {}
        horizon = float(inputs.time_horizon_years)

        if inputs.aggregation == 'compound':
            base, poa, kind = self._sample_tef_parts(inputs, horizon)
            susc_samples = self._sample_susceptibility(inputs)
            tef_samples = base * poa / horizon
            lef_samples = tef_samples * (susc_samples / 100.0) * horizon

            p_loss = poa * susc_samples / 100.0
            rng = np.random.RandomState(self._seed(40))
            if kind == 'count':
                counts = rng.binomial(base.astype(np.int64), p_loss)
            else:
                counts = rng.poisson(base * p_loss)

            total_events = int(counts.sum())
            if total_events > self.max_loss_events:
                raise ValueError(
                    f"This run would simulate {total_events:,} loss events "
                    f"({self.n_simulations:,} years x {total_events / self.n_simulations:,.1f} per year), "
                    f"above the limit of {self.max_loss_events:,} (about 100 bytes of memory each). "
                    f"Use fewer simulations, aggregation='product', or raise max_loss_events."
                )
            idx = np.repeat(np.arange(self.n_simulations), counts)
            loss_samples = self._sample_loss_magnitudes(inputs, size=idx.size)
            slef = self._sample_slef(inputs)
            secondary_occurs = rng.random_sample(idx.size) < slef[idx]
            primary, secondary = self._primary_secondary(loss_samples)
            lm_samples = primary + secondary * secondary_occurs
            ale_samples = np.bincount(idx, weights=lm_samples, minlength=self.n_simulations)
            # Each loss form's share of mean annual loss (secondary forms only where they occur)
            ale_by_form = {
                name: float(np.sum(values * (secondary_occurs if name in self.SECONDARY_FORMS else 1))
                            / self.n_simulations)
                for name, values in loss_samples.items()
            }

        elif inputs.aggregation == 'product':
            tef_samples = self._sample_tef(inputs)
            susc_samples = self._sample_susceptibility(inputs)
            lef_samples = tef_samples * (susc_samples / 100.0)
            loss_samples = self._sample_loss_magnitudes(inputs)
            slef = self._sample_slef(inputs)
            lm_samples = self._calculate_lm(loss_samples, slef)
            ale_samples = lef_samples * lm_samples
            if horizon != 1.0:
                ale_samples = ale_samples * horizon
                lef_samples = lef_samples * horizon
            ale_by_form = {
                name: float(np.mean(lef_samples * values * (slef if name in self.SECONDARY_FORMS else 1)))
                for name, values in loss_samples.items()
            }

        else:
            raise ValueError(f"Unknown aggregation '{inputs.aggregation}' (use 'compound' or 'product')")

        if lm_samples.size == 0:  # no loss events in any iteration
            lm_samples = np.zeros(1)
            loss_samples = {k: np.zeros(1) for k in loss_samples}
        
        # Compute summary statistics
        from fair_risk_engine import __version__
        es95, es95_se = self._tail_stats(ale_samples, 0.95)
        es99, es99_se = self._tail_stats(ale_samples, 0.99)
        results = FAIRResults(
            tef_samples=tef_samples,
            susceptibility_samples=susc_samples,
            lef_samples=lef_samples,
            lm_samples=lm_samples,
            ale_samples=ale_samples,
            
            ale_mean=np.mean(ale_samples),
            ale_p10=np.percentile(ale_samples, 10),
            ale_p50=np.percentile(ale_samples, 50),
            ale_p90=np.percentile(ale_samples, 90),
            ale_p95=np.percentile(ale_samples, 95),
            ale_p99=np.percentile(ale_samples, 99),
            ale_es95=es95,
            ale_es99=es99,
            ale_mean_se=float(np.std(ale_samples, ddof=1) / np.sqrt(ale_samples.size)),
            ale_es95_se=es95_se,
            ale_es99_se=es99_se,

            lef_mean=np.mean(lef_samples),
            lef_p10=np.percentile(lef_samples, 10),
            lef_p50=np.percentile(lef_samples, 50),
            lef_p90=np.percentile(lef_samples, 90),
            
            lm_mean=np.mean(lm_samples),
            lm_p10=np.percentile(lm_samples, 10),
            lm_p50=np.percentile(lm_samples, 50),
            lm_p90=np.percentile(lm_samples, 90),
            
            productivity_p50=np.percentile(loss_samples['productivity'], 50),
            response_p50=np.percentile(loss_samples['response'], 50),
            replacement_p50=np.percentile(loss_samples['replacement'], 50),
            fines_p50=np.percentile(loss_samples['fines'], 50),
            competitive_adv_p50=np.percentile(loss_samples['competitive_advantage'], 50),
            reputation_p50=np.percentile(loss_samples['reputation'], 50),
            
            n_simulations=self.n_simulations,
            time_horizon_years=inputs.time_horizon_years,
            currency=inputs.currency,
            clamps=list(self._clamps),
            ale_by_form=ale_by_form,
            tef_fit=dict(self._tef_fit),
            random_state=self.random_state,
            engine_version=__version__,
            inputs=asdict(inputs),
        )

        return results

    def _validate_inputs(self, inputs: FAIRInputs):
        """Validate FAIR inputs"""
        # Validate TEF
        if inputs.tef_model not in self.TEF_MODELS:
            raise ValueError(f"Unknown tef_model '{inputs.tef_model}' (use one of {self.TEF_MODELS})")
        if inputs.tef_dispersion is not None:
            if not (inputs.tef_dispersion > 0 and np.isfinite(inputs.tef_dispersion)):
                raise ValueError(f"tef_dispersion must be a positive finite number, got {inputs.tef_dispersion!r}")
            if inputs.tef_model == 'poisson':
                raise ValueError("tef_dispersion needs tef_model='negbin' or 'lognormal'; a Poisson has no dispersion")
        if inputs.zero_inflation and not inputs.tef_decompose and (
                inputs.tef_model == 'negbin' or inputs.tef_dispersion is not None):
            raise ValueError("zero_inflation is a Poisson option; a negative binomial already allows "
                             "more zero years, so leave zero_inflation off")
        is_valid, errors = validate_percentiles(
            inputs.tef_p10, inputs.tef_p50, inputs.tef_p90, min_val=0
        )
        if not is_valid:
            raise ValueError(f"Invalid TEF percentiles: {errors}")
        
        # Validate Susceptibility
        is_valid, errors = validate_percentiles(
            inputs.susc_p10, inputs.susc_p50, inputs.susc_p90, 
            min_val=0, max_val=100, is_probability=True
        )
        if not is_valid:
            raise ValueError(f"Invalid Susceptibility percentiles: {errors}")
        
        # Validate SLEF if secondary losses exist
        has_secondary = any([
            inputs.fines_p50 > 0,
            inputs.competitive_adv_p50 > 0,
            inputs.reputation_p50 > 0
        ])
        
        if has_secondary:
            is_valid, errors = validate_percentiles(
                inputs.slef_p10, inputs.slef_p50, inputs.slef_p90,
                min_val=0, max_val=100, is_probability=True
            )
            if not is_valid:
                raise ValueError(f"Invalid SLEF percentiles: {errors}")
    
    def _sample_tef_parts(self, inputs: FAIRInputs, horizon: float = 1.0) -> Tuple[np.ndarray, np.ndarray, str]:
        """Threat events per period as (base, poa, kind).

        Threat events are `base` thinned by the probability of action `poa`
        (all ones unless TEF is decomposed). kind 'count': base is an event
        count over the period; 'rate': base is an expected event count
        (lognormal TEF or contact frequency).

        Dispersion shocks are independent from year to year, so over a horizon
        of h years the Gamma shape is h x tef_dispersion.
        """
        poa = np.ones(self.n_simulations)
        if inputs.tef_decompose:
            # TEF = Contact Frequency × Probability of Action
            if inputs.tef_model == 'poisson':
                lambda_cf = DistributionFitter.fit_poisson_from_percentiles(
                    inputs.contact_freq_p10, inputs.contact_freq_p50, inputs.contact_freq_p90
                )
                base = DistributionSampler.sample_poisson(
                    lambda_cf * horizon, self.n_simulations, self.random_state
                )
                kind = 'count'
            elif inputs.tef_model == 'negbin':
                base = self._sample_negbin_counts(
                    inputs.contact_freq_p10, inputs.contact_freq_p50, inputs.contact_freq_p90,
                    inputs.tef_dispersion, horizon)
                kind = 'count'
            else:  # lognormal
                floor = self._lognormal_tef_floor(inputs.contact_freq_p50)
                cf = []
                for name in ('contact_freq_p10', 'contact_freq_p50', 'contact_freq_p90'):
                    value = getattr(inputs, name)
                    self._record_clamp(name, 'lognormal_tef_floor', value, max(floor, value))
                    cf.append(max(floor, value))
                loc, mu, sigma = DistributionFitter.fit_lognormal(*cf)
                base = horizon * DistributionSampler.sample_lognormal(
                    loc, mu, sigma, self.n_simulations, self.random_state
                ) * self._rate_shock(inputs.tef_dispersion, horizon)
                kind = 'rate'

            alpha, beta = DistributionFitter.fit_beta_pert(
                inputs.prob_action_p10, inputs.prob_action_p50, inputs.prob_action_p90,
                0, 100
            )
            poa = DistributionSampler.sample_beta(
                alpha, beta, 0, 100, self.n_simulations, self._seed(1)
            ) / 100.0

        elif inputs.zero_inflation:
            if horizon != 1.0:
                raise ValueError("Zero-inflated TEF is defined per year; use time_horizon_years = 1")
            p_zero, lambda_param = DistributionFitter.fit_zero_inflated_poisson(
                inputs.tef_p10, inputs.tef_p50, inputs.tef_p90, inputs.p_zero
            )
            base = DistributionSampler.sample_zero_inflated_poisson(
                p_zero, lambda_param, self.n_simulations, self.random_state
            )
            kind = 'count'
        elif inputs.tef_model == 'poisson':
            lambda_param = DistributionFitter.fit_poisson_from_percentiles(
                inputs.tef_p10, inputs.tef_p50, inputs.tef_p90
            )
            base = DistributionSampler.sample_poisson(
                lambda_param * horizon, self.n_simulations, self.random_state
            )
            kind = 'count'
        elif inputs.tef_model == 'negbin':
            base = self._sample_negbin_counts(
                inputs.tef_p10, inputs.tef_p50, inputs.tef_p90, inputs.tef_dispersion, horizon)
            kind = 'count'
        else:  # lognormal
            floor = self._lognormal_tef_floor(inputs.tef_p50)
            tef = []
            for name in ('tef_p10', 'tef_p50', 'tef_p90'):
                value = getattr(inputs, name)
                self._record_clamp(name, 'lognormal_tef_floor', value, max(floor, value))
                tef.append(max(floor, value))
            loc, mu, sigma = DistributionFitter.fit_lognormal(*tef)
            base = horizon * DistributionSampler.sample_lognormal(
                loc, mu, sigma, self.n_simulations, self.random_state
            ) * self._rate_shock(inputs.tef_dispersion, horizon)
            kind = 'rate'
        return np.asarray(base, dtype=float), poa, kind

    # A lognormal needs P10 > 0. A zero P10 ("could be none") is raised to a floor that
    # scales with the median, so the fitted spread does not depend on the unit of time:
    # 1% of P50, at most 0.01 a year (the earlier fixed floor).
    LOGNORMAL_TEF_FLOOR_MAX = 0.01
    LOGNORMAL_TEF_FLOOR_REL = 0.01

    def _lognormal_tef_floor(self, p50: float) -> float:
        return min(self.LOGNORMAL_TEF_FLOOR_MAX, self.LOGNORMAL_TEF_FLOOR_REL * p50)

    def _sample_negbin_counts(self, p10: float, p50: float, p90: float,
                              shape: Optional[float], horizon: float) -> np.ndarray:
        """Negative-binomial counts over the horizon, fitted to annual P10/P50/P90."""
        source = 'fitted' if shape is None else 'given'
        mean, shape = DistributionFitter.fit_negbin_from_percentiles(p10, p50, p90, shape)
        self._tef_fit = {'model': 'negbin', 'mean': mean, 'shape': shape, 'shape_source': source}
        return DistributionSampler.sample_negbin(
            mean * horizon, shape * horizon, self.n_simulations, self.random_state)

    def _rate_shock(self, shape: Optional[float], horizon: float):
        """Gamma rate multiplier with mean 1 (1.0 when there is no dispersion)."""
        if shape is None:
            return 1.0
        self._tef_fit = {'model': 'lognormal', 'shape': float(shape), 'shape_source': 'given'}
        return DistributionSampler.sample_gamma_shock(shape * horizon, self.n_simulations, self._seed(2))

    def _sample_tef(self, inputs: FAIRInputs) -> np.ndarray:
        """Sample Threat Event Frequency per year (product path)."""
        base, poa, _ = self._sample_tef_parts(inputs)
        return base * poa

    def _sample_susceptibility(self, inputs: FAIRInputs) -> np.ndarray:
        """Sample Susceptibility (Beta fitted to P10/P50/P90, in %)."""
        alpha, beta = DistributionFitter.fit_beta_pert(
            inputs.susc_p10, inputs.susc_p50, inputs.susc_p90, 0, 100
        )
        samples = DistributionSampler.sample_beta(
            alpha, beta, 0, 100, self.n_simulations, self._seed(10)
        )
        return samples

    def _sample_loss_magnitudes(self, inputs: FAIRInputs, size: Optional[int] = None) -> Dict[str, np.ndarray]:
        """Sample all 6 forms of loss (lognormal distributions with optional zero-inflation).

        `size` defaults to one draw per iteration (product path); the compound
        path passes the total number of loss events.
        """
        size = self.n_simulations if size is None else int(size)
        loss_samples: Dict[str, np.ndarray] = {}

        def sample_loss(
                name: str,
                p10: float,
                p50: float,
                p90: float,
                seed_offset: int,
                p_zero: Optional[float] = None,
        ) -> np.ndarray:
            """
            Sample a single loss form.

            - If p50 == 0      -> always zero
            - If p10 == 0      -> treat as zero-inflated lognormal
            - If p10 > 0       -> standard 3-point lognormal fit
            """
            # All-zero distribution if median is zero
            if p50 == 0:
                return np.zeros(size)

            rng_seed = (self.random_state + seed_offset) if self.random_state is not None else None

            # Zero-inflated case when P10 == 0 but median > 0
            if p10 == 0:
                # Default zero-rate is 10% if not overridden
                local_p_zero = 0.10 if p_zero is None else float(p_zero)
                self._record_clamp(f'{name}_p_zero', 'default_p_zero_when_p10_is_0', p_zero, local_p_zero)
                # A positive P50 needs p_zero < 0.5. Cap once here so the fit and
                # the sampler use the same value.
                capped = float(np.clip(local_p_zero, 0.0, 0.49))
                self._record_clamp(f'{name}_p_zero', 'p_zero_cap_0.49', local_p_zero, capped)
                local_p_zero = capped

                # Map overall percentiles (50th and 90th) to conditional percentiles
                # of the positive component:
                #   q* = (q - p_zero) / (1 - p_zero)
                denom = max(1e-6, 1.0 - local_p_zero)
                q50_raw = (0.50 - local_p_zero) / denom
                q90_raw = (0.90 - local_p_zero) / denom

                # Keep q* in a valid open interval
                q50_star = float(np.clip(q50_raw, 1e-6, 1 - 1e-6))
                q90_star = float(np.clip(q90_raw, q50_star + 1e-6, 1 - 1e-6))
                self._record_clamp(f'{name}_q50_conditional', 'zero_inflated_quantile_clip', q50_raw, q50_star)
                self._record_clamp(f'{name}_q90_conditional', 'zero_inflated_quantile_clip', q90_raw, q90_star)

                # Use the overall p50/p90 as the positive quantiles
                x50_star = max(1.0, p50)
                x90_star = max(1.0, p90)
                self._record_clamp(f'{name}_p50', 'positive_part_floor_1', p50, x50_star)
                self._record_clamp(f'{name}_p90', 'positive_part_floor_1', p90, x90_star)

                loc, mu, sigma = DistributionFitter.fit_lognormal_from_two_quantiles(
                    x_q1=x50_star,
                    q1=q50_star,
                    x_q2=x90_star,
                    q2=q90_star,
                )

                return DistributionSampler.sample_zero_inflated_lognormal(
                    loc=loc,
                    mu=mu,
                    sigma=sigma,
                    p_zero=local_p_zero,
                    size=size,
                    random_state=rng_seed,
                )

            # Standard lognormal fit if P10 > 0
            p10_adj = max(1e-6, p10)
            p50_adj = max(1e-6, p50)
            p90_adj = max(1e-6, p90)

            loc, mu, sigma = DistributionFitter.fit_lognormal(p10_adj, p50_adj, p90_adj)
            return DistributionSampler.sample_lognormal(
                loc=loc,
                mu=mu,
                sigma=sigma,
                size=size,
                random_state=rng_seed,
            )

        # Primary losses
        loss_samples["productivity"] = sample_loss(
            "productivity",
            inputs.productivity_p10,
            inputs.productivity_p50,
            inputs.productivity_p90,
            seed_offset=20,
            p_zero=inputs.productivity_p_zero,
        )
        loss_samples["response"] = sample_loss(
            "response",
            inputs.response_p10,
            inputs.response_p50,
            inputs.response_p90,
            seed_offset=21,
            p_zero=inputs.response_p_zero,
        )
        loss_samples["replacement"] = sample_loss(
            "replacement",
            inputs.replacement_p10,
            inputs.replacement_p50,
            inputs.replacement_p90,
            seed_offset=22,
            p_zero=inputs.replacement_p_zero,
        )

        # Secondary losses
        loss_samples["fines"] = sample_loss(
            "fines",
            inputs.fines_p10,
            inputs.fines_p50,
            inputs.fines_p90,
            seed_offset=23,
            p_zero=inputs.fines_p_zero,
        )
        loss_samples["competitive_advantage"] = sample_loss(
            "competitive_adv",
            inputs.competitive_adv_p10,
            inputs.competitive_adv_p50,
            inputs.competitive_adv_p90,
            seed_offset=24,
            p_zero=inputs.competitive_adv_p_zero,
        )
        loss_samples["reputation"] = sample_loss(
            "reputation",
            inputs.reputation_p10,
            inputs.reputation_p50,
            inputs.reputation_p90,
            seed_offset=25,
            p_zero=inputs.reputation_p_zero,
        )

        return loss_samples

    def _calculate_lm(self, loss_samples: Dict[str, np.ndarray],
                       slef: np.ndarray) -> np.ndarray:
        """
        Single loss magnitude for the product path:
        LM = Primary Loss + (Secondary Loss × SLEF)
        """
        primary, secondary = self._primary_secondary(loss_samples)
        return primary + secondary * slef

    @staticmethod
    def _primary_secondary(loss_samples: Dict[str, np.ndarray]) -> Tuple[np.ndarray, np.ndarray]:
        primary = (
            loss_samples['productivity'] +
            loss_samples['response'] +
            loss_samples['replacement']
        )
        secondary = (
            loss_samples['fines'] +
            loss_samples['competitive_advantage'] +
            loss_samples['reputation']
        )
        return primary, secondary

    def _sample_slef(self, inputs: FAIRInputs) -> np.ndarray:
        """SLEF per iteration, as a probability in [0, 1]."""
        if inputs.slef_p50 <= 0:
            return np.zeros(self.n_simulations)
        alpha, beta = DistributionFitter.fit_beta_pert(
            inputs.slef_p10, inputs.slef_p50, inputs.slef_p90, 0, 100
        )
        return DistributionSampler.sample_beta(
            alpha, beta, 0, 100, self.n_simulations, self._seed(30)
        ) / 100.0
    
    SENSITIVITY_MODES = ('scale_all', 'single')

    def sensitivity_analysis(self, inputs: FAIRInputs,
                           factor: str,
                           variation_pct: float = 20.0,
                           mode: str = 'scale_all',
                           metric: str = 'mean') -> Dict:
        """
        Perform sensitivity analysis on a single FAIR factor.

        Two modes answer different questions:
        - 'scale_all' (default): "what if the whole distribution were x% higher
          or lower?" P10, P50 and P90 of the factor are scaled together, so the
          level moves and the shape stays. `factor` is a base name ('tef',
          'susc', 'productivity', ...); a percentile name such as 'tef_p50'
          is accepted and means its base.
        - 'single': "what if this one percentile were x% higher or lower?"
          Only the named percentile moves (e.g. 'tef_p50'), which changes level
          and shape, and can make the percentiles non-monotone.

        Percent inputs (susceptibility, SLEF, PoA) are clipped to [0, 100].
        All runs use the calculator's seed, so differences come from the
        input change, not from sampling noise.

        The elasticity is computed on `metric`: 'mean' (default) or 'p50' of
        annual loss. P50 is 0 for scenarios that expect fewer than about one
        loss event per period; the elasticity is then undefined and returned
        as None.

        Args:
            inputs: Base FAIR inputs
            factor: Factor to vary (base name, or percentile name)
            variation_pct: Percentage to vary the factor (+/-)
            mode: 'scale_all' or 'single'
            metric: 'mean' or 'p50'

        Returns:
            Dictionary with annual-loss results at -variation%, baseline, +variation%
        """
        if metric not in ('mean', 'p50'):
            raise ValueError(f"Unknown metric '{metric}' (use 'mean' or 'p50')")
        fields = self._sensitivity_fields(inputs, factor, mode)

        def stat(r: FAIRResults) -> float:
            return float(r.ale_mean if metric == 'mean' else r.ale_p50)

        # Get baseline
        baseline_ale = stat(self.calculate(inputs))

        # Vary factor downward and upward
        ale_down = stat(self.calculate(self._adjust_fields(inputs, fields, -variation_pct)))
        ale_up = stat(self.calculate(self._adjust_fields(inputs, fields, variation_pct)))

        # Calculate elasticity: % change in annual loss / % change in factor
        if baseline_ale > 0:
            elasticity_down = ((ale_down - baseline_ale) / baseline_ale) / (-variation_pct / 100)
            elasticity_up = ((ale_up - baseline_ale) / baseline_ale) / (variation_pct / 100)
            average = (elasticity_down + elasticity_up) / 2
        else:
            elasticity_down = elasticity_up = average = None

        return {
            'factor': factor,
            'mode': mode,
            'metric': metric,
            'varied_fields': fields,
            'baseline_ale': baseline_ale,
            'ale_down': ale_down,
            'ale_up': ale_up,
            'elasticity_down': elasticity_down,
            'elasticity_up': elasticity_up,
            'average_elasticity': average,
        }

    def sensitivity_curve(self, inputs: FAIRInputs, factors, scales: List[float],
                          mode: str = 'scale_all') -> List[Dict]:
        """
        Annual-loss statistics with one or more factors set to each scale.

        `scales` are percentages of the baseline (100 = unchanged). Several
        factors are scaled together (a coupled change). Every point uses the
        calculator's seed, so the curve moves only because the inputs move.
        A point whose scaling is invalid (e.g. a percent input pushed onto the
        100% bound) carries an 'error' instead of statistics.

        Returns:
            One dict per scale: scale_pct, mean, p10, p50, p90, p95, es95
        """
        if isinstance(factors, str):
            factors = [factors]
        fields = [name for factor in factors for name in self._sensitivity_fields(inputs, factor, mode)]
        points = []
        for scale in scales:
            point: Dict = {'scale_pct': float(scale)}
            try:
                r = self.calculate(self._adjust_fields(inputs, fields, scale - 100))
            except ValueError as e:
                point['error'] = str(e)
            else:
                point.update(mean=float(r.ale_mean), p10=float(r.ale_p10), p50=float(r.ale_p50),
                             p90=float(r.ale_p90), p95=float(r.ale_p95), es95=float(r.ale_es95))
            points.append(point)
        return points

    TORNADO_FACTORS = ('tef', 'contact_freq', 'prob_action', 'susc', 'slef',
                       'productivity', 'response', 'replacement',
                       'fines', 'competitive_adv', 'reputation')

    def tornado(self, inputs: FAIRInputs, variation_pct: float = 20.0) -> Dict:
        """
        One-at-a-time swing in mean annual loss for every factor that is set.

        Each factor's whole distribution is scaled down and up by
        `variation_pct` % ('scale_all'), the others held at baseline, same
        seed. Factors are ranked by the swing |mean_high - mean_low|. The mean
        is used because it is defined for rare scenarios, where P50 is 0.

        This is a local, one-at-a-time ranking. It is not a variance
        decomposition: it ignores interactions and the inputs' own spread.
        """
        baseline = float(self.calculate(inputs).ale_mean)
        skip = {'tef'} if inputs.tef_decompose else {'contact_freq', 'prob_action'}
        rows = []
        for base in self.TORNADO_FACTORS:
            if base in skip or not getattr(inputs, f'{base}_p50', None):
                continue
            fields = self._sensitivity_fields(inputs, base, 'scale_all')
            row: Dict = {'factor': base}
            try:
                low = float(self.calculate(self._adjust_fields(inputs, fields, -variation_pct)).ale_mean)
                high = float(self.calculate(self._adjust_fields(inputs, fields, variation_pct)).ale_mean)
            except ValueError as e:
                row['error'] = str(e)
            else:
                row.update(mean_low=low, mean_high=high, swing=abs(high - low))
            rows.append(row)
        rows.sort(key=lambda r: r.get('swing', -1.0), reverse=True)
        return {'baseline_mean': baseline, 'variation_pct': float(variation_pct), 'factors': rows}

    @staticmethod
    def _sensitivity_fields(inputs: FAIRInputs, factor: str, mode: str) -> List[str]:
        """Input fields a sensitivity run varies, for the given mode."""
        if mode not in FAIRCalculator.SENSITIVITY_MODES:
            raise ValueError(f"Unknown sensitivity mode '{mode}' (use 'scale_all' or 'single')")
        if mode == 'single':
            fields = [factor]
        else:
            base = factor[:-4] if factor.endswith(('_p10', '_p50', '_p90')) else factor
            fields = [f'{base}_p10', f'{base}_p50', f'{base}_p90']
        for name in fields:
            if getattr(inputs, name, None) is None:
                raise ValueError(f"'{factor}' is not a percentile input that is set (looked for '{name}')")
        return fields

    def _adjust_fields(self, inputs: FAIRInputs, fields: List[str], pct_change: float) -> FAIRInputs:
        """Copy of inputs with each named field scaled by (1 + pct_change/100)."""
        inputs_copy = copy.deepcopy(inputs)
        for name in fields:
            setattr(inputs_copy, name, self._scaled_value(name, getattr(inputs, name), pct_change))
        for base in {name[:-4] for name in fields if name in self.PERCENT_FIELDS}:
            group = [f'{base}_p10', f'{base}_p50', f'{base}_p90']
            if not set(group) <= set(fields):
                continue
            p10, p50, p90 = (getattr(inputs_copy, name) for name in group)
            if not p10 < p50 < p90:
                raise ValueError(
                    f"Scaling {base} by {pct_change:+g}% pushes its percentiles onto the "
                    f"100% bound ({p10:g}/{p50:g}/{p90:g}); use a smaller variation_pct"
                )
        return inputs_copy

    def _adjust_factor(self, inputs: FAIRInputs, factor: str, pct_change: float) -> FAIRInputs:
        """Create a copy of inputs with one factor adjusted"""
        return self._adjust_fields(inputs, [factor], pct_change)

    def _scaled_value(self, name: str, value: float, pct_change: float) -> float:
        """value × (1 + pct_change/100), clipped to [0, 100] for percent inputs, else >= 0."""
        new_value = value * (1 + pct_change / 100)
        if name in self.PERCENT_FIELDS:
            return float(np.clip(new_value, 0, 100))
        return max(0, new_value)


if __name__ == "__main__":
    # Example FAIR calculation
    print("FAIR Risk Calculation Example\n")
    
    # Define a ransomware scenario
    inputs = FAIRInputs(
        # TEF: 2-5-12 attacks per year (Poisson)
        tef_p10=2, tef_p50=5, tef_p90=12,
        tef_model='poisson',
        
        # Susceptibility: 10-30-60% (controls are moderately effective)
        susc_p10=10, susc_p50=30, susc_p90=60,
        
        # Primary losses (in USD)
        productivity_p10=50000, productivity_p50=180000, productivity_p90=500000,
        response_p10=30000, response_p50=95000, response_p90=250000,
        replacement_p10=10000, replacement_p50=40000, replacement_p90=120000,
        
        # Secondary losses
        fines_p10=0, fines_p50=50000, fines_p90=500000,
        competitive_adv_p10=0, competitive_adv_p50=100000, competitive_adv_p90=1000000,
        reputation_p10=50000, reputation_p50=200000, reputation_p90=800000,
        
        # SLEF: 20-35-60% chance of secondary losses
        slef_p10=20, slef_p50=35, slef_p90=60,
        
        time_horizon_years=1.0,
        currency='USD'
    )
    
    # Run calculation
    calculator = FAIRCalculator(n_simulations=100000, random_state=42)
    results = calculator.calculate(inputs)
    
    # Print results
    print("=" * 60)
    print("FAIR RISK ANALYSIS RESULTS")
    print("=" * 60)
    
    print(f"\nAnnual Loss Expectancy (ALE) in {results.currency}:")
    print(f"  Mean:  ${results.ale_mean:,.0f}")
    print(f"  P10:   ${results.ale_p10:,.0f}")
    print(f"  P50:   ${results.ale_p50:,.0f}")
    print(f"  P90:   ${results.ale_p90:,.0f}")
    print(f"  P95:   ${results.ale_p95:,.0f}")
    print(f"  P99:   ${results.ale_p99:,.0f}")
    
    print(f"\nLoss Event Frequency (LEF) events/year:")
    print(f"  Mean:  {results.lef_mean:.2f}")
    print(f"  P10:   {results.lef_p10:.2f}")
    print(f"  P50:   {results.lef_p50:.2f}")
    print(f"  P90:   {results.lef_p90:.2f}")
    
    print(f"\nSingle Loss Event Exposure (lm) in {results.currency}:")
    print(f"  Mean:  ${results.lm_mean:,.0f}")
    print(f"  P10:   ${results.lm_p10:,.0f}")
    print(f"  P50:   ${results.lm_p50:,.0f}")
    print(f"  P90:   ${results.lm_p90:,.0f}")
    
    print("\nLoss Form Breakdown (P50 values):")
    print(f"  Productivity:          ${results.productivity_p50:,.0f}")
    print(f"  Response:              ${results.response_p50:,.0f}")
    print(f"  Replacement:           ${results.replacement_p50:,.0f}")
    print(f"  Fines & Judgments:     ${results.fines_p50:,.0f}")
    print(f"  Competitive Advantage: ${results.competitive_adv_p50:,.0f}")
    print(f"  Reputation:            ${results.reputation_p50:,.0f}")
    
    # Sensitivity analysis
    print("\n" + "=" * 60)
    print("SENSITIVITY ANALYSIS")
    print("=" * 60)
    
    factors = ['tef_p50', 'susc_p50', 'productivity_p50', 'fines_p50']
    for factor in factors:
        sensitivity = calculator.sensitivity_analysis(inputs, factor, variation_pct=20)
        print(f"\n{factor}:")
        print(f"  Baseline ALE: ${sensitivity['baseline_ale']:,.0f}")
        print(f"  ALE at -20%:  ${sensitivity['ale_down']:,.0f}")
        print(f"  ALE at +20%:  ${sensitivity['ale_up']:,.0f}")
        print(f"  Elasticity:   {sensitivity['average_elasticity']:.2f}")
