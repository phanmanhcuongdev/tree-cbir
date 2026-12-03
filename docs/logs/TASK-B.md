# TASK-B implementation log

## 2026-12-03 — TB-01 canopy feature-math start

- **Stage/subtask:** Stage I, TB-01; canopy formula implementation only. ROI segmentation and production registration are not complete.
- **Base:** `23a9e3c` (`Merge TASK-A Stage I trunk extraction and M1 handoff (#1)`), fast-forwarded from remote `develop`.
- **Workspace branch:** `duckieyhl-task-b-canopy-branch`.
- **Changes:** Added `measure_canopy_features` for X9–X16 with explicit observer evidence, validity reasons, HSV conversion, filled convex-hull solidity, inclusive bounding-box geometry, contour hierarchy area/perimeter and deterministic widest-row tie handling. Added synthetic small-mask tests for visibility, absence versus unknown, achromatic hue, hue wrap, geometry, clipping and degenerate support.
- **Verification:**
  - `.\.venv\Scripts\python.exe -m pytest -q tests/unit/test_canopy_features.py` — BLOCKED; this checkout has no `.venv`.
  - `$env:PYTHONPATH='src'; python -m pytest -q tests/unit/test_canopy_features.py` — BLOCKED (exit 4); available system Python is 3.11.9 and lacks NumPy. The repository's verified runtime is CPython 3.14.3.
  - `python -m py_compile src\tree_cbir\features\canopy.py tests\unit\test_canopy_features.py` — PASS (syntax compilation only; not a runtime test).
  - `git diff --check` — PASS.
  - Ruff — NOT RUN; the project virtual environment is absent.
- **Acceptance:** `AC-X09`–`AC-X16` mathematical verification remains BLOCKED until tests run in the supported environment. Real-image quality and `AC-P04` remain unverified. No segmentation-quality claim is made.
- **Ownership/approval:** User relayed a team-lead request to continue TASK-B. The checked-in task/progress documents still say `UNASSIGNED`; no owner-table change or production/quality approval is inferred.
- **Next:** Restore the approved CPython 3.14.3 environment, run the focused tests and Ruff, fix any failures, then continue TB-01 with ROI/foliage segmentation and its typed component adapter. Keep pending hue/label decisions unresolved.

## 2026-12-03 — Environment restored and formula checks

- Installed CPython 3.14.10 and created `.venv` using the repository setup instructions. `pip check` passed.
- The first focused run exposed two fixture mistakes, not implementation failures: the purported out-of-ROI pixel was inside the test ROI, and the clipping test used an achromatic RGB image while expecting valid hue. Corrected both fixtures.
- `.\.venv\Scripts\python.exe -m pytest -q tests\unit\test_canopy_features.py tests\unit\test_component_contracts.py` — PASS, 22 passed.
- `.\.venv\Scripts\python.exe -m ruff check src\tree_cbir\features\canopy.py tests\unit\test_canopy_features.py` — PASS.
- `.\.venv\Scripts\python.exe -m ruff format --check src\tree_cbir\features\canopy.py tests\unit\test_canopy_features.py` — PASS.
- `git diff --check` — PASS.
- The canopy feature-math portion of TB-01 is verified on synthetic masks. TB-01 remains incomplete: no ROI/foliage segmenter, typed observation adapter, or real-image quality evidence is implemented.

## 2026-12-03 — Branch formula slice

- **Stage/subtask:** Stage I, TB-02 formula math only. Branch segmentation, shared canopy ROI production and M1 provider handoff are not complete.
- **Changes:** Added X17–X19 measurement on explicit branch/ROI/skeleton inputs. X17 distinguishes observed absence from unknown emptiness; X18 follows the A07 8-neighbor link convention and suppresses diagonal shortcuts across orthogonal bends; X19 merges adjacent degree-3+ candidates into junction clusters. Added fixtures for the 15/100 area ratio, a four-pixel line, T junction, supported singleton, absent/unknown and invalid ROI/topology.
- **Verification:**
  - `.\.venv\Scripts\python.exe -m pytest -q tests\unit\test_branch_features.py` — PASS, 6 passed.
  - `.\.venv\Scripts\python.exe -m ruff check src\tree_cbir\features\branch.py tests\unit\test_branch_features.py` — PASS.
  - `.\.venv\Scripts\python.exe -m ruff format --check src\tree_cbir\features\branch.py tests\unit\test_branch_features.py` — PASS.
  - Canopy plus shared contract regression — PASS, 22 passed.
