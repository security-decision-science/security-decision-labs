"""Evidence report for the CRQ self-assessment.

Runs the engine tests, checks every test the assessment cites, recomputes the
level from the recorded results, and writes a dated report tied to the engine
version and git commit:

    python validation/make_report.py [output.md]     # default: validation/REPORT.md

Exits non-zero if a cited test fails or the stated level doesn't follow from
the results.
"""

import datetime
import importlib.util
import json
import platform
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import fair_risk_engine  # noqa: E402

_spec = importlib.util.spec_from_file_location("crq_scoring", ROOT / "validation" / "scoring.py")
scoring = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(scoring)


def _git(*args):
    try:
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return ""


def run_tests():
    """{(file, test function): 'passed' | 'failed' | 'skipped'} for tests/."""
    with tempfile.TemporaryDirectory() as tmp:
        xml = Path(tmp) / "junit.xml"
        subprocess.run([sys.executable, "-m", "pytest", "tests", "-q", "-p", "no:cacheprovider",
                        f"--junitxml={xml}"], cwd=ROOT, capture_output=True)
        outcomes = {}
        for case in ET.parse(xml).iter("testcase"):
            file = "tests/" + case.get("classname").split(".")[1] + ".py"
            name = case.get("name").split("[")[0]
            status = ("failed" if case.find("failure") is not None or case.find("error") is not None
                      else "skipped" if case.find("skipped") is not None else "passed")
            previous = outcomes.get((file, name))
            outcomes[(file, name)] = "failed" if "failed" in (previous, status) else status
        return outcomes


def main(out=ROOT / "validation" / "REPORT.md"):
    assessment = json.loads((ROOT / "validation" / "crq_assessment.json").read_text())
    outcomes = run_tests()
    results = {c["id"]: c["result"] for c in assessment["checks"]}
    level = scoring.tier(results)

    commit = _git("rev-parse", "--short", "HEAD") or "unknown"
    dirty = bool(_git("status", "--porcelain", "--", "."))
    rows, problems = [], []
    for c in assessment["checks"]:
        statuses = [outcomes.get((t.split("::")[0], t.split("::")[-1].split("[")[0]), "missing") for t in c["tests"]]
        if any(s in ("failed", "missing") for s in statuses):
            problems.append(f"check {c['id']}: cited test not passing")
        tests = (f"{statuses.count('passed')}/{len(statuses)} passed" if statuses else "—")
        blocking = " *(blocking)*" if c["id"] in scoring.BLOCKING else ""
        rows.append(f"| {c['id']}{blocking} | {c['result']} | {'; '.join(c['evidence']) or '—'} | {tests} |")
    if level != assessment["tier"]:
        problems.append(f"stated level {assessment['tier']} but the results give {level}")
    total = len(outcomes)
    failed = sum(s == "failed" for s in outcomes.values())

    counts = {r: list(results.values()).count(r) for r in ("pass", "partial", "na", "fail")}
    report = [
        "# CRQ Self-Assessment: Evidence Report",
        "",
        f"- **Engine:** fair-risk-engine {fair_risk_engine.__version__}, git `{commit}`"
        + (" (uncommitted changes)" if dirty else ""),
        f"- **Generated:** {datetime.date.today().isoformat()}, Python {platform.python_version()}",
        f"- **Checklist:** {assessment['checklist']}; {assessment['assessed_by']}",
        f"- **Level:** {scoring.LEVELS[level]} (stated: {assessment['tier']}; computed from the results "
        "with the scoring rules in `validation/scoring.py`)",
        f"- **Results:** {counts['pass']} pass, {counts['partial']} partial, {counts['na']} na, {counts['fail']} fail",
        f"- **Engine tests:** {total - failed} of {total} test functions passed or skipped",
        "",
        "| Check | Result | Evidence | Cited tests |",
        "|---|---|---|---|",
        *rows,
        "",
        "Notes per check: `validation/crq_assessment.json`. How to read the level: `docs/CRQ_VALIDATION.md`.",
        "Regenerate: `python validation/make_report.py`.",
        "",
    ]
    Path(out).write_text("\n".join(report))
    for p in problems:
        print("PROBLEM:", p)
    print(f"{scoring.LEVELS[level]}; report written to {out}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
