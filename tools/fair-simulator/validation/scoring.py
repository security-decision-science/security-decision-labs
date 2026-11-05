"""Scoring rules of the CRQ Vendor Validation Checklist (docs/CRQ_VALIDATION.md §1)."""

CHECK_IDS = [f"{s}.{i}" for s in range(1, 5) for i in range(1, 7)]
RESULTS = {"pass", "partial", "fail", "na"}
BLOCKING = {"1.1", "3.2", "4.1"}

LEVELS = {
    "L1": "Level 1: capital allocation, insurance placement, board risk appetite",
    "L2": "Level 2: control prioritisation, scenario planning",
    "L3": "Level 3: screening, internal reporting",
    "NOT_SUITABLE": "Not suitable without remediation",
}


def tier(results):
    """Level for {check id: result}; partial and na count as not failed."""
    if any(results[c] == "fail" for c in BLOCKING):
        return "NOT_SUITABLE"
    sections = {s: [results[c] for c in CHECK_IDS if c.startswith(f"{s}.")] for s in range(1, 5)}
    passes = {s: "fail" not in r for s, r in sections.items()}
    mostly = {s: r.count("fail") <= 1 for s, r in sections.items()}
    if all(passes.values()):
        return "L1"
    if passes[1] and passes[4] and mostly[2]:
        return "L2"
    if mostly[1]:
        return "L3"
    return "NOT_SUITABLE"
