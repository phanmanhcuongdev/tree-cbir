# Status

**DEVELOPMENT FROZEN · 04/12/2026.** The [academic release](academic-release.md) corresponds to Báo cáo 2. The historical records below describe prior development and verification.

## Redesign

The owner-authorized `codex/data-driven-redesign` branch preserves `d8ef9db` and adds the 108-position [spatial-gradient profile](feature_spec.md#spatial-gradient-108-v1), a PostgreSQL schema dedicated to its snapshots, exact ranking and the corresponding Streamlit mode. The technical corpus is 507 candidates, with 505 stored gallery rows and two separate functional queries. See [design evolution](design-evolution.md) and `outputs/redesign` in the parent workspace for frozen comparisons and query evidence. The [manual acceptance guide](manual-acceptance.md) and [algorithm explanation](algorithm-explanation.md) cover the explainability mode. Academic corpus eligibility, unseen external testing and owner acceptance remain open.

## Historical Stage I

Stage I TASK-A handoff, 2026-12-02. See the [task index](tasks/README.md), [M1 handoff](logs/TASK-A-m1-handoff.md) and [official module contract](module_contract.md).

| Area | Verified status |
| --- | --- |
| P01/P02 | Accepted. The canonical RGB preprocessing produces 768 × 1024 images and the accepted 507-image candidate corpus is handled outside Git. |
| TA-01–TA-04 | Owner-accepted in their recorded scopes. This includes baseline recovery, synthetic formula and validity, the typed Hybrid adapter, and fixture orchestration. |
| P03 | **PARTIAL.** Hybrid AUTO iteration 03 remains the default. Its historical quality results missed both targets (4/6 versus 5/6 calibration and 3/12 versus 9/12 independent review). The typed adapter currently leaves X0–X3 invalid. X4–X8 depend on the quality of each observation. |
| V3 | Closed after one development-only round. Mean IoU improved on validation, but usable masks stayed at 2/14 and two Hybrid-usable thin cases regressed. Experimental code and the private model/evidence are preserved. |
| P08 | **PASS on synthetic fixtures.** The orchestrator and shared result types are implemented. Accepted B/C providers, production profile and integrated production acceptance are pending. |
| M1 / TA-05 | TASK-A interface ready for handoff. Whole-team M1 **PENDING**. B/C progress is unverified from upstream. TA-05 has not started. |
| Production gates | A01/A02/A24/A25 remain open. LIMITED has not been approved. B/C phases and P12 await provider, extraction, gallery and retrieval evidence at their respective gates. |

The [TASK-A log](logs/TASK-A.md) records exact test outcomes, status distinctions and evidence provenance. Data or model archives require the [authorized artifact workflow](dataset_setup.md).
