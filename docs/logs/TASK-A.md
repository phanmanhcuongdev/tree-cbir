# TASK-A log

## 2026-12-02 — Claim and TA-01 recovery checkpoint

The project owner personally confirmed the TASK-A claim and authorized `feature/trunk` from `upstream/develop` at `2a330fbfa54a05f4e49086652c3b51e17f535589`. The feature worktree and original research workspace were kept separate. Overall status: **PARTIAL**, Stage I before M1. This checkpoint covers assignment, provenance and planning. Algorithm rounds used in this task: **0**. Scope: task index, TASK-A checklist, progress and this log.

### Source and algorithm history

- **Pre-AUTO.** Keep `outputs/trunk/p03_1` candidate inspection, `p03_2_localization` localization, `p03_2` refinement and `p03_2_quality_fix` before/after comparisons as diagnostic history. The six early masks marked reliable in `p03_2/refinement_summary.json` describe detector statuses. The later reference-based benchmark is the basis for the usability counts.
- **AUTO Hybrid.** Entry point `segment_trunk(rgb, method="hybrid")` is the default in the current tree. It uses candidate/coarse scoring, paired bilateral Lab boundary traces when supported and otherwise linked band tracking with two corridor-constrained GrabCut iterations. AUTO baseline, base-priority, standalone bands, Hybrid and structural trim scored respectively **1/6**, **3/6**, **0/6**, **4/6** and **4/6** usable, with mean IoU **0.265**, **0.405**, **0.381**, **0.621** and **0.659**. Freeze iteration 03 as comparator. It marked zero unsuitable calibration masks reliable. Iteration 04 regressed recall for a previously usable case. The separate 12-image qualitative review yielded **3 usable, 5 partial, 4 failed**. Both original thresholds (**5/6** and **9/12**) were missed. Historical median processing times were **2.99 s** on calibration and **3.30 s** on independent images, excluding I/O and rendering. Main failure modes include wide or short exposed trunks, occlusions, canopy/background structures and overreach into branches.
- **V2.** Keep the Hybrid prior and the experimental `method="v2"` entry point (iteration 10). It adds ground proposals, connected-component selection, bole profile/corridor recovery, crown/branch termination and measurement diagnostics. A/B development usability rose from **4/6 and 1/12** for Hybrid to **5/6 and 5/12** for iteration 10. On independent C, Hybrid **4/24** and **1** incorrectly reliable versus V2 **2/24** and **2**, despite mean IoU **0.322 → 0.334**. Retain V2 for historical comparison. V2 C has already been evaluated and 22 of its images entered V3 training. The V2 C result and AUTO contact-sheet review use different data/rubrics.
- **V3 (P03-FINAL).** Reuse the annotation/rasterization utilities, leakage guards, SLIC, region labels, feature export and 96 handcrafted descriptors (color, texture, gradients/edges, geometry and spatial context). The checkpoint is **Prompt 1/5, dataset and feature engineering**. Curated 54 annotations, with 52 usable for development. Split is **38 train / 14 val / 24 frozen test / 2 excluded / 429 unused**. Four SLIC settings reached mean oracle IoU **0.6811 / 0.7418 / 0.7961 / 0.8176**. Selected `slic_3000_c10` (3,000 target segments, compactness 10, sigma 0.8), below the historical oracle target **0.85**, with thin/wide oracle IoU **0.7724 / 0.8960**. Oracle metrics use annotations and describe the partition's representational limit. Exports are **99,694 × 96** and **36,633 × 96**, with roughly **39:1** and **53:1** negative-to-positive imbalance and per-image weighting available. Inventory and source search identified no V3 trainer, fitted weights, inference backend, or comparable supervised result. The 96 descriptors are internal to segmentation. The retrieval vector remains 38-dimensional.

[Historical audit and V2 iteration table](../team_preparation/repository_audit.md) · [AUTO summary](../../outputs/trunk/p03_2_auto/final_summary.md) · [Evaluation protocol](../team_preparation/evaluation_protocol.md)

### Recoverable assets

All paths below are relative to the legacy workspace unless indicated. `Get-FileHash -Algorithm SHA256` confirmed the hashes below. The clone contains tracked AUTO metadata, the legacy experiment runners and the source/test modules required for Stage I. The 41 selected P03/P08 Python source, runner and test files were byte-identical across the worktrees. All 13 V2 source hashes also matched its freeze config.

| Asset | Path / SHA-256 |
| --- | --- |
| AUTO iteration 03 config | `outputs/trunk/p03_2_auto/iteration_03/config.json` · `be1a1bb2a549f4a04b6ffba135b53398dd9beabd1a7f3310f2d69a889e9ab515`. It pins method `hybrid` and the original reference/snapshot. |
| AUTO six-file frozen source | `outputs/trunk/p03_2_auto/experiment_source_snapshot.zip` · `4c6bacd15156d65d24e8a2386d45d6c9c870c0a257d2cd925717f965c9bdd0e0`. The historical `trunk.py` differs from current source. Use that archive plus support files from the legacy checkpoint for exact replay in isolation. Archived command: `.venv/Scripts/python.exe scripts/experiment_trunk.py iteration_03 --method hybrid`. Keep the existing iteration output frozen. |
| V2 final iteration 10 | `outputs/trunk/p03_2_v2/final/source_snapshot.zip` · `dbe4f89f93aa097d35ebd815d4136a49d6ea6f19226df67a3262c327d21c2fd1`. See adjacent `best_configuration.json` and independent validation summaries for baseline/iteration 10. |
| Legacy recovery | `outputs/evaluation/team_preparation_01/pre_audit_checkpoint.zip` · `4e11e8ea5fb9433a9b182cd942e702b5904c0e1f4693299ee566b08bf36697a8`. Base `4dd1f550b41c02a169ae98d52e807cbd38b46ddd`. V3 pre-work snapshot `outputs/trunk/p03_final/00_pre_p03_final_snapshot/working_tree_snapshot.zip` · `6c0d53cab59556c48427b7053b5da3f2570cd89943637622ce0e7f661fea823d`. |
| DATA-STD | `outputs/evaluation/team_preparation_07/artifacts/data-std-507.zip` · `e1662da9ce7c8db25be5a957842793d42a760a9c1ee16b07d31350ee571524bd`. 507 standardized JPEGs also present in legacy workspace. |
| P03-DEV | `outputs/evaluation/team_preparation_07/artifacts/p03-development-evidence-r2.zip` · `e994c547516414b7128a2ac0ddf0734857225d32de801482844b6194cc4c2c6f`. Dev annotations, comparable evidence and schema. |
| P03-FEATURES | `outputs/evaluation/team_preparation_07/artifacts/p03-v3-train-val-features.zip` · `6d4ebaa0c7c8d2cdaaa89781ec99d030ae360d2cf0d3c54875a893c8b70bb735`. Both live NPZ hashes match [the artifact manifest](../team_preparation/artifact_manifest.csv). |
| P03-SEALED | `outputs/evaluation/team_preparation_07/artifacts/p03-v3-frozen-split.zip` · `c44f1cb37db821ffcaa384a31b3cd8d8ef9241464bb629ba7abb7cd49de140ad`. Checksum only. The archive is split metadata, with no test masks or feature arrays. |