- **Acceptance:** X17–X19 math fixtures pass; P05 and real branch quality remain unverified. Shared ROI contract and segmentation are still pending.

## 2026-12-03 — Valid-only normalization math

- **Stage/subtask:** Stage I, TB-04 normalization math; persistence, ingestion and replay are not implemented.
- **Changes:** Replaced the normalization placeholder with immutable valid-only Min–Max fit metadata, stable fit identity, constant/unavailable dimension handling, frozen-profile compatibility checks, query reuse, clipping configuration, and below/above-range/unavailable flags. Added unit coverage for invalid NaN placeholders, true zero, constant and all-unavailable dimensions, outliers, unclipped policy and batch query shape.
- **Verification:**
  - `.\.venv\Scripts\python.exe -m pytest -q tests\unit\test_normalization.py` — PASS, 5 passed.
  - `.\.venv\Scripts\python.exe -m ruff check src\tree_cbir\normalization.py tests\unit\test_normalization.py` — PASS.
  - `.\.venv\Scripts\python.exe -m ruff format --check src\tree_cbir\normalization.py tests\unit\test_normalization.py` — PASS.
  - Combined canopy, branch and shared-contract run — PASS, 28 passed.
- **Acceptance:** Valid-only fit math passes synthetic tests. `AC-P09` remains unverified: no production schema, PostgreSQL persistence, batch ingestion, gallery publication or real manifest evidence.

## 2026-12-03 — Combined Stage I checks

- `.\.venv\Scripts\python.exe -m pytest -q tests\unit\test_canopy_features.py tests\unit\test_branch_features.py tests\unit\test_normalization.py tests\unit\test_component_contracts.py tests\unit\test_extractor.py` — PASS, 72 passed.
- Ruff check and format check for the six changed Python source/test files — PASS.
- `git diff --check` — PASS.
- `.\.venv\Scripts\python.exe -m pytest -v tests\integration\test_database.py` — one test SKIPPED because `DATABASE_URL` is not configured. Per project policy, PostgreSQL integration and `AC-P09` are BLOCKED, not passed. `.env` is absent and no database was started.
- Current implementation covers synthetic feature math and normalization only. Canopy/branch segmentation, PostgreSQL schema/adapter, dataset ingestion, and real-image evaluation remain incomplete.
- Recovery state: patch, untracked source/test/log files and `SHA256SUMS.txt` are in session artifacts `files/task-b-checkpoint/`, based on `23a9e3c`.

## 2026-12-03 — Provisional segmentation and gallery persistence

- **Changes:** Added versioned classical HSV canopy ROI/foliage and branch mask/skeleton observers in `src/tree_cbir/segmentation/canopy.py` and `branch.py`. Both return existing typed `ComponentResult` contracts. Branch uses the exact canopy ROI and optional upstream trunk/foliage masks. Empty detector output stays uncertain; it is not promoted to confirmed absence. Experimental thresholds and trunk-independent fallback remain explicitly uncalibrated.
- **Changes:** Added checksummed SQL migration `sql/migrations/001_gallery_observations.sql` and `database.py` persistence for extraction profiles, immutable manifests/assets, raw/normalized vectors, validity, per-group slices, diagnostics, and normalization fits. Added synthetic gallery preparation/replay and frozen-fit query normalization in `services/dataset.py`.
- **Documentation:** Added the migration, replay, and synthetic-vs-production limits to `docs/database.md`; updated this progress record.
- **Focused verification:** `.\.venv\Scripts\python.exe -m pytest -q tests\unit\test_canopy_segmentation.py tests\unit\test_branch_segmentation.py tests\unit\test_normalization.py tests\unit\test_canopy_features.py tests\unit\test_branch_features.py tests\unit\test_component_contracts.py tests\unit\test_extractor.py` — PASS, 85 passed.
- **Full regression:** `.\.venv\Scripts\python.exe -m pytest -q` — 202 passed, 2 failed, 2 skipped. The two failures are existing trunk dataset tests requiring absent `outputs/trunk/p03_2_v2/references/A.json`; both PostgreSQL tests skip with `DATABASE_URL` unset.
- **DB integration status:** `.\.venv\Scripts\python.exe -m pytest -q tests\integration\test_database.py tests\integration\test_dataset_ingestion.py -rs` — 2 skipped. `docker --version` and Compose are installed, but `docker ps` cannot reach the Linux engine (`dockerDesktopLinuxEngine` pipe missing). No `.env` or database was created. PostgreSQL migration, round-trip, idempotency, and rollback behavior remain unverified.
- **Quality checks:** Ruff check and format check — PASS; `git diff --check` — PASS.
- **Acceptance:** Synthetic behavior is implemented, not real-image quality. A10/A11 calibration, `AC-Q-FOLIAGE`, `AC-Q-BRANCH`, and PostgreSQL-backed `AC-P09` remain unverified/blocked. No `LIMITED` or production approval is inferred.

