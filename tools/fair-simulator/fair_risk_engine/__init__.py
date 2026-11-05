"""
FAIR Risk Engine — Monte Carlo simulation for FAIR risk quantification.

Provides distribution fitting, scenario simulation, sensitivity analysis,
and portfolio aggregation with Gaussian copula correlation.
"""

from fair_risk_engine.calculator import FAIRInputs, FAIRResults, FAIRCalculator
from fair_risk_engine.distributions import DistributionFitter, DistributionSampler, validate_percentiles
from fair_risk_engine.aggregation import FAIRAggregator, AggregatedRiskResults, ScenarioMetadata
from fair_risk_engine.benchmarks import get_lef_benchmark, get_lm_benchmark

from importlib.metadata import PackageNotFoundError, version as _package_version


def _resolve_version() -> str:
    # The version of the code actually running (same fix as tef-estimator issue #2: never hardcoded).
    import re
    from pathlib import Path
    try:
        text = (Path(__file__).resolve().parents[1] / "pyproject.toml").read_text()
        if re.search(r'^name = "fair-risk-engine"', text, re.MULTILINE):
            match = re.search(r'^version = "([^"]+)"', text, re.MULTILINE)
            if match:
                return match.group(1)
    except OSError:
        pass
    try:
        return _package_version("fair-risk-engine")
    except PackageNotFoundError:
        return "0+unknown"


__version__ = _resolve_version()

__all__ = [
    "FAIRInputs",
    "FAIRResults",
    "FAIRCalculator",
    "DistributionFitter",
    "DistributionSampler",
    "validate_percentiles",
    "FAIRAggregator",
    "AggregatedRiskResults",
    "ScenarioMetadata",
    "get_lef_benchmark",
    "get_lm_benchmark",
]
