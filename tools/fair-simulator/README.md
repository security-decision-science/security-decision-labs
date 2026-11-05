# FAIR Risk Quantification Tool

[![PyPI](https://img.shields.io/pypi/v/fair-risk-engine)](https://pypi.org/project/fair-risk-engine/)
[![License: CC BY-NC-SA 4.0](https://img.shields.io/badge/License-CC%20BY--NC--SA%204.0-lightgrey.svg)](https://creativecommons.org/licenses/by-nc-sa/4.0/)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/downloads/)
[![FAIR Methodology](https://img.shields.io/badge/Methodology-FAIR-blue.svg)](https://www.fairinstitute.org/)

**Important:** an independent implementation of the FAIR methodology. See [FAIR_NOTICE.md](FAIR_NOTICE.md) for trademark information, data sources and attributions.

A cyber risk quantification tool based on FAIR (Factor Analysis of Information Risk): a Monte Carlo engine, published on PyPI as `fair-risk-engine`, and a web app (React + FastAPI) built on it.

Docs: [model reference](docs/MODEL_REFERENCE.md) (how inputs become loss estimates), [limitations](docs/LIMITATIONS.md), [CRQ validation](docs/CRQ_VALIDATION.md) (self-assessment, Level 2), [testing](docs/TESTING.md), [setup](SETUP.md), [changelog](CHANGELOG.md).

## Engine

```bash
pip install fair-risk-engine
```

```python
from fair_risk_engine import FAIRCalculator, FAIRInputs

inputs = FAIRInputs(
    tef_p10=1, tef_p50=3, tef_p90=5,          # threat events per year
    susc_p10=20, susc_p50=40, susc_p90=70,    # % of threat events that become loss events
    productivity_p10=50_000, productivity_p50=150_000, productivity_p90=500_000,
    response_p10=20_000, response_p50=75_000, response_p90=250_000,
)
r = FAIRCalculator(n_simulations=100_000, random_state=42).calculate(inputs)
print(f"Mean annual loss: ${r.ale_mean:,.0f}, P90: ${r.ale_p90:,.0f}")
```

Each simulated year draws its own number of loss events and a separate loss for each (six FAIR loss forms; secondary loss per event with probability SLEF); the year's loss is their sum. Frequency can be Poisson, zero-inflated Poisson, negative binomial or a lognormal rate, with an optional year-to-year shock that takes [tef-estimator](../tef-estimator)'s `annual_shape`. Outputs: percentiles, expected shortfall, the loss exceedance curve, years without loss, loss by form, Monte Carlo standard errors, sensitivity curves and tornado, portfolio aggregation. Every result stores its inputs, seed, engine version and any input the engine adjusted.

## App

Every risk number in the app comes from the engine; `npm run check:engine-only` enforces it. IRIS 2025 benchmarks appear as hints in the scenario wizard; the simulation doesn't use them.

```bash
pip install -e ".[api]" && uvicorn risk_service.app:app --port 8000   # API; interactive docs at /docs
npm install && npm start                                               # frontend, http://localhost:5173
```

Configuration, end-to-end checks and troubleshooting: [SETUP.md](SETUP.md). Not intended for production use ([limitations](docs/LIMITATIONS.md)).

## Validation

Self-assessed against the 24 checks of the CRQ Vendor Validation Checklist: **Level 2** (control prioritisation, scenario planning); not Level 1 without independent validation and calibration against observed loss data ([CRQ validation](docs/CRQ_VALIDATION.md)). The simulated loss distribution is tested against an exact FFT computation.

```bash
pytest tests                 # engine
npm run check:engine-only    # frontend shows engine results only
pytest tests_ui              # app vs engine (app must be running)
```

## License

CC BY-NC-SA 4.0: non-commercial use with attribution; adaptations under the same licence. See [LICENSE](LICENSE).