## 2026-12-03 — PostgreSQL integration verification

- **Environment:** Docker Desktop Linux engine became reachable. `.env` was confirmed Git-ignored; its local DB password was rotated without printing or logging it. PostgreSQL/pgvector was started under Compose project `tree-cbir-taskb-dev` and reported `healthy` on localhost port 5432.
- **Command:** Process-local `DATABASE_URL` was constructed from `.env` with `dotenv_values` and `psycopg.conninfo.make_conninfo`, then ran `pytest.main` with `-v tests\integration\test_database.py tests\integration\test_dataset_ingestion.py -rs`. No password was included in output.
- **Result:** PASS, 2 passed in 0.31s. `test_pgvector_round_trip` passed. `test_gallery_migration_persistence_fit_and_replay` passed migration application, fit persistence/load, vector/validity/group round-trip, idempotent replay, changed-fit rejection and mismatch rollback.
- **Acceptance:** Local synthetic PostgreSQL behavior verified. Production corpus ingestion, real-image quality, M3 gallery publication and complete `AC-P09` remain outstanding. Compose service remains available for follow-up tests.

## 2026-12-03 — Restore and verify authorized P02 image corpus

- **Source/provenance:** Official “500 Ảnh” Drive download. ZIP SHA-256: `50A0F5EF0CD06537B828D84BD80E52BBE0436E9DDEB19110B2CBA7FB8E4AC263`.
- **Archive guard:** Streamed ZIP JPEG contents and compared source hashes to the tracked 507-row P02 manifest before extraction. All 507 expected source images matched. The one extra member, `475(1).jpg`, was SHA-256-identical to the expected `475.jpg` and was excluded. No unsafe archive paths were found.
- **Source restore:** Copied only the 507 manifest-approved originals to ignored `data/processed/`. The documented source guard passed: 507 files present and every SHA-256 matched `source_sha256`.
- **Standardization:** In a detached checkout at `23a9e3c`, saved the accepted manifest outside that checkout, then ran `.\.venv\Scripts\python.exe scripts\standardize_dataset.py` and `.\.venv\Scripts\python.exe scripts\verify_dataset.py --manifest <saved P02 acceptance manifest> --source data\processed`. Result: 507 standardized JPEG RGB images verified; 470 copied, 15 resized, 22 cropped; source integrity PASS, 507 valid outputs, zero duplicate output hashes.
- **Workspace verification:** Copied only the verified standardized images to ignored `data/standardized/`; `.\.venv\Scripts\python.exe scripts\verify_dataset.py --source data\processed` passed for both the 507 standardized outputs and 507 originals. `git check-ignore` confirmed both image trees remain ignored. The temporary checkout was removed; the downloaded ZIP was left untouched.
- **Acceptance:** P02 image integrity/readiness PASS. Real canopy/foliage and branch quality remains BLOCKED: no independent reference masks/labels are present. No threshold calibration or quality claim was made; A10/A11 settings remain experimental.

## 2026-12-03 — Development-only image-level label comparison

