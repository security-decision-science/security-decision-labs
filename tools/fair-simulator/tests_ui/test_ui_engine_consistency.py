# tests_ui/test_ui_engine_consistency.py
"""
The app must show engine results, not its own numbers.

Runs against a live app: start the API (port from .env, default 8000) and the
frontend (`npm run dev`), then:

    pytest tests_ui            # APP_URL defaults to http://localhost:5173

Skipped when Playwright is not installed or the app is not reachable.
"""

import os
import re
import urllib.request

import pytest

sync_api = pytest.importorskip("playwright.sync_api")

APP_URL = os.environ.get("APP_URL", "http://localhost:5173")


def _app_up() -> bool:
    try:
        urllib.request.urlopen(APP_URL, timeout=3)
        return True
    except OSError:
        return False


pytestmark = pytest.mark.skipif(not _app_up(), reason=f"app not reachable at {APP_URL}")


def _k(value: float) -> str:
    """The app's $K formatting: `$${(v / 1000).toFixed(0)}K`."""
    return f"${round(value / 1000)}K"


@pytest.fixture(scope="module")
def captured():
    """Open the dashboard, the first scenario and its sensitivity panel; keep every engine response."""
    responses = {}
    with sync_api.sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1400, "height": 1000})

        def keep(r):
            path = re.sub(r"^https?://[^/]+", "", r.url)
            if r.request.method == "POST" and r.status == 200:
                responses[path] = r.json()

        page.on("response", keep)
        page.goto(APP_URL, wait_until="networkidle")
        page.locator("h2:has-text('Risk Scenarios') + div > *").first.click()
        page.wait_for_selector("[data-testid=ale-mean]:not(:has-text('—'))", timeout=30_000)
        shown_ale = page.locator("[data-testid=ale-mean]").inner_text()
        with page.expect_response(lambda r: r.url.endswith("/sensitivity/curve"), timeout=60_000):
            page.get_by_role("button", name="Sensitivity Analysis").click()
        with page.expect_response(lambda r: r.url.endswith("/sensitivity/tornado"), timeout=60_000):
            page.get_by_role("button", name="Show Drivers (tornado)").click()
        browser.close()
    return {"shown_ale": shown_ale, **responses}


def test_scenario_page_shows_engine_ale(captured):
    assert "/calculate" in captured, "scenario page did not call the engine"
    assert captured["shown_ale"] == _k(captured["/calculate"]["ale"]["mean"])


def test_dashboard_and_scenario_page_agree(captured):
    """Same request, same seed, same N: the dashboard's ALE for the scenario is the page's ALE."""
    page_mean = captured["/calculate"]["ale"]["mean"]
    assert page_mean in captured["/portfolio/metrics"]["scenario_ales"].values()


def test_sensitivity_baseline_is_the_scenario_result(captured):
    page_mean = captured["/calculate"]["ale"]["mean"]
    baseline = next(p for p in captured["/sensitivity/curve"]["points"] if p["scale_pct"] == 100)
    assert baseline["mean"] == page_mean
    assert captured["/sensitivity/tornado"]["baseline_mean"] == page_mean


def _fill_range(page, values, nth=0):
    """The nth P10/P50/P90 range input on the page."""
    for placeholder, value in zip(("Low estimate", "Best guess", "High estimate"), values):
        field = page.get_by_placeholder(placeholder).nth(nth)
        field.fill(value)
        field.press("Tab")


def _wizard(fill_tef, name):
    """Create a scenario through the wizard; return the engine requests sent and the scenario page."""
    sent = []
    p = sync_api.sync_playwright().start()
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 1400, "height": 1000})
    page.set_default_timeout(10_000)
    page.on("request", lambda r: sent.append((r.url, r.post_data_json))
            if r.method == "POST" and r.post_data and "tef" in r.post_data else None)
    page.goto(APP_URL, wait_until="networkidle")
    page.get_by_role("button", name="New Scenario").click()
    while not page.get_by_text("Threat Event Frequency (TEF)").count():
        for field in page.locator("input:not([type]):visible, input[type=text]:visible, textarea:visible").all():
            if not field.input_value():
                field.fill(name)
        page.get_by_role("button", name="Next").click()
    fill_tef(page)
    page.get_by_role("button", name="Next").click()
    _fill_range(page, ("20000", "75000", "250000"))
    with page.expect_response(lambda r: r.url.endswith("/calculate"), timeout=60_000):
        page.get_by_role("button", name="Next").click()
    page.get_by_role("button", name="Create Scenario").click()
    page.get_by_text(f"{name} - {name}").click()
    page.get_by_text("years have no loss").wait_for(timeout=60_000)
    return p, browser, page, sent


def test_wizard_tef_model_reaches_the_engine():
    """A negative-binomial TEF with a burstiness shape, chosen in the wizard, is what the engine runs.

    The wizard used to drop its model choice and always send a Poisson.
    """
    def fill(page):
        page.get_by_label("Negative binomial (bursty)").check()
        _fill_range(page, ("2", "5", "12"))
        page.locator("#tef-dispersion").fill("2.4")

    p, browser, page, sent = _wizard(fill, "Wizard negbin asset")
    shown = page.get_by_text("frequency:").inner_text()
    browser.close()
    p.stop()
    tefs = [body["tef"] for url, body in sent if url.endswith("/calculate")]
    assert tefs and all(t["model"] == "negbin" and t["dispersion"] == 2.4 for t in tefs)
    assert "negative binomial, shape 2.4 (given)" in shown


def test_wizard_decomposition_reaches_the_engine():
    """A decomposed TEF is sent as contact frequency and probability of action, and sensitivity varies contact frequency.

    The wizard used to multiply the percentiles in the browser (P10 x P10, ...) and send the products as TEF.
    """
    def fill(page):
        page.get_by_text("Decompose TEF (recommended)").click()
        _fill_range(page, ("10", "20", "40"), nth=0)  # contact frequency
        _fill_range(page, ("10", "25", "50"), nth=1)  # probability of action, %

    p, browser, page, sent = _wizard(fill, "Wizard decomposed asset")
    with page.expect_request(lambda r: r.url.endswith("/sensitivity/curve"), timeout=60_000) as curve:
        page.get_by_role("button", name="Sensitivity Analysis").click()
    factors = curve.value.post_data_json["factors"]
    browser.close()
    p.stop()
    tef = next(body["tef"] for url, body in sent if url.endswith("/calculate"))
    assert tef["decompose"] is True
    assert tef["contact_frequency"] == {"p10": 10, "p50": 20, "p90": 40}
    assert tef["prob_action"] == {"p10": 10, "p50": 25, "p90": 50}
    assert factors == ["contact_freq"]
