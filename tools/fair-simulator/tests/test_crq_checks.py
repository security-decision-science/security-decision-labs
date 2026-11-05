# tests/test_crq_checks.py
"""
Automated evidence for the CRQ Vendor Validation Checklist self-assessment
(validation/crq_assessment.json, explained in docs/CRQ_VALIDATION.md).

Each test is named after the check it supports. The last group keeps the
assessment honest: every cited file and test exists, and the stated tier is
what the checklist's scoring rules give for the recorded results.
"""

import importlib.util
import json
import re
from pathlib import Path

import numpy as np
import pytest

import fair_risk_engine
from fair_risk_engine import FAIRInputs, FAIRCalculator

ROOT = Path(__file__).resolve().parent.parent
ASSESSMENT = ROOT / "validation" / "crq_assessment.json"

_spec = importlib.util.spec_from_file_location("crq_scoring", ROOT / "validation" / "scoring.py")
scoring = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(scoring)
CHECK_IDS, RESULTS, BLOCKING = scoring.CHECK_IDS, scoring.RESULTS, scoring.BLOCKING

INPUTS = dict(
    tef_p10=1.0, tef_p50=3.0, tef_p90=8.0,
    susc_p10=20.0, susc_p50=40.0, susc_p90=60.0,
    productivity_p10=50_000, productivity_p50=150_000, productivity_p90=600_000,
    fines_p10=20_000, fines_p50=50_000, fines_p90=200_000,
    slef_p10=14.0, slef_p50=20.0, slef_p90=26.0,
)


def _run(seed=11, n=20_000, **overrides):
    return FAIRCalculator(n_simulations=n, random_state=seed).calculate(FAIRInputs(**{**INPUTS, **overrides}))


# --- 3.1 Same inputs, same outputs -------------------------------------------

def test_3_1_same_seed_gives_identical_results():
    a, b = _run(seed=5), _run(seed=5)
    assert np.array_equal(a.ale_samples, b.ale_samples)
    assert a.to_dict() == b.to_dict()


def test_3_1_different_seeds_differ_only_by_sampling_noise():
    a, b = _run(seed=5), _run(seed=6)
    assert a.ale_mean != b.ale_mean
    assert abs(a.ale_mean - b.ale_mean) < 4 * np.hypot(a.ale_mean_se, b.ale_mean_se)


# --- 2.6 Trace an output back to what produced it ----------------------------

def test_2_6_result_reruns_from_its_own_provenance():
    """A stored result carries enough (inputs, seed, N) to reproduce itself exactly."""
    r = _run(seed=9)
    again = FAIRCalculator(n_simulations=r.n_simulations, random_state=r.random_state).calculate(
        FAIRInputs(**r.inputs))
    assert np.array_equal(r.ale_samples, again.ale_samples)


# --- 3.2 Outputs move in the expected direction and magnitude ----------------

@pytest.mark.parametrize("factor", ["tef", "susc", "slef", "productivity", "fines"])
def test_3_2_raising_a_factor_raises_mean_loss(factor):
    calc = FAIRCalculator(n_simulations=20_000, random_state=11)
    means = [p["mean"] for p in calc.sensitivity_curve(FAIRInputs(**INPUTS), factor, [80, 100, 120])]
    assert means[0] < means[1] < means[2]


def test_3_2_scaling_every_loss_form_scales_loss_exactly():
    """Same seed, all loss forms ×1.2: every simulated year's loss is ×1.2."""
    calc = FAIRCalculator(n_simulations=20_000, random_state=11)
    base, up = calc.sensitivity_curve(FAIRInputs(**INPUTS), ["productivity", "fines"], [100, 120])
    assert up["mean"] / base["mean"] == pytest.approx(1.2, rel=1e-9)
    assert up["p95"] / base["p95"] == pytest.approx(1.2, rel=1e-9)


# --- 3.3 Version control ------------------------------------------------------

def test_3_3_version_is_the_same_everywhere():
    pyproject = (ROOT / "pyproject.toml").read_text()
    version = re.search(r'^version\s*=\s*"([^"]+)"', pyproject, re.M).group(1)
    assert fair_risk_engine.__version__ == version
    assert _run(n=2_000).engine_version == version


# --- 3.4 Model updates are recorded with their impact -------------------------

def test_3_4_changelog_lists_result_changes():
    changelog = (ROOT / "CHANGELOG.md").read_text()
    assert "### What moves" in changelog


# --- 4.1 Ranges, not point estimates ------------------------------------------

def test_4_1_ranges_are_reported_and_ordered():
    r = _run()
    d = r.to_dict()["ale"]
    assert d["p10"] <= d["p50"] <= d["p90"] <= d["p95"] <= d["p99"]
    assert d["es95"] >= d["p95"] and d["es99"] >= d["p99"]


# --- 4.5 Alternative specifications --------------------------------------------

def test_4_5_compound_and_product_agree_on_the_mean():
    compound, product = _run(aggregation="compound"), _run(aggregation="product")
    assert abs(compound.ale_mean - product.ale_mean) < 4 * np.hypot(compound.ale_mean_se, product.ale_mean_se)
    assert compound.ale_p99 != product.ale_p99  # same mean, different shape


def test_4_5_alternative_frequency_models_run():
    for tef_model in ("poisson", "negbin", "lognormal"):
        assert _run(n=5_000, tef_model=tef_model).ale_mean > 0
    for tef_model in ("negbin", "lognormal"):
        assert _run(n=5_000, tef_model=tef_model, tef_dispersion=2.0).ale_mean > 0
    assert _run(n=5_000, zero_inflation=True, p_zero=0.3, tef_p10=0.0).ale_mean > 0


# --- The assessment itself -------------------------------------------------------

@pytest.fixture(scope="module")
def assessment():
    return json.loads(ASSESSMENT.read_text())


def test_assessment_answers_all_24_checks(assessment):
    ids = [c["id"] for c in assessment["checks"]]
    assert ids == CHECK_IDS
    assert all(c["result"] in RESULTS for c in assessment["checks"])
    assert all(c["evidence"] or c["result"] == "fail" for c in assessment["checks"])


def test_assessment_cites_only_files_and_tests_that_exist(assessment):
    for check in assessment["checks"]:
        for ref in check["evidence"]:
            assert (ROOT / ref.split(" ")[0]).exists(), (check["id"], ref)
        for node in check["tests"]:
            path, name = node.split("::")[0], node.split("::")[-1].split("[")[0]
            assert re.search(rf"def {name}\b", (ROOT / path).read_text()), (check["id"], node)


def test_assessment_tier_follows_from_the_results(assessment):
    results = {c["id"]: c["result"] for c in assessment["checks"]}
    assert scoring.tier(results) == assessment["tier"]


def test_assessment_tier_matches_crq_validator_when_installed(assessment):
    scoring = pytest.importorskip("crq_validator.scoring")
    checks = pytest.importorskip("crq_validator.checks")
    results = {c["id"]: checks.CheckResult(c["result"]) for c in assessment["checks"]}
    assert scoring.score_assessment(results).tier.name == assessment["tier"]


def test_every_test_is_documented():
    """docs/TESTING.md lists every test function (rule: a new test is documented in the same commit)."""
    documented = (ROOT / "docs" / "TESTING.md").read_text()
    files = list((ROOT / "tests").glob("test_*.py")) + list((ROOT / "tests_ui").glob("test_*.py"))
    names = {n for f in files for n in re.findall(r"^\s*def (test_\w+)", f.read_text(), re.M)}
    missing = sorted(n for n in names if n not in documented)
    assert not missing, f"not in docs/TESTING.md: {missing}"