- **Reference source:** User-provided `Bang_Duyet_500_Anh_Cay_Chuan_V2.xlsx`, SHA-256 `35AA226A22B813F5C30DDFCC169B200F688D189FA34C990DC5655F4374E3C299`, kept in Downloads and not copied into the repository. The primary sheet has 500 unique image IDs; all 500 map to the verified standardized corpus by numeric ID. Image-level feature labels are populated for 461 records (39 unlabelled). Leaf state has 415 `Có lá` and 46 `Trụi lá`; branch visibility has 329 `Lộ rõ cành` and 132 `Bị lá che kín`. The reviewer field is blank; the user reports authoring the labels, so treat these as user-provided development evidence, not independently reviewed references.
- **Scope/profile:** A single descriptive pass over 500 images with `canopy-hsv-experimental-v1` and `branch-hsv-experimental-v1`, default configurations, no trunk observation, and the uncorroborated trunk-independent fallback ROI. No parameter tuning, split claim, or production inference change. The 39 unlabelled rows were processed but excluded from label comparisons.
- **Run:** Inline local Python using the workbook's main sheet, `preprocess_image`, `observe_canopy`, and `observe_branch`; Python 3.14.10, NumPy 2.5.5, OpenCV 4.14.0. Single pass took 20.42 s; not a benchmark.
- **Results:** Foliage candidate mask present for 411/415 leaf-labelled images; a candidate was also present on 36/46 leafless-labelled images, while 10/46 were empty/unknown. Branch candidate present for 275/329 exposed-branch labels; 54/329 were empty/unknown. On the 132 branch-hidden labels, candidates were present in 88 and empty/unknown in 44; hidden is not scored as a negative. All 500 outputs used `uncalibrated_trunk_independent_fallback`; feature validity was 0/4000 canopy and 0/1500 branch.
- **Acceptance:** Preliminary image-level visibility evidence only. These categories cannot produce pixel IoU/precision/recall, and the no-trunk fallback leaves every measurement invalid. `AC-Q-FOLIAGE` and `AC-Q-BRANCH` remain BLOCKED for mask-level quality and independent evaluation. The leafless candidate outputs are visible failures to review; no thresholds were changed.

## 2026-12-03 — Focused TASK-B tests and CVAT pilot report

- **Unit/math verification:** `.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider tests\unit\test_canopy_segmentation.py tests\unit\test_branch_segmentation.py tests\unit\test_canopy_features.py tests\unit\test_branch_features.py tests\unit\test_normalization.py` — PASS, 33 passed in 2.06 s.
- **Database service:** `docker compose -p tree-cbir-taskb-dev up -d postgres`; service reported running and published only on `127.0.0.1:5432`. `.env` values were loaded process-locally to create `DATABASE_URL`; credentials were not printed.
- **Persistence/ingestion integration:** Ran `tests/integration/test_database.py` and `tests/integration/test_dataset_ingestion.py` with pytest (`-q -p no:cacheprovider -rs`) using the process-local connection — PASS, 2 passed in 0.27 s. This verifies local pgvector and synthetic gallery migration/persistence/fit/replay behavior, not production ingestion or full `AC-P09`.
- **Selector correction:** `tests/unit/test_dataset_ingestion.py` does not exist in this checkout; the ingestion integration test is `tests/integration/test_dataset_ingestion.py`. The corrected unit and integration selectors above were executed.
- **CVAT pilot inspection:** Read-only inspection of the extracted local export supplied by the user. It contains 10 JPEGs, 10 `SegmentationClass` PNGs, 10 `SegmentationObject` PNGs, `ImageSets/Segmentation/default.txt` listing frames 1–10, and `labelmap.txt`. Every source image exactly SHA-256-matches `data/standardized/1.jpg` through `10.jpg`; all image and class-mask arrays are 1024x768. `labelmap.txt` declares `branch` RGB `(96,0,0)`, `foliage` `(238,168,222)`, `ignore` `(192,64,224)`, and background `(0,0,0)`; decoded class masks contain background plus branch/foliage as applicable, and zero ignore pixels. Use `SegmentationClass` for semantic class masks; `SegmentationObject` contains instance encodings.
- **Pilot visual review:** A local contact sheet was generated from the exported images and class masks for inspection, then treated as temporary. The masks are aligned and readable, but the pilot is not uniformly precise: some foliage regions appear coarse and may include background, while branch annotations are thin/sparse and may omit fine visible structure. This is qualitative feedback only; no reference masks, agreed ROI boundary, pixel metrics, or adjudication are available, so no quality score or acceptance is claimed. The exact source IDs are 1–10 from the previously processed corpus, not an untouched independent evaluation set. The export archive hash and annotation/reviewer provenance are not recorded.
- **Acceptance/status:** Synthetic TASK-B unit and PostgreSQL integration checks PASS for the tested scope. `AC-Q-FOLIAGE`, `AC-Q-BRANCH`, A10/A11 calibration, production extractor integration and full corpus ingestion remain BLOCKED/PENDING as recorded above. The full suite's two missing-P03-reference failures were not rerun in this subtask.

## 2026-12-03 — Restore P03-DEV and rerun full suite

