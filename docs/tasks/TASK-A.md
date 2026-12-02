# TASK-A — Trunk and Extraction Integration

- **Claim status** · CLAIMED by the project owner (confirmed 2026-12-02 on `feature/trunk` from `upstream/develop` at `2a330fb`)
- **Phases** · P03, P08, with accountable coordination of P12 and final release
- **Features** · X0–X8. Owns assembly of X0–X37 and delegates all other feature calculations to B/C.
- **Academic objectives** · Accountable for R02, R03, R04A and R04C. Supplies extraction and integration evidence for R01, R04, R04B and R05. [Requirement allocation](../team_preparation/task_allocation_matrix.md)

## Agent entry point

1. Confirm the claim and branch and open [TASK-A progress](progress/TASK-A.md). Read the [trunk feature block](../feature_spec.md#trunk-x0x8), [shared contract](../module_contract.md), [acceptance gates](../acceptance_criteria.md) and [decision register](../team_preparation/specification_decisions.md) entries affecting P03/P08. Manually read the common [skills](../agent_quickstart.md#manual-skill-loading), plus database-development for final DB integration.
2. Resume from the owner-accepted TA-04 checkpoint and the [M1 handoff](../logs/TASK-A-m1-handoff.md). TA-05 requires whole-team M1, accepted B/C registrations and separate authorization. Preserve the existing Hybrid/V2/V3 artifacts and sealed V3 holdout. Segmentation research is closed.
3. Inspect `src/tree_cbir/segmentation/trunk.py`, `src/tree_cbir/features/trunk.py`, `src/tree_cbir/extractor.py` and `src/tree_cbir/component_contracts.py` as the next subtask requires. Reuse the [synthetic fixture](../module_contract.md#isolated-development-and-verification) for TA-02 and TA-04, then hand off M1/M2 and coordinate final integration. Apply `AC-P03`, `AC-P08` and `AC-P12` without reopening known completed preparation work.

## Mission and starting point

Deliver a reproducible trunk observation and the canonical X0–X8 calculations. Integrate all five groups under one versioned extraction profile usable by both ingestion and queries. Coordinate the final integration regression and combine evidence supplied by all three packages.

The frozen AUTO hybrid remains the default in `segmentation/trunk.py`. The typed adapter and canonical X0–X8 math pass synthetic checks. X0–X3 remain invalid in the adapter, and X4–X8 depend on measurement evidence. The P08 orchestrator passes fixture tests with explicit component registrations. Production integration and real-image P03 acceptance remain pending. [Official interface](../module_contract.md) · [Current status](../status.md)

Reuse the typed Hybrid adapter, canonical feature calculator, shared component runner and P02 preprocessing at the authorized integration gate. Preserve the separate V3 trainer and experimental inference under `experiments/p03_v3` and `segmentation/trunk_v3.py`, along with the privately stored model and evidence. Its internal 96 region descriptors stay outside X0–X37.

AUTO hybrid achieved 4/6 usable on calibration and 3/12 on the independent qualitative set, below its 5/6 and 9/12 targets. Structural trim lost a calibration case. V2 iteration 10 underperformed hybrid on the independent V2 set (2/24 versus 4/24 usable). Wide, occluded and short trunks or competing background structure pose known risks. Keep datasets, rubrics and metric versions attached to every result. The owner closed V3 after one development comparison. Keep its train/validation evidence separate from independent acceptance and protect the sealed V3 holdout.

## Permitted paths and interfaces

| Scope | Permitted source and test paths |
| --- | --- |
| Trunk and extraction | `src/tree_cbir/segmentation/trunk.py`, new or existing `src/tree_cbir/segmentation/trunk_*.py`, `src/tree_cbir/features/trunk.py`, `src/tree_cbir/extractor.py` |
| Trunk experiments | `src/tree_cbir/segmentation/annotations.py`, `src/tree_cbir/segmentation/region_features.py`, `src/tree_cbir/segmentation/superpixels.py`, `src/tree_cbir/segmentation/superpixel_labels.py`, `src/tree_cbir/services/trunk_dataset.py`, `scripts/prepare_trunk_dataset.py`, `scripts/experiment_trunk.py`, `scripts/compare_trunk_quality.py`, `scripts/inspect_trunk_candidates.py`, `scripts/inspect_trunk_localization.py`, `scripts/inspect_trunk_refinement.py` |
| Coordinated shared files | `src/tree_cbir/models.py`, `src/tree_cbir/config.py`, `src/tree_cbir/component_contracts.py`, `src/tree_cbir/preprocessing.py`, shared `utils` files assigned to A, `pyproject.toml`, `requirements.txt`, `requirements-dev.txt`, `.python-version`, `tests/conftest.py` and `tests/unit/test_component_contracts.py` |
| Task validation and notes | `tests/unit/test_trunk_*.py`, `tests/unit/test_superpixels_and_region_features.py`, `tests/unit/test_extractor.py`, `tests/integration/test_end_to_end.py`, this task checklist, `docs/tasks/progress/TASK-A.md`, `docs/logs/TASK-A.md` and A's coordinated documents listed in the shared-file map |

Use the [shared-file map](../team_preparation/shared_file_ownership.md) for cross-task review. A owns shared interfaces and P01/P02 compatibility. Changes affecting B/C require their review. Proposed academic changes require owner approval. Request any production edits outside the paths above through the accountable task.

Trunk accepts canonical RGB and versioned configuration, returning `ComponentSegmentation[TrunkGeometry]` and X0–X8 `ComponentResult`. Provide mask, bbox, base and upper point, observed and expected heights, canonical width, centerline and independent measurement quality where available. P08 consumes registered component observations and produces `FeatureExtractionResult` with all five groups, diagnostics, validity and profile identity. Keep legacy `segment_trunk` and intentional fixture-only registration distinct from the production path. [Trunk feature definitions](../feature_spec.md#trunk-x0x8) · [Executable contracts](../module_contract.md) · [Decision register](../team_preparation/specification_decisions.md)

## Stage I — Independent development

- [x] **TA-01** Recover and record the hybrid baseline and artifact/version IDs. Use existing candidate and localization code as the first option. Inspect the frozen source/evidence via the audit and decide which production comparisons are meaningful on development data.
- [x] **TA-02** Implement canonical X0–X8 measurement on synthetic known masks. In particular, X7 is the median run count in the 15–60% basal band and X8 counts junctions in the lower trunk. Keep bark and expected-height-dependent values versioned and gate unresolved production semantics. Cover span, curvature, clipping, valid zero and rejection of unreliable metadata.
- [x] **TA-03** Bridge legacy trunk results into the shared types without promoting provisional expected height or legacy pixel-count widths. Compare hybrid against existing evidence and at most a justified bounded V3 continuation or other classical alternative. A candidate V3 classifier must be trained on group-owned development data, with no pretrained model, leakage or production ground-truth dependency. Compare behavior and confidence errors before proposing a switch. Keep the historic hybrid reproducible.
- [x] **TA-04** Implement the P08 orchestrator against passed-in or explicitly registered fake component observations. Use `synthetic_tree_factory` complete, missing, uncertain base, unreliable width, confirmed leafless and incomplete exclusions. Cover out-of-order delivery, failed component containment, version mismatch, finite invalid placeholders, X22 gating and context contamination. Publish the shared interface and tagged decisions for **M1**. [TA-04 interface and fixture evidence](../module_contract.md#p08-orchestrator-handoff-ta-04).

## Stage II — Integration

- [ ] **TA-05** Wire accepted B canopy/branch and C root/context output at M1. Check canopies still process missing trunk, branch reuses the canopy ROI, roots reject unreliable width for X22, and context exclusions reflect data provenance. Pin one feature profile and publish the actual extractor entry point, tests and compatibility changelog at **M2** for B ingestion and C queries.
- [ ] **TA-06** Evaluate P03 and representative integrated extraction on actual data after configuration freeze. Record mask/landmark accuracy where references exist, feature-valid coverage, failures and latency. Report synthetic math separately. Avoid selection against independent evidence and keep failed thresholds explicit.
- [ ] **TA-07** At M3/M4 combine B integrity and C evaluation evidence, verify same-profile ingest/query end to end, run integrated regression with configured PostgreSQL, and coordinate the release candidate and academic evidence index.

## Acceptance, evidence and handoff

- Apply `AC-X00`–`AC-X08`, `AC-Q-TRUNK`, `AC-P03`, `AC-P08` and the accountable `AC-P12` gate. The feature rows, phase gates and M1/M2/release completion rules are in the [acceptance criteria and Definition of Done](../acceptance_criteria.md). Use the [real-image protocol](../team_preparation/evaluation_protocol.md), including preserved AUTO benchmarks, and the [test tiers](../testing.md).
- Run `./.venv/Scripts/python.exe -m pytest -v tests/unit/test_component_contracts.py tests/unit/test_extractor.py` once the extractor tests exist, and run relevant trunk test files. Existing annotation/split tests may require local curated artifacts. Run the integrated suite with PostgreSQL when dependencies land. Synthetic acceptance covers exact X7/X8 and the other feature fixtures relevant to P03, stable 38 positions, finite placeholders and failure isolation. Trunk and extraction quality acceptance requires agreed actual-data thresholds and evidence separately.
- Record `docs/logs/TASK-A.md` with baseline and candidate provenance, algorithm rounds, commands, profile and split IDs, threshold approvals, separate numerical/segmentation results, integration limitations and links to immutable evidence. Provide P03/P08 measurements and diagram updates to the combined P12 report. Keep sealed labels and large/private artifacts in their designated storage.
- Handoff using package/status, completed `TA-*` IDs, changed paths, exact tests and results, artifact/profile/split IDs, decided and pending issues, milestone reached, and the next dependency. Stop after the scoped evidence is complete or a concrete blocker prevents further progress. Stop algorithm rounds at the shared cap or earlier on ineffectiveness. A `LIMITED` release needs owner review, including unresolved metrics and affected features.
- Use the [evidence layout](../acceptance_criteria.md#evidence-layout) and [task handoff template](../templates/task_handoff.md). Keep formula, segmentation quality and end-to-end statuses separate in the combined P12 record.
- After claiming, branch `feature/trunk` from the approved `develop` baseline. Use scoped commits and PRs against `develop`, separating shared contracts, P03/P08 and release wiring where practical. Follow the [Git and PR workflow](../team_workflow.md#claim-and-branch-workflow). A coordinates integration and release, with B/C reviewers for affected contracts.