The private bundles remain in the old workspace. For authorized real-image replay, restore DATA-STD and P03-DEV via `scripts/restore_handoff_artifact.py` and verify the dataset via `scripts/verify_dataset.py`. Restore P03-FEATURES only if the V3 comparison proceeds. The holdout custodian must verify exposure and independently reviewed labels/landmarks before evaluation. The frozen identity manifest alone provides no measurement reference.

### Canonical gaps and acceptance

| Criterion | Current implementation and remaining work |
| --- | --- |
| `AC-X00` | Inclusive mask height is reusable. Legacy provisional `0.6 × image height` requires an A01-approved estimator and clipping/support rules. Test finite positive expectation, raw ratio above 1 with diagnostics, confirmed absence yielding valid 0, and unknown as invalid. A missing X0 operand currently suppresses all features. |
| `AC-X01`–`AC-X03` | Prototype takes OpenCV HSV medians. Test proposed float D65 Lab medians, neutral valid zero and rejection of unreliable/contaminated masks. Freeze the conversion, minimum support and representation after A02 approval. |
| `AC-X04` | Prototype computes coordinate span on up to 20 sampled rows. Use all supported nonempty rows with the canonical span and preserve meaningful zero. `trunk_measurements.py` uses sampled foreground pixel counts for legacy width and a median foreground center, which must not be promoted to the canonical width/centerline. Require positive measured canonical width for X22. |
| `AC-X05`–`AC-X06` | Reuse OLS geometry. Use one outer-bound midpoint per supported row. Require two distinct rows for angle and three for curvature, separation of clipping/row support and valid zero on vertical/straight fixtures. |
| `AC-X07` | Current median uses full-height sampling. Compute exact unrounded median across supported nonempty rows of the closed 15–60% basal band measured upward from a reliable base. |
| `AC-X08` | Current lower-half neighbor count collapses to a binary flag. Use whole-mask graph with A07 adjacency, merge connected degree ≥3 junction candidates under A08 and count lower-half centroids. Test no junction, more than one and crossings of the lower-half boundary. |
| `AC-Q-TRUNK`, `AC-P03` | Historical Hybrid shortfall stands. Need separate approved real masks/landmarks, visibility and clipping cases, incorrect-reliable counts, feature validity/raw operands, timing, failure overlays and a reproducible method/profile decision. A24 governs new gates. |
| `AC-P08`, `AC-P12` | The shared assembler and fixture support exist. `extractor.py` is a placeholder. Production orchestration, version-compatible ingest/query, measured extraction coverage and release regression remain pending. |