- **Artifact restore:** `.\.venv\Scripts\python.exe scripts\restore_handoff_artifact.py P03-DEV ..\handoff-artifacts\p03-development-evidence-r2.zip` — PASS. The repository restorer verified archive size, SHA-256, full member list and member hashes against `artifact_manifest.csv`; 73 new files restored and differing existing files would have been refused.
- **Targeted trunk regression:** `.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider tests\unit\test_trunk_annotations_and_splits.py` — 3 passed, 1 failed. Restored `outputs/trunk/p03_2_v2/references/A.json` resolved the two prior missing-reference points; the remaining split test now requires `outputs/trunk/p03_final/01_dataset_features/frozen_independent_test_set.json`.
- **Full regression:** Ran `pytest -q -p no:cacheprovider` through the documented process-local `.env`/`DATABASE_URL` wrapper; **205 passed, 1 failed in 26.30 s**. The sole failure is `test_curated_dataset_splits_disjoint_and_complete`, blocked by the missing P03-SEALED file. Both database integration tests ran and passed; no P03-SEALED archive was present, and it was not restored because the dataset guide restricts it to the holdout custodian or explicitly authorized runners.
- **Acceptance/status:** The P03-DEV-dependent annotation tests now pass. Full regression remains BLOCKED on authorized access to P03-SEALED; do not fabricate or substitute frozen split identities. TASK-B synthetic tests and DB integration pass for their tested scope; no real-image or production-ingestion acceptance is implied.

## 2026-12-03 — Targeted split-guard result reported from develop

- **Reported command:** `& 'D:/HCSDLDPT/tree-cbir/.venv/Scripts/python.exe' -B -m pytest -q -p no:cacheprovider -o pythonpath=src --tb=no -rN 'tests/unit/test_trunk_annotations_and_splits.py::test_curated_dataset_splits_disjoint_and_complete'`
- **Reported result:** PASS — 1 passed, 0 failed, 6.38 seconds, exit code 0; commit `23a9e3cb4f2375f831e4b803005f5d9de2e4283f` (`develop`).
- **Scope/evidence:** This was a single-test selector, not the remaining tests in the file or the full suite. The result confirms the split-guard passes in the runner's environment where its required P03-SEALED manifest was available. This worktree still does not have that file, and the runner did not transfer it. Treat this as runner-reported evidence, not an independently reproduced result.

## 2026-12-03 — Review canopy ROI report and focused tests

- **Report interpretation:** User-provided Report 1 screenshots specify a canonical 768 × 1024 image, with `ROI_canopy` extending from the top image edge (`y=0`) down to the detected trunk top (`y_top_trunk`), centered on the trunk axis (`x_c`). The same ROI is used for foliage (`M_canopy`) and branches (`M_branch`).
- **Unspecified parameter:** The report gives no numeric left/right extent around `x_c`. The implementation's versioned `roi_half_width_fraction=0.45` is therefore an experimental candidate, not a report-prescribed or calibrated value. Keep it configurable and calibrate only on authorized development data; do not tune against the sealed test split.
- **Implementation check:** `canopy.py` constructs the measured-trunk ROI from the top edge through the trunk-top row, while `branch.py` consumes the exact `canopy_roi` mask. A weak-trunk fallback remains estimated unless independently corroborated, so dependent features remain invalid.
- **Focused validation:** `.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider tests\unit\test_canopy_segmentation.py tests\unit\test_branch_segmentation.py` — PASS, 9 passed in 11.11 s.
- **Acceptance/status:** The report-defined shared-ROI geometry is represented by the current implementation and covered by focused synthetic tests. Horizontal extent calibration and real-image ROI quality remain pending; this does not establish `AC-Q-FOLIAGE`, `AC-Q-BRANCH` or production acceptance.

## 2026-12-03 — Finalizing the Report 1 canopy ROI extent

- **Decision:** Interpret Report 1 §2.2 and its summary table (“upper part of the image above the trunk top”) as a full-width upper band: `x ∈ [0, 767]`, `y ∈ [0, y_top_trunk]` inclusive. The trunk top sets the lower boundary; the ROI is shared by foliage and branch observations. This avoids introducing a left/right crop coefficient that the report does not specify.
- **Development visual check:** Reviewed contact sheets for the 52 active P03-DEV trunk-annotation images, comparing half-width candidates 0.25, 0.35 and 0.45 around the annotated upper-trunk center. Narrower windows visibly excluded parts of broad crowns; the 0.45 setting still imposed arbitrary side margins. The report's full-width interpretation covers these cases without a tunable horizontal coefficient. This was visual development evidence only, not mask-metric evaluation; the 24-image sealed test set was not used.
- **Implementation:** The measured-trunk ROI now spans the full image width from the top edge through the trunk-top row. Removed the experimental `roi_half_width_fraction` setting and bumped the canopy config version to `canopy-hsv-experimental-v2`. The uncorroborated fallback remains estimated and does not make dependent features valid.
- **Validation:** `.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider tests\unit\test_canopy_segmentation.py tests\unit\test_branch_segmentation.py` — PASS, 9 passed in 0.96 s. The measured-trunk test verifies full-width coverage and the exact vertical boundary.
- **Acceptance/status:** Report-based ROI geometry is implemented. Real-image segmentation quality, independent canopy/branch mask evaluation and production acceptance remain pending.

