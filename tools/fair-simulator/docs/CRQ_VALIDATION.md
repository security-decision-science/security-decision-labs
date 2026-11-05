# CRQ Validation – Self-Assessment

The engine assessed against the **CRQ Vendor Validation Checklist**: 24 checks in four sections, adapted from model risk management practice (SR 11-7, PRA SS1/23) to ask *how would we know whether this model is good enough for the decision it is meant to support?* The same checklist is used for commercial CRQ platforms.

- **Result: Level 2**, suitable for control prioritisation and scenario planning.
- **Not Level 1:** no independent validation (3.5) and no calibration against observed loss data (3.6).
- **Assessed by the author:** a starting point for review, not a substitute for it.

Record, with the notes and evidence for every check: `validation/crq_assessment.json`. **Evidence report:** `python validation/make_report.py` runs the tests each check cites, recomputes the level with the scoring rules (`validation/scoring.py`) and writes a report tied to the engine version and git commit; each release's report is attached to its GitHub release.

## 1. How to Read the Result

The checklist doesn't give pass/fail overall; it says which decisions a model can support:

| Level | Decisions | What it takes |
|---|---|---|
| 1 | Capital allocation, insurance placement, board risk appetite | All four sections, including independent validation |
| 2 | Control prioritisation, scenario planning | Sections 1 (transparency) and 4 (uncertainty); Section 2 at most one fail |
| 3 | Screening, internal reporting | Section 1 at most one fail |
| Not suitable | None without remediation | A blocking check fails, or a check is unanswered |

**Blocking checks** decide on their own: 1.1 (input→loss mapping explained), 3.2 (outputs move in the expected direction and magnitude), 4.1 (ranges, not only point estimates). The engine passes all three, each backed by automated tests.

**Per check:** pass; partial (counts as not failed; the note says what is missing); fail; na (doesn't apply; counts as not failed). Read "na" carefully: here it marks checks about data the engine doesn't contain, which moves the question to your inputs (§3).

## 2. The Assessment

**Pass (16):** 1.1–1.5, 2.4, 2.6, 3.1, 3.2, 3.4, 4.1–4.6.

| Check | Result | Why |
|---|---|---|
| 1.6 Secondary losses | partial | Per event with probability SLEF, but one SLEF for all secondary forms (LIMITATIONS §4) |
| 2.1 External loss data | na | None used; IRIS benchmarks are reference only |
| 2.2 Data currency | na | No calibration data |
| 2.3 Censoring & truncation | na | No insurance data; stated for users (LIMITATIONS §2) |
| 2.5 Telemetry | na | Out of scope (LIMITATIONS §1) |
| 3.3 Version control | partial | Versioned; partial until releases are tagged and installable |
| 3.5 Independent validation | fail | None yet |
| 3.6 Calibration against observed data | fail | No study comparing outputs with observed loss data |

## 3. What the Result Does and Does Not Say

**It says** the engine is transparent and reproducible, reports its uncertainty, and its math does what the documentation says (tested against an exact computation, for direction and magnitude).

**It doesn't say your numbers are right.** Every input is yours, and the "na" checks become your questions: where do the ranges come from and how current are they; how did you allow for under-reporting, deductibles and policy limits (LIMITATIONS §2); would someone else, with the same evidence, give similar ranges?

**It isn't independent.** The checks are concrete and the evidence is public, so anyone can redo the assessment; that is how 3.5 would pass.

**Level 2 means** compare and prioritise: which controls, scenarios and inputs matter most. Not the sole basis for capital, insurance limits or risk appetite without independent review of the model and your inputs.

## 4. How It Stays Current

`tests/test_crq_checks.py` fails if a check is missing or has an unknown result, if the assessment cites a document or test that doesn't exist, or if the stated level isn't what the scoring rules give. It also holds the evidence tests for checks 2.6, 3.1, 3.2, 3.3, 3.4, 4.1 and 4.5. A change that affects a check updates `validation/crq_assessment.json` and this page in the same commit.