[Feature specification](../feature_spec.md#trunk-x0x8) · [Acceptance criteria](../acceptance_criteria.md) · [Decision register](../team_preparation/specification_decisions.md) · [Module contract](../module_contract.md)

### Verification in this checkpoint

- From the new worktree, used the legacy `.venv/Scripts/python.exe` (CPython 3.14.3) with `PYTHONPATH=<feature-worktree>/src` and `PYTHONDONTWRITEBYTECODE=1`. Verified the import resolved to the new worktree.
- `python -m pytest -q -p no:cacheprovider tests/unit/test_component_contracts.py tests/unit/test_trunk_candidates.py tests/unit/test_trunk_localization.py tests/unit/test_trunk_refinement.py tests/unit/test_trunk_v2.py tests/unit/test_superpixels_and_region_features.py tests/unit/test_trunk_annotations_and_splits.py` → exit **1**, **43 passed, 2 failed in 17.24 s**. Both failures were `FileNotFoundError` for private `outputs/trunk/p03_2_v2/references/A.json`. Status of these artifact-dependent checks in the clean worktree: **BLOCKED**. The split guard also requires the versioned inputs listed above and authorized split access.
- From the legacy workspace with its own source and interpreter: `python -m pytest -q -p no:cacheprovider tests/unit/test_trunk_annotations_and_splits.py::test_annotation_rasterization_and_dimensions` → exit **0**, **1 passed in 0.78 s**. No holdout inference, real-image benchmark rerun or PostgreSQL test was executed.

### Completion plan

1. **TA-02, next.** Reuse `synthetic_tree_factory`, geometry utilities and the legacy implementation as a reference. Build independent expected-value tests for AC-X00–AC-X08 and per-feature invalidity. Keep Lab and expected height supplied explicitly in fixtures while A01/A02 are open. Separate numerical features from semantic labels and preserve legacy replay behavior.
2. **TA-03.** Adapt the existing Hybrid `TrunkSegmentation` to `TrunkGeometry`, tracking measured/estimated/unreliable provenance independently. Use canonical width and geometry. Preserve the Hybrid profile. If a comparison is warranted after development replay, start with one bounded V3 candidate using the existing train/val exports and image-level splits. Compare on the same development validation images by usability, landmarks, incorrect-reliable counts, coverage and latency. Retain V2 as historical evidence. Stop if the comparison offers no viable improvement, with a total cap of three meaningful additional rounds.
3. **TA-04 (M1).** Build the explicit fixture-driven extractor around `run_component` and `assemble_feature_groups`. Verify 38 finite ordered values, bool validity, version mismatch, partial/failure isolation, X22 and context guards. Coordinate contract changes with consumers.
4. **TA-05/06 (M2).** Once B/C supply accepted registrations, wire them without changing their calculation scope. Freeze the shared profile and evaluation protocol, secure required owner decisions (A01/A02/A24/A25 as applicable), and run P03 and integrated extraction on versioned real evidence. Keep fixture results, segmentation quality and integrated results separate. Only an explicit owner decision may accept a `LIMITED` profile.
5. **TA-07 (M3/M4).** Receive B's gallery/fit and C's retrieval/demo evidence, verify same-profile ingest/query with PostgreSQL, and complete the joint P12 release evidence.

## 2026-12-02 — TA-02 synthetic formula checkpoint

The project owner accepted TA-01 and authorized TA-02. Code checkpoint `d80e6ce238dd40ae7857604ca4cff781564f65e2` is based on TA-01 `2aac95a` in `feature/trunk`. Evidence run `ta02-synthetic-2026-12-02` used deterministic masks and the shared canonical-grid fixture. Segmentation improvement rounds used: **0**.

`measure_trunk_features` accepts an observed bool mask, optional RGB, explicit measurement-family evidence, an optional expected height and an explicitly selected bark candidate. It returns nine raw float64 values in canonical order, nine bool flags and per-feature invalidity reasons. A false validity flag has a finite zero placeholder. Real zero can carry true validity. The observer supplies trust for clipped/occluded measurements and optional row support. An empty mask requires trustworthy confirmed absence and a valid expected height for X0. A missing or bad X0 estimate leaves the other families independent. The local Report 1 export §2.1.2–2.1.3 was cross-checked against the canonical specification, A01–A08, A20 and the acceptance matrix.

The historical positional `extract_trunk_features(rgb, mask, expected_height)` remains available to V2 replay. Its AST matched the TA-01 checkpoint apart from the new docstring. The legacy HSV result is covered by regression. The Lab candidate is `lab_d65_median_v1`, selected only by explicit input. There is no new production profile or estimator decision.

| Feature | Formula and replaced prototype behavior | Independent fixture expected → actual with validity |
| --- | --- | --- |
| X0 | Inclusive observed height divided by the trusted estimate in px. Keeps ratios above 1. The old early return tied the full vector to expected height. | 30/50 → 0.6, true. 75/50 → 1.5, true. Confirmed absence → 0, true. Unknown or invalid estimate → 0, false. |
| X1 | Median D65 Lab L* on mask pixels. The legacy channel was OpenCV HSV H. | In-mask [20,40,80] → 40, true. Green D65 reference 87.735 → 87.738037109375, true. |
| X2 | Median signed Lab a*. The legacy channel was HSV S. | In-mask [−5,0,8] → 0, true. Green reference −86.183 → −86.1875, true. |
| X3 | Median signed Lab b*. The legacy channel was HSV V. | In-mask [−3,5,11] → 5, true. Blue reference −107.860 → −107.859375, true. |
| X4 | Median outer coordinate span divided by image width. Uses all supported nonempty rows and corrects the legacy exclusive stop and 20-row cap. | Spans 2/4/8 at width 10 → 0.4, true. One column → 0, true. Unsupported rows → 0, false. |
| X5 | Absolute OLS slope angle in degrees on outer-bound midpoints with two distinct supported rows. The old fit used sampled rows and exclusive run ends. | Inclined and mirrored → 45°, true. Vertical → 0°, true. One row → 0, false. |
| X6 | RMS residual from the same OLS fit divided by inclusive height. Requires three supported rows and reliable height, where the old implementation accepted two rows. | sqrt(2)/3 → 0.471404520791032, true. Straight → 0, true. Two rows or unreliable height → 0, false. |
| X7 | Median maximal continuous foreground runs in the closed 15–60% band from the measured base. The old median sampled the full height. | Boundary runs 1 and 2 → 1.5, true. Single/two separated stems → 1/2, true. No supported basal rows → 0, false. |
| X8 | Full trunk skeleton, A07 graph edges and merged degree ≥3 clusters, then an A08 centroid filter on the lower half. Replaces the cropped binary flag. | Two lower clusters and one upper → 2, true. Thick straight stem → 0, true. Untrusted topology → 0, false. |

Exact mathematical Lab medians use injected converted samples. OpenCV float conversion also passed real sRGB swatch checks with separate 0.05 absolute tolerance for saturated swatches. Black and white neutral axes are zero at 1e-9 tolerance. In-mask white measured [100,0,0]. Additional assertions cover malformed masks and row metadata, NaN/Infinity, quotient overflow, missing RGB or profile, clipping, occlusion, disconnected supports, an X8 cluster spanning the half boundary and diagonal links without corner shortcuts.

### TA-02 verification

Commands ran from the new worktree with the legacy CPython 3.14.3 venv, `PYTHONPATH=<feature-worktree>/src` and `PYTHONDONTWRITEBYTECODE=1`. The import path resolved to the new worktree. NumPy 2.5.5, OpenCV 4.14.0, scikit-image 0.26.0, Ruff 0.17.6.

| Command | Result |
| --- | --- |
| `python -m pytest -q -p no:cacheprovider tests/unit/test_trunk_features.py` | Exit 0, 44 PASS in 0.58 s. |
| `python -m pytest -q -p no:cacheprovider tests/unit --deselect=tests/unit/test_trunk_annotations_and_splits.py::test_annotation_rasterization_and_dimensions --deselect=tests/unit/test_trunk_annotations_and_splits.py::test_curated_dataset_splits_disjoint_and_complete` | Exit 0, **99 PASS**, including the 44 new cases, **0 FAIL**, **0 SKIPPED**, **2 deselected and BLOCKED** for artifact-dependent verification, in 17.94 s. Both cases had missing private annotations at TA-01 and the split test also needs controlled split access. |
| `python -m ruff check --no-cache src/tree_cbir/features/trunk.py tests/unit/test_trunk_features.py` | Exit 0, all checks passed. |
| `python -m ruff format --check --no-cache src/tree_cbir/features/trunk.py tests/unit/test_trunk_features.py` | Exit 0, both files already formatted. |
| `git diff --check` and staged diff check | Exit 0. |

Changed code paths are `src/tree_cbir/features/trunk.py` and `tests/unit/test_trunk_features.py`. This evidence also updates `docs/tasks/TASK-A.md`, `docs/tasks/progress/TASK-A.md` and this log. Private archives and the frozen holdout stayed unopened. No database run or real-image quality evaluation was part of TA-02.

### TA-02 handoff

- **PASS for the TA-02 mathematical layer** of AC-X00–AC-X08. Synthetic input/evidence and legacy regression are ready for TA-03.
- **P03 remains PARTIAL.** The historical AC-Q-TRUNK misses stand. Real-image replay requires authorized DATA-STD and P03-DEV restore, and independent verification requires approved references and A24 protocol. AC-P08 and AC-P12 remain pending.
- **Production decisions remain open.** A01 selects and validates expected-height estimation. A02 approves the bark representation. A05/A07/A08/A20 production support, clipping and topology calibration remain to be established. A25 applies to production semantic/profile deviations, and A24 to final quality and protocol. No owner approval for these decisions was inferred from authorizing TA-02.
- **Next checkpoint is TA-03.** The bridge can reuse the measurements and map Hybrid geometry/quality explicitly. Preserve the legacy width/height provenance and treat unavailable canonical operands as invalid. Await authorization for the next implementation step.

## 2026-12-02 — TA-03 Hybrid component checkpoint

The project owner accepted TA-02 for synthetic formula/validity and authorized TA-03 from `b8ec066`. Code checkpoint `6d371160269b78a546288f540540f81395031219`, branch `feature/trunk`, baseline `2a330fb`. Evidence run `ta03-hybrid-contract-2026-12-02`. Stage I before M1. Segmentation improvement rounds used: **0**.

### Interface and quality policy

- `segment_hybrid_trunk(rgb: RGBImage) -> ComponentSegmentation[TrunkGeometry]` accepts canonical RGB uint8 (1024, 768, 3) and calls the legacy frozen `segment_trunk(..., method="hybrid")`. It supplies the bool `trunk` mask and typed geometry. Backend exceptions propagate from this observation-only function.
- `extract_hybrid_trunk(rgb: RGBImage) -> ComponentResult[TrunkGeometry]` invokes the same path once through `run_component` and measures X0–X8 with the TA-02 `measure_trunk_features`. The nested `segmentation` observation can be reused by a caller. Backend exceptions become `FAILED` with their type and no mask/geometry. Invalid mask or inconsistent backend status is rejected with a specific reason. Uncertain empty predictions keep an explicit empty mask and never assert confirmed absence.
- The version is `AlgorithmVersion("trunk-hybrid-auto", "iteration-03", config_version)`. This run used `ta03-canonical-geometry-v1-a01-a02-pending+opencv-4.14.0+numpy-2.5.5+skimage-0.26.0`. Feature invalidity and geometry provenance are separately recorded. The legacy nominal height stays in segmentation diagnostics. Expected height and bark color remain unavailable, and X0–X3 stay invalid in this profile.
- Geometry measures the visible mask box and uses the same inclusive horizontal bounds for the TA-02 feature math and the adapter. Width is the median outer coordinate span in px. Centerline samples are outer midpoints with subpixel x. Base and upper preserve legacy landmarks only after in-grid and foreground row checks. An in-grid point with weak evidence is `UNRELIABLE`. Missing or malformed points are `UNAVAILABLE`. Reliable observed height needs both supported endpoints. A clipped side conservatively invalidates width/centerline and removes touched rows from basal sampling. A mask row gap preserves visible rows and endpoint span when supported, while disabling X8 because undetected connections could affect the full-mask graph. These trust rules are provisional pending real-data calibration.
- For B, measured bbox and upper/centerline can inform a canopy ROI. Expected height is unavailable, and uncertain or missing geometry requires an independently supported ROI under B's contract. For C, measured base and positive measured span are available to a root ROI strategy when supported. A base failure can leave width measured. That width alone supplies the denominator constraint for X22, while root ROI confidence remains the producer's responsibility. The shared assembler accepted X22 with measured width 23 px and invalidated it for uncertain, side-clipped and zero widths. No B/C ROI algorithm or shared type changed.

### Synthetic verification and replay

Commands ran from the feature worktree using the legacy CPython 3.14.3 venv, `PYTHONPATH=<feature-worktree>/src` and `PYTHONDONTWRITEBYTECODE=1`. Ruff 0.17.6. Test fixtures covered reliable/partial/uncertain/failed output, weak and nonfinite confidence, occlusion, both types of clipping, bad shape/dtype, bad/missing landmarks and bbox, profile identity, JSON diagnostics, X22 assembly and actual Hybrid replay on a canonical synthetic RGB input.

| Command | Result |
| --- | --- |
| `python -m pytest -q -p no:cacheprovider tests/unit/test_trunk_component.py tests/unit/test_trunk_features.py tests/unit/test_component_contracts.py` | Exit 0, **82 passed** in 3.27 s (24 new adapter, 44 TA-02 and 14 shared contracts). |
| `python -m pytest -q -p no:cacheprovider tests/unit --deselect=tests/unit/test_trunk_annotations_and_splits.py::test_annotation_rasterization_and_dimensions --deselect=tests/unit/test_trunk_annotations_and_splits.py::test_curated_dataset_splits_disjoint_and_complete` | Exit 0, **123 PASS, 0 FAIL, 0 SKIPPED, 2 deselected and BLOCKED**, 17.30 s. The two cases need private development annotations and controlled split access for the latter. |
| `python -m ruff check --no-cache` and `python -m ruff format --check --no-cache` on the four changed Python files | Exit 0 for both. |
| `git diff --check` and staged diff check | Exit 0. |
| `git diff --exit-code b8ec066 -- src/tree_cbir/segmentation/trunk.py src/tree_cbir/segmentation/trunk_measurements.py experiments/p03_v2` and AST comparison of `extract_trunk_features` | Exit 0. Frozen backend, legacy measurement/replay paths and the historical HSV function are preserved. |

Actual Hybrid on the shared synthetic RGB scene produced the same mask through the adapter and direct backend call. Evidence probe found 8,808 mask pixels, bbox (372,453,24,367), base (384,819), upper (384,453), measured height 367 px and width 23 px. State was `RELIABLE_DETECTION` under the heuristic, expected height was unavailable, and only X4–X8 were valid. This is component path evidence on synthetic input. P03 real-image evidence remains historical.

### Production proposals pending owner approval

- **A01 expected height.** Evaluate a projected bole extent `y_base − y_bole_top + 1` in image px. Use a visible supported base and independently corroborated upper bole/crown attachment from a trunk-first RGB boundary and crown-transition cue. A canopy hint is eligible only if it has a validated trunk-independent source, avoiding feedback between canopy ROI and expected height. Keep expected endpoint provenance separate from the top of the observed mask. If an endpoint is occluded, clipped or ambiguous, abstain until a bridge/extrapolation policy has independent validation for that condition. Compare on authorized development images with independently reviewed complete-bole landmarks. Report endpoint/extent MAE, signed error, measured coverage and incorrect-reliable rate by visibility, including real occlusion and clipping. Use controlled masking of visible trunks to test denominator stability as a supplemental check. Keep the old `0.6 × H_image` as a historical comparator. Approve the support and error/coverage policy before enabling X0.
- **A02 bark color.** Evaluate the TA-02 D65 float Lab channel-median profile on reliable bark pixels. Freeze the RGB/255 preprocessing, converter versions and mask-support policy. The synthetic tests verify neutral zero chroma and signed axes. Use authorized development cases across pale/dark, warm/cool, light/shadow and vegetation leakage. Compare against independently reviewed bark-only regions and measure channel error/stability, invalid coverage and sensitivity to mask contamination. Calibrate the minimum support and leakage policy separately from semantic color labels. Approval would require a new stored profile with matching re-extraction for ingestion and queries. Legacy HSV evidence remains reproducible.
- **V3 review.** Hybrid's historical targets are still missed (AUTO 4/6 calibration and 3/12 independent). V2 iteration 10 fell from Hybrid 4/24 to 2/24 usable on historical C, with incorrectly reliable results rising from one to two. V3 has 38 train/14 validation images and existing 96-feature NPZ files, but class imbalance is roughly 39:1/53:1 and the SLIC oracle is 0.8176 overall and 0.7724 on thin trunks. Those oracle scores describe a partition ceiling and do not measure a trained classifier. A single bounded development comparison is feasible if authorized. Start with an image-aware class-weighted classical classifier on the existing train export and compare assembled masks against Hybrid on the same validation images. Predeclare usability, endpoint errors, incorrectly reliable rate, coverage and latency. Stop if there is no viable gain, and exclude the old C and V3 frozen test from any independence claim based on development tuning. No V3 training, benchmark rerun or sealed holdout access occurred.

### Handoff

TA-03 bridge and contract verification **PASS** on synthetic coverage. P03 remains **PARTIAL**. Real-image replay requires authorized DATA-STD and P03-DEV in the worktree, and independent assessment requires reviewed references, custodian control and A24. A01, A02 and applicable A25 production decisions remain pending, with support and topology calibration still required under A05/A07/A08/A20. AC-P08 and AC-P12 are pending. Checkpoint is ready for TA-04 with explicit fixture registrations, profile IDs and the shared assembler. Implementation stops at TA-03.

Code paths: `src/tree_cbir/segmentation/trunk_component.py`, `src/tree_cbir/features/trunk.py`, `src/tree_cbir/utils/geometry.py`, `tests/unit/test_trunk_component.py`. Checklist, progress and this log are checkpointed separately.

## 2026-12-02 — TA-04 extractor orchestration and M1 interface handoff

The project owner accepted TA-03 for Hybrid integration with the shared contract on synthetic data and authorized TA-04 from `7c4788e`. Code checkpoint `2f6e4555d9e39a2853249347116e114f99ad3c0d` on `feature/trunk`, baseline `2a330fb`. Evidence run `ta04-p08-synthetic-2026-12-02`. P03 remains **PARTIAL**. No real-image quality claim or segmentation improvement round was added.

### Implementation and interface

- `extract_features(rgb, *, profile, registrations=(), component_results=(), metadata=None)` validates canonical prepared RGB and runs explicit registrations once each in dependency order. Trunk feeds canopy, branch and root. Canopy feeds branch with the chosen mask, ROI quality and provenance. The four tree observations feed context. Optional metadata and typed segmentation observations travel by reference. Missing observation is distinct from failed, uncertain and confirmed absent. Precomputed results are fixture-only.
- Reuses `run_component` and `assemble_feature_groups`. Failed groups and invalid dimensions do not erase independent values. Checks returned shape, order, masks, containment, finite valid values and exact version pins. Runtime nonfinite placeholders from invalid dimensions become finite zero + false. Returned extraction profiles carry deterministic kind-specific identities and immutable pins. The appended optional field preserves legacy direct result construction.
- Branch declares the actual ROI in `BranchGeometry.canopy_roi_used`. X17 requires pixel equality with the measured canopy ROI. A branch mask outside the declared ROI is rejected. Independently corroborated measured topology can retain X18–X19 if the area denominator is unavailable. X20 and X24 check root/trunk geometry prerequisites. The shared X22 guard requires a positive measured width. Context invalidity is per region when independent exclusions are incomplete, and shared assembly rejects tree overlap for the entire context group.
- The fixture wiring example, profile contract, invocation and producer handoff are in [the module contract](../module_contract.md#p08-orchestrator-handoff-ta-04). Two compatible optional branch geometry fields and one result profile field are added to the shared types. B/C component algorithms and the frozen Hybrid backend were outside the code diff.

### Verification

Commands ran from the feature worktree using the legacy CPython 3.14.3 venv, `PYTHONPATH=<feature-worktree>/src` and `PYTHONDONTWRITEBYTECODE=1`.

| Command | Result |
| --- | --- |
| `python -m pytest -q -p no:cacheprovider tests/unit/test_extractor.py tests/unit/test_component_contracts.py tests/unit/test_trunk_features.py tests/unit/test_trunk_component.py` | Exit 0, 120 PASS in 4.19 s. Includes 38 new extractor cases, 14 contract cases, 44 TA-02 cases and 24 TA-03 cases. |
| `python -m pytest -q -p no:cacheprovider tests/unit --deselect=tests/unit/test_trunk_annotations_and_splits.py::test_annotation_rasterization_and_dimensions --deselect=tests/unit/test_trunk_annotations_and_splits.py::test_curated_dataset_splits_disjoint_and_complete` | Exit 0, **161 PASS**, **0 FAIL**, **0 SKIPPED**, **2 deselected and BLOCKED** in 18.12 s. The two cases still need private development annotations and controlled split access for the latter. |
| `python -m ruff check --no-cache` and `python -m ruff format --check --no-cache` on the four changed Python files | Exit 0 for both. |
| `git diff --check` and staged diff check | Exit 0. |

The final synthetic suite covers output order and once-only invocation, missing dependencies, wrong mask grid/containment, wrong result order/shape/group/version, invalid NaN/Infinity, throwing producers, corrupted snapshots, fixture/production isolation, canopy fallback, weak base/width, valid leafless zero, unknown empty masks, branch ROI mismatch, independent topology, context exclusion coverage and overlap. No DB test, real-image replay, V3 run or sealed holdout access occurred.

The documented pytest fixture example was also extracted and executed with the shared synthetic scene. Its assertions passed.

### Handoff and remaining gates

- TA-04 synthetic orchestration **PASS**. TASK-A can hand off the pinned callable and observation contracts. Whole-team M1 remains pending B/C provider readiness, accepted versions, their fallback and failure fixtures, and shared-interface review.
- TA-05 awaits M1 and an explicit compatible production registration set. Production AC-P08 and AC-P12 stay pending. Historical AC-Q-TRUNK misses still apply, and A01/A02/A24/A25 remain open. Real-image evidence requires the approved artifacts and evaluation protocol. Stop at TA-04.
- Code paths are `src/tree_cbir/extractor.py`, `src/tree_cbir/component_contracts.py`, `src/tree_cbir/models.py` and `tests/unit/test_extractor.py`. The module contract, checklist, progress and this log are checkpointed separately.

## 2026-12-02 — Bounded P03 development review and M1 handoff

The project owner accepted TA-04 at code `2f6e4555d9e39a2853249347116e114f99ad3c0d` and documentation `9335941effacba35632013fc03b2e9d16dad770c`, completing TASK-A Stage I on synthetic evidence. The owner authorized median CIELAB D65 as the **A02 development candidate**. Production approval remains open. This review keeps TA-05 pending. Profile wiring, Hybrid, V3 and B/C implementations were outside the code scope.

### Evidence provenance and reproduction

Run ID `p03-dev-review-2026-12-02`. Local, ignored evidence directory `outputs/evaluation/task-a/p03-dev-review-2026-12-02`. Code used for measurement was `9335941effacba35632013fc03b2e9d16dad770c` on `feature/trunk`. Restored 30 canonical JPEGs and four annotation files after matching archive and member SHA-256/size to the tracked handoff manifest. The selected groups were AUTO A (6), V2 B (12), and the 12 newly curated V3 development records. Use curated corrections for selected cases with corrections. AUTO independent, V2 C image cases and the sealed V3 evaluation split were outside the selected cohorts. The corrected annotation file contains a historical development correction catalog, but only selected image records contributed metrics. The DATA-STD archive was checked by hash and only the 30 selected image members were read. Older evidence and original images were preserved.

| Bundle | Verified archive SHA-256 |
| --- | --- |
| DATA-STD | `e1662da9ce7c8db25be5a957842793d42a760a9c1ee16b07d31350ee571524bd` |
| P03-DEV | `e994c547516414b7128a2ac0ddf0734857225d32de801482844b6194cc4c2c6f` |

Using CPython 3.14.3, NumPy 2.5.5, OpenCV 4.14.0 (one thread), scikit-image 0.26.0, run seed 20261202. From the feature worktree set `PYTHONPATH` to its `src` and `PYTHONDONTWRITEBYTECODE=1`. With access to the two verified archives, run `python <new-empty-run-dir>/review_p03.py` and then `python <new-empty-run-dir>/render_review_cases.py` after copying just the two runner scripts into a fresh ignored run directory. The script archive path points to the original workspace's private handoff staging. Preserve existing output paths by reproducing in a fresh directory.

- Run records `input_manifest.json`, `a01_visible_proxy.csv`, `a02_bark_trials.csv` and `summary.json`; primary checksum manifest `checksums.sha256`. Summary SHA-256 `689f2f785c16bc14722932e3fbae0b52936d1e12f4a2b5dc3e39bdee7b9c3f58`. Primary runner SHA-256 `aea9cdaed86faa36deb0221499007bbf39a415baaffe11b0c4b3970849df9c8c`.
- Secondary results in `supplement.json` and four diagnostic PNGs (legacy incorrectly reliable, typed reliable, short-exposed low overlap, other low overlap). `supplement.sha256` covers these plus the supplemental runner. Supplemental summary SHA-256 `f83f1a09084695d266c6188c9b425b251008753e75d391ab0562c6e0f240559e`. Four frozen Hybrid rerenders were used solely to build overlays and matched the recorded pixel counts and IoU. Both checksum lists were verified after generation. These artifacts and image IDs stay in the private run directory.

### A02 — Median D65 CIELAB on development masks

TA-02 converter `lab_d65_median_v1` matched the public measurement path for all 30 reference-mask samples. Heritage masks are approximate annotations of visible bole, so these results measure bark-candidate behavior on those regions. Five neutral RGB controls (0, 64, 128, 192, 255) produced a*=b*=0 and L* of 0.00, 26.98, 53.58, 77.61 and 100.00. On the reference masks, median L*/a*/b* across images were 22.12/0.91/7.93. Per-image channel ranges were 5.38–58.23, −10.72–13.58 and −3.14–29.98. These supply dark/light and cooler/warmer samples without species labels or color-calibrated paired captures.

| Controlled comparison to the same unperturbed reference mask | Image support | ΔE76 median / p90 |
| --- | ---: | ---: |
| Whole-mask linear-light gain 0.70 | 30 | 4.69 / 7.06 |
| Whole-mask gain 1.30 | 30 | 3.87 / 5.74 |
| Gain 0.55 on lower half (shadow simulation) | 30 | 4.10 / 6.60 |
| Warm cast with R/G/B gains 1.12/1.00/0.88 | 30 | 2.77 / 4.66 |
| 10%, 20%, 30% replacement with nearby green pixels | 18 per rate | 1.13/2.12, 2.55/4.93, 4.65/8.86 |
| 10%, 20%, 30% replacement with other neighboring pixels | 30 per rate | 0.69/1.58, 1.51/3.74, 2.40/5.68 |
| 64, 256, 1,024 random bark-pixel samples | 30 per count | 3.58/9.52, 1.56/3.97, 0.84/2.76 |
| 5×5 erosion applied to the approximate reference mask | 30 | 0.42 / 1.46 |

Lighting transforms preserve the pixel locations and operate in linear-light RGB before re-encoding. At gain 0.70 the median signed ΔL* was −4.26. The warm cast shifted median a*/b* by +1.10/+2.35. Nearby green and other RGB pixels approximate leaf/background contamination. They carry no semantic annotation. Substitution uses the fifth-ranked of eight seeded repetitions per image for each condition. Pixel support uses the 15th-ranked of 16 repeats per image (nearest-rank p90) before summarizing across images. Single-band-only samples had p90 drift 10.75–12.91. Spatial support matters in addition to total count.

Hybrid mask medians versus reference-mask medians had median/p90 ΔE76 **0.95/1.29** on the four legacy-marked reliable results and **5.14/29.73** on the 26 uncertain results. The wrongly legacy-marked reliable case had reference precision about 0.44 despite close Lab agreement. Agreement of color medians alone is insufficient evidence of bark purity.

**Production disposition: BLOCKED.** Keep median D65 Lab as the candidate and X1–X3 invalid in the existing adapter. For owner review, start calibration at **≥1,024 trustworthy bark pixels** and **≥128 supported pixels in each of three vertical bands** of the validated measurement extent. The 1,024 figure comes from the sampling probe. The per-band count is a proposed guard requiring calibration, since all whole reference masks in this run contained 2,862 or more pixels. Require corroborated mask quality, adequate spatial coverage and usable illumination. Calibrate a deployable purity/lighting gate against independently reviewed bark regions and real same-bark paired lighting/shadow cases. Use 90% mask precision only as a proposed offline calibration target, never as a runtime input from annotations. Preserve signed chroma and valid neutral zero. Version the converter, support/validity gates and extraction profile before enabling X1–X3. Re-extract both gallery and queries and refit normalization under the approved profile.

### A01 — Observable landmarks and expected height

This run compares the validated Hybrid base and upper points against midpoint coordinates on the bottom and top rows of the rasterized visible-trunk annotations. These are independent of Hybrid predictions, but are approximate **visible extent** proxies. The annotation format has no separately reviewed full-bole base/crown-attachment pairs or endpoint-visibility labels. It provides zero qualified expected-height references. Thus X0 stayed invalid on all 30 images and no expected-height error is claimed. The historical `0.6 × image_height` heuristic was never used as reference.

| Measured observation | Coverage on 30 images | MAE |
| --- | ---: | ---: |
| Base accepted by the adapter | 4/30 | 6.0 px vertical, 6.31 px point distance |
| Upper accepted by the adapter | 3/30 | 22.33 px vertical, 22.55 px point distance |
| Visible span with both supported endpoints | 3/30 | 18.33 px, median absolute error 18 px |
| Qualified expected height for X0 | 0/30 | Unavailable |

Against the historical numeric usability thresholds on these approximate polygons, **6/30** were usable (4/6 A, 1/12 B, 1/12 newly curated). Legacy status called 4/30 reliable, including one unusable result. The typed adapter emitted one reliable, three partial and 26 uncertain observations. It emitted zero incorrectly reliable at that coverage. Median runtime was 4.68 s and p90 7.28 s for the combined component, excluding decoding and rendering. The historical independent result remains separate.

In a controlled existing-mask check, removing about one quarter of the middle rows with both endpoints retained changed span by 0 px on all 30 masks. Hiding the upper or base quarter reduced the span by about 72.5 px on average (median 70 px). This shows how endpoint occlusion affects the numerator and why a short visible span alone is ambiguous. All three records labeled short-exposed were uncertain in the adapter. Whether their full physical bole is short remains unverified.

**Production disposition: BLOCKED.** Keep X0 invalid until a supported observed span and a separately corroborated positive expected extent are available. Propose `y_base − y_crown_attachment + 1` px on the downward-y grid for a qualified full bole. Require reviewed base contact and first confirmed bole-to-crown/major branch junction, and record position, quality and source. For hidden endpoints, require independently matched same-view geometry or a separately validated estimator. Otherwise abstain. Record categorical states for visible, central occlusion, endpoint occlusion, clipped, segmentation failure and confirmed absent. Use “true short” only when both anatomical endpoints are independently confirmed. Confirmed absence can yield valid zero only when the search and expected-height estimate meet the accepted contract.

### A24/A25 — Proposed acceptance protocol and decisions

1. Keep the two historical AUTO targets/results explicit (5/6 targeted, 4/6 observed; 9/12 targeted, 3/12 observed). Preserve historical V2 results as a separate comparison. The new A/B/new development results are diagnostic. Keep the current P03 **PARTIAL**, with known historical misses and outstanding real-image verification.
2. Ask the custodian and owner to approve the independent evaluation protocol, exposure audit and eligibility before using sealed membership. Use the canonical framing and record crop/truncation reasons. Qualify reference masks, endpoint and visibility/occlusion labels, bark masks and paired lighting evidence with independent review. Include thin, wide, inclined, curved, short, multistem, clipped, occluded, cluttered and absence/unknown cases. Freeze minimum eligible counts per stratum, annotation tolerances, metric/coverage thresholds and runtime limits. Keep approximate masks explicitly labeled and preserve independent labels. If reference coverage remains inadequate, mark the affected check **BLOCKED**.
3. Freeze code/profile, version pins, manifests, rubrics, hardware and timing boundaries before scoring. Report per-image IoU, Dice, precision/recall, endpoint and height errors, bark channel and ΔE76 distributions, support/abstention, incorrectly reliable cases, per-feature coverage, overlays and actual timings. Assess A01 only on independently qualified landmarks. Evaluate A02 lighting on paired captures and mask contamination on reviewed masks. Score once, with any rerun justified and matched to the frozen protocol.
4. Under A25 preserve the historical HSV vectors and provisional height for replay. Publish the approved profile, canonical widths/endpoints, basal-band X7, counted X8 and per-feature validity before production vectors are mixed. A profile change requires re-extraction and a compatible normalization fit. No formula or target change was approved in this review.
5. Report **PASS** only for a fully verified stated scope. Keep executed threshold misses as **FAIL**, overall open mandatory work as **PARTIAL**, and missing references, prerequisites or approval as **BLOCKED**. **LIMITED** requires owner approval with intended use, affected dimensions, retained misses, scope and expiry/review condition. It leaves underlying failed or blocked metrics visible.

### M1 diff review and checkpoint

Full diff from `upstream/develop` at `2a330fb` through `9335941` covered 14 paths, with additive profile and branch geometry fields and stricter orchestrator evidence gates. GitHub `develop` returned the same SHA. The independent component interfaces are ready for B/C review. Current `ExtractionProfile.component_versions` is a read-only mapping proxy. A probe confirmed generic `dataclasses.asdict(profile)` raises `TypeError`. The handoff documents explicit identity/version serialization for B/C. No current persistence call site uses generic dataclass serialization.

- `python -m pytest -q -p no:cacheprovider tests/unit --deselect=tests/unit/test_trunk_annotations_and_splits.py::test_annotation_rasterization_and_dimensions --deselect=tests/unit/test_trunk_annotations_and_splits.py::test_curated_dataset_splits_disjoint_and_complete` → exit 0, **161 PASS, 0 FAIL, 0 SKIPPED, 2 deselected/BLOCKED**, 32.17 s during the concurrent evidence run. The two legacy checks use workspace-relative artifact paths and the split test requires controlled split access. The isolated evidence run only restored its selected development inputs.
- Ruff lint and format passed on all nine Python paths in the branch diff. `git diff --check upstream/develop HEAD` passed. Git diff confirmed the original Hybrid backend, legacy geometry helper, V2 runners and feature config are unchanged.
- The [M1 handoff and PR draft](TASK-A-m1-handoff.md) records the B/C interface, dependency, version and test requests. It remains local. Whole-team M1 requires B/C provider evidence and accepted interface pins. Production pins and separate authorization are required for TA-05.

## 2026-12-02 — Single-round experimental V3 comparison

The project owner accepted bounded P03 development-review checkpoint `15a2ce42e56a61d12b17ed1ca823ba0b3800188e` and authorized one development-only V3 round. TA-01–TA-04 remain accepted in their stated scopes. M1 from TASK-A is ready for handoff, M1 across the team is pending, and TA-05 remains unopened. P03 remains **PARTIAL**. Code checkpoint `19b306768de1f5ae208d221539325315b34a2bec` was committed before fitting or scoring the development data.

### Frozen run, data integrity and repeatability

Run `v3-rf-round1-2026-12-02` is in the Git-ignored private directory `outputs/evaluation/task-a/v3-rf-round1-2026-12-02`. The only model is an uncalibrated, class-balanced Random Forest with 128 trees, Gini, max depth 14, minimum leaf 4, square-root feature sampling, bootstrap sampling, one job and seed 20261202. Fit excludes ambiguous labels and uses the existing image-uniform weights rescaled to equal mass between the two classes. The class mass was **49,356.5** for each class across **98,713** fitted regions. No model selection or probability threshold sweep was run. The SLIC setup `slic_3000_c10` uses 3,000 target regions, compactness 10, sigma 0.8, min/max size factors 0.5/3.0. Inference uses 96 ordered RGB-derived region descriptors, takes the class-1 forest probability estimate and unions superpixels with probability ≥0.5. It receives no annotations, image IDs, split IDs or overlap labels. The experimental module is not registered in the default backend.

The run verified three archive checksums and 62 selected member checksums against the tracked manifest. Use the established train/val assignment (38/14). The historical V2 C development reassignments are retained as recorded in P03-FINAL. Two unusable C records were excluded, and only the published development assignments were read for scoring. The 507-image bundle was verified by SHA-256 and only selected JPEG entries were decoded. No sealed bundle, holdout IDs, manifest, annotations or images were opened.

| Split | Images | Regions | Positive | Negative | Ambiguous |
| --- | ---: | ---: | ---: | ---: | ---: |
| Train | 38 | 99,694 | 2,469 | 96,244 | 981 |
| Validation | 14 | 36,633 | 668 | 35,694 | 271 |

No matching image IDs, file hashes or canonical RGB hashes crossed the split. Region IDs were unique and ordered per image. The 63-bit perceptual screening found no cross-split pair at Hamming distance ≤6 (nearest 18). That screen does not prove absence of every semantic or acquisition duplicate. The NPZ split markers, 96 feature column names, labeling rules and membership all matched the historical records. Each validation image reproduced NPZ region IDs, areas, features (absolute tolerance 1e-7, relative tolerance 1e-6), labels and annotation overlaps. Oracle IoU matched the historical validation CSV within 1e-6. Validation labels are used for evaluation only. This subset has been used in method development and is not independent acceptance evidence.

Use CPython 3.14.3, OpenCV 4.14.0 (one thread), NumPy 2.5.5, scikit-image 0.26.0, scikit-learn 1.9.1, joblib 1.6.0 and Pillow 13.0.0. With the same SHA-256 verified development bundles, run from the worktree at the code checkpoint. Set `PYTHONPATH` to this worktree's `src` and run:

```powershell
python -m experiments.p03_v3.run --archive-dir <authorized-development-archive-directory> --output outputs/evaluation/task-a/<new-run-id>
```

The run command deliberately writes to a new ignored directory. The historical recorded run is the single authorized development fit. Retain its outputs. The model must be loaded only using its SHA-256 obtained from the trusted run manifest.

### Paired development results

Same 14 validation photos and reference masks for both methods. Use historical usable thresholds IoU ≥0.50, precision ≥0.70 and recall ≥0.60. Predeclared promotion screen: mean IoU gain ≥0.05, net at least two additional usable masks, and no loss of a Hybrid-usable case. Only the mean IoU condition passed. These are development decision criteria. The existing AC-P03/A24 thresholds remain unchanged.

| Cohort | n | Hybrid IoU / Dice / precision / recall | V3 IoU / Dice / precision / recall | Usable Hybrid → V3 | Oracle IoU / gap to V3 |
| --- | ---: | --- | --- | --- | --- |
| All | 14 | 0.3273 / 0.4335 / 0.3931 / 0.5835 | 0.4177 / 0.5665 / 0.4361 / 0.9315 | 2 → 2 | 0.8024 / 0.3846 |
| Thin, coordinate span <40 px | 6 | 0.5653 / 0.7161 / 0.6735 / 0.8156 | 0.4273 / 0.5826 / 0.4386 / 0.9303 | 2 → 0 | 0.7756 / 0.3483 |
| Medium, 40 to <90 px | 5 | 0.2284 / 0.3358 / 0.2459 / 0.6434 | 0.3133 / 0.4546 / 0.3190 / 0.9500 | 0 → 0 | 0.7733 / 0.4600 |
| Wide, ≥90 px | 3 | 0.0164 / 0.0313 / 0.0780 / 0.0196 | 0.5727 / 0.7209 / 0.6262 / 0.9031 | 0 → 2 | 0.9044 / 0.3317 |
| Short visible span, ≤256 px | 9 | 0.3353 / 0.4425 / 0.3944 / 0.6134 | 0.3412 / 0.4897 / 0.3472 / 0.9546 | 1 → 0 | 0.7840 / 0.4428 |
| Explicitly tagged occluded | 0 | Unavailable | Unavailable | Unavailable | Unavailable |

The width groups use canonical median coordinate span. Short visible span is a measurement proxy and does not assign anatomical shortness. Occlusion coverage could not be assessed because the validation set lacks explicit tags. The historical oracle admits regions with at least 0.5 annotation overlap and is a reference-based diagnostic on the same SLIC partition. The paired mean IoU gain was **+0.0904** with a descriptive paired bootstrap 95% interval **[−0.0740, +0.2616]** (10,000 draws). V3 recovered two wide cases and lost both Hybrid-usable thin cases. Inference median/p90 on the same machine were Hybrid **4.26/5.27 s** and V3 **1.59/1.65 s**, excluding decode, weights loading, scoring and image output. The single fit took **25.96 s**.

Average FP/FN pixel counts per image were Hybrid **10,633/10,588**, V3 **18,227/1,681**. V3's largest FP case (medium) had 62,223 FP pixels, versus 19,098 for Hybrid on the same photo. In one thin Hybrid-usable case V3 drifted from 239 to 20,772 FP pixels. The other thin Hybrid-usable case actually improved IoU from 0.5485 to 0.6170, with precision falling from 0.7047 to 0.6189. Both methods' largest FN case was wide. V3 reduced its FN pixels from 69,366 to 8,991 and recovered usability. The exact case IDs, pixel counts and overlays are in the private evidence, together with original RGB and reference masks for all 14 cases.

### Shared contract impact and decision

**Continue Hybrid AUTO iteration 03. Stop V3 after this round.** V3's speed and recall gains do not meet the predeclared usability guard and the thin-trunk regression is material. The study did not establish a reliable selector for switching or blending masks. No V3 replacement or combined backend is approved or implemented.

Mask-envelope geometry errors were computed against approximate visible annotation envelopes with 14 nonempty predictions per method. Mean base point error changed **82.22 → 43.75 px**, upper point **247.12 → 192.56 px** and width **27.61 → 30.50 px**. These are proxies; they do not validate anatomical landmarks or per-field reliability. Expected height for X0 and bark for X1–X3 retain their production gates. V3 false positives could bias width X4, centerline and regression X5–X6, basal runs X7 and junction counts X8. None of those V3-derived measurements was production-qualified. B cannot use the unvalidated upper point as measured canopy guidance. C cannot use the V3 mask base/width as measured inputs to root ROI or X22. Any future adapter would need an explicit experimental version, geometry reliability and component-level checks before passing shared observations to B/C. The fixed 38 positions, Hybrid default and A01/A02/A24/A25 decisions are unchanged.

### Artifact and test checkpoint

- Private `trunk-v3-rf.joblib` (1,936,246 bytes), SHA-256 `5375329a2a674f5964f81d46e24bd35cb1043dda62e2e52bf7eab34530024fe0`.
- `configuration.json` SHA-256 `29e07b737d708a53c21bcdad918e455753562386859182d9b6c33a0a1ddd4d3e`; `input_manifest.json` SHA-256 `5c8cb60b030d772c3452b3eac1b36f40a30a416bec14e233e954bc181803ee4f`; `model_manifest.json` SHA-256 `eca96ccde547834a4a91fb6c36c0deaaaaca2f25e2d3fdd7f88910193cb4af0f`.
- `summary.json` SHA-256 `a8d2300639d810ca02c35a85b6dad0378f25d35476af7823ac7f2ee3f334cdd8`; `validation_metrics.csv` SHA-256 `f109e233ba790354113506d34ba1c41b499c72155ad81c1a9afea53eef8dc2b3`. The `checksums.sha256` list contains 91 outputs including 84 PNGs and has SHA-256 `1a084a3e4e7be5a5fe58a595ff0550b405e0599f76cb3478f534410f221e6116`. Verified all 62 input digests, all 91 output digests, image decoding/mask grids and recalculated IoU, Dice, precision and recall from saved mask PNGs. Artifacts stay out of Git.
- `python -m pytest -q -p no:cacheprovider tests/unit/test_trunk_v3.py` → **8 PASS** (2.92 s). The synthetic trainer checks are separate from the one development fit.
- `python -m pytest -q -p no:cacheprovider tests/unit --deselect=tests/unit/test_trunk_annotations_and_splits.py::test_annotation_rasterization_and_dimensions --deselect=tests/unit/test_trunk_annotations_and_splits.py::test_curated_dataset_splits_disjoint_and_complete` → **169 PASS, 0 FAIL, 0 SKIPPED, 2 deselected/BLOCKED** (24.27 s). The two tests still need private inputs at their legacy paths and controlled split access for the latter.
- Ruff check and format check on the four new Python files, plus `git diff --check 15a2ce4 HEAD`, passed. Git confirmed no change to Hybrid, the typed Hybrid adapter, feature configuration or shared component types. No DB, holdout, production or TA-05 task was started.

## 2026-12-02 — Owner approval and M1 publication preparation

The project owner accepted the V3 development result and checkpoints `19b306768de1f5ae208d221539325315b34a2bec` and `d58e86680e730497f02dd22a95db73ec1b9c77a0`. Keep Hybrid AUTO iteration 03 as the default. Retain the Hybrid/V2/V3 code, models and evidence without opening V4 or another segmentation round. Hybrid lacks production quality acceptance and P03 remains **PARTIAL**. TA-01 through TA-04 remain accepted within their recorded scopes.

### Audit and publication plan

- Upstream `main` and `develop` both resolved to `2a330fbfa54a05f4e49086652c3b51e17f535589` on GitHub. No B/C heads or public pull-request head refs were visible. Member readiness beyond upstream cannot be verified.
- Initial private range `upstream/develop..d58e866` contains 10 commits, 20 final paths and 34 distinct path/blob versions. The text and path scan found no token patterns, private keys, credential URLs, literal credentials, raw annotation payloads, binary/model exports or dataset paths in the delta. Direct checks found machine paths in historical versions of this log and personal Git email metadata in the local history. Therefore publication uses one reviewed snapshot on the public base, rather than the existing local commit ancestry. The snapshot uses portable paths and a neutral tool identity. The local history and evidence stay intact.
- Revalidated the bounded P03 primary and supplemental checksum manifests (5 and 6 outputs) and the V3 checksum manifest (91 outputs). Nothing was restored or opened from the sealed holdout.
- Reran `python -m pytest -q -p no:cacheprovider tests/unit --deselect=tests/unit/test_trunk_annotations_and_splits.py::test_annotation_rasterization_and_dimensions --deselect=tests/unit/test_trunk_annotations_and_splits.py::test_curated_dataset_splits_disjoint_and_complete` in the feature worktree. **169 PASS, 0 FAIL, 0 SKIPPED, 2 deselected/BLOCKED** in 25.81 s. The two existing cases require authorized private artifact paths and controlled split access for the latter. Ruff lint/format passed across 13 changed Python files. Base-to-head diff check passed.
- Review all new benchmark code as experimental. The V3 model and development artifacts stay outside Git. The full shared interface, compatible pins, consumer test instructions and PR text are in the [M1 handoff](TASK-A-m1-handoff.md). The publication ref and its actual SHA must be verified before an authorized push.

### Gate status

TASK-A has an accepted Stage I fixture baseline for B/C review. Whole-team M1 requires B/C interface results and accepted versions. TA-05 requires authorized integration and their compatible callable registrations. The handoff details the still-open A01/A02/A24/A25 decisions and separates production M2, ingestion M3 and retrieval/demo M4. A scoped LIMITED demonstration is a proposal only. No push, merge, production wiring or gate closure occurred.