## 2026-12-03 — TASK-B focused verification after ROI update

- **Unit tests:** `.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider tests\unit\test_canopy_features.py tests\unit\test_branch_features.py tests\unit\test_normalization.py tests\unit\test_canopy_segmentation.py tests\unit\test_branch_segmentation.py` — PASS, 33 passed in 1.13 s after formatting.
- **Database/ingestion integration:** Ran `tests/integration/test_database.py` and `tests/integration/test_dataset_ingestion.py` with the process-local `.env`/`DATABASE_URL` wrapper documented in `docs/testing.md`; PASS, 2 passed in 0.32 s. Local Compose PostgreSQL reported healthy. No credential values were printed or recorded.
- **Static checks:** Ruff format check, Ruff lint on changed canopy source and test, and `git diff --check` passed.
- **Scope:** These results verify synthetic math/segmentation and local persistence/ingestion integration. They do not replace M2 production extraction, independent mask-quality evaluation, full-corpus ingestion or the blocked full-suite run.

## 2026-12-03 — CVAT pilot pixel-metric diagnostic

- **Reference artifact:** User confirmed this is the 10-image CVAT mask pilot they annotated. ZIP SHA-256: `bd875c6e89fa3745cee36defe17c76d31c77b8ce27ce25dc7814a73a6c96253e`. The 10 embedded JPEGs hash-match standardized corpus images 1–10; source, class-mask and instance-mask dimensions are 1024×768. `labelmap.txt` defines background, branch, foliage and ignore; no unknown class colors or ignore pixels were found.
- **Run:** One-off inline Python diagnostic, no tuning, using current defaults `canopy-hsv-experimental-v2` and `branch-hsv-experimental-v1`, with the trunk-independent fallback ROI. Compared full-frame predicted masks to `SegmentationClass` masks, excluding ignore pixels. Empty/empty cases were excluded from overlap means; empty reference masks were not treated as verified negatives. The fallback ROI is uncalibrated, so all dependent feature values remain invalid.
- **Results:** Foliage: 7/10 reference masks and 9/10 predictions were nonempty; 1 empty/empty. Macro IoU 0.483 (n=9; median 0.630), Dice 0.584 (n=9; median 0.773), precision 0.679 (n=9; median 0.865), recall 0.672 (n=7; median 0.751). Branch: 9/10 reference masks and 7/10 predictions were nonempty; no empty/empty. Macro IoU 0.0028 (n=10; median 0.00018), Dice 0.0056 (n=10; median 0.00036), precision 0.454 (n=7; median 0.588), recall 0.0468 (n=9; median 0.00036).
- **Per-image IoU:** The values below are descriptive only; `empty/empty` is not counted as a perfect score.

  | Image | Foliage | Branch |
  | --- | ---: | ---: |
  | 1 | 0.2834 | 0.0231 |
  | 2 | 0.7490 | 0.0000 |
  | 3 | 0.6297 | 0.0018 |
  | 4 | empty/empty | 0.0000 |
  | 5 | 0.0000 | 0.0024 |
  | 6 | 0.7394 | 0.0000 |
  | 7 | 0.6808 | 0.0000 |
  | 8 | 0.7913 | 0.0004 |
  | 9 | 0.4723 | 0.0000 |
  | 10 | 0.0000 | 0.0006 |
- **Interpretation/status:** This is a development-only diagnostic on a small, unreviewed pilot whose branch masks were previously observed as sparse. It indicates that the current default branch detector misses most annotated branch pixels; it does not establish accepted real-image quality or justify tuning/production use. The pilot images were already processed and are not an untouched independent evaluation set. No independent reviewer/adjudication or annotation-provenance record is available. `AC-Q-FOLIAGE` and `AC-Q-BRANCH` remain BLOCKED.
