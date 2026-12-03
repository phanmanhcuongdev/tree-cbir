# TASK-C execution log

## 2026-12-02 — Local setup and Stage I starting point

- Scope: prepare the checkout and environment requested by the workspace user,
  who identified TASK-C as their package. No feature implementation or real-image
  acceptance is claimed in this setup entry.
- Workspace: `E:/Projects/HCSDLDPT`.
- Remote: `https://github.com/phanmanhcuongdev/tree-cbir.git`.
- Base: remote `develop`, `2a330fbfa54a05f4e49086652c3b51e17f535589`.
- Local branch: `feature/root-context`, created from `develop` with no initial edits.
- The shared task index still records `UNASSIGNED`; this entry does not invent a
  named assignee or a project-owner approval record.
- Read `AGENTS.md`, the quickstart, TASK-C/progress, requirements, architecture,
  feature specification, module contract, testing/acceptance, ownership/workflow,
  decision register, and the repository's five manual skills. Inspected the root
  placeholders and `synthetic_tree_factory` before planning TC-01.

### Environment and reproduction

The shell initially had no Git executable on PATH and no project-compatible
Python. Installed CPython 3.14.3 using the existing `uv` executable. Downloaded
official MinGit 2.56.1.windows.2 to a user-local tools directory and verified the
archive against the release asset's SHA-256 digest. No Git identity was configured.

MinGit executable for this machine:
`C:/Users/phant/AppData/Local/CodexTools/tree-cbir/MinGit-2.56.1.2-64-bit/cmd/git.exe`.
It can be invoked by absolute path; it was not added to the persistent user PATH.

Commands executed from the workspace (Git commands use the executable above):

```powershell
git clone --branch develop https://github.com/phanmanhcuongdev/tree-cbir.git .
git status --short --branch
git log -1 --oneline develop
git switch -c feature/root-context develop
& 'C:/Users/phant/.local/bin/uv.exe' python install 3.14.3
& 'C:/Users/phant/.local/bin/uv.exe' venv --seed --python 3.14.3 .venv
./.venv/Scripts/python.exe --version
./.venv/Scripts/python.exe -m pip install --only-binary=:all: -r requirements-dev.txt -c constraints-win-py314.txt setuptools==84.2.1
```

Dependency installation completed successfully with the repository's Windows
constraints. Installed `tree-cbir==0.1.0` in editable mode without dependency
resolution or build isolation. Verification commands:

```powershell
./.venv/Scripts/python.exe -m pip install --no-deps --no-build-isolation -e .
./.venv/Scripts/python.exe -m pip check
./.venv/Scripts/python.exe -m pytest -v tests/unit/test_component_contracts.py
git diff --check
```

| Check | Outcome | Timing |
| --- | --- | --- |
| Pinned dependencies and editable installation | PASS, exit 0 | Not instrumented |
| `pip check` | PASS, exit 0; no broken requirements | 1.884 s wall time |
| T2 component contracts | PASS, exit 0; 14 passed, 0 failed, 0 skipped | Pytest 0.52 s; subprocess wall time 2.739 s |

Local evidence is in `outputs/evaluation/task_c_setup_2026-12-02/`:
`pip_check.log`, `component_contracts.log` and `results.json`. This directory is
ignored by Git. A checksum manifest records these files and a recovery checkpoint.
The checkpoint contains the scoped tracked-file patch plus the new execution log
at its repository-relative path. Base SHA is the `develop` SHA recorded above.
No commit was made because this machine has no configured Git author identity;
no identity was inferred or set. No remote branch or PR was published.

Only `docs/tasks/progress/TASK-C.md` and this task log change in the checkout.
Setup/T2 are PASS; TC-01–TC-07 and all Task C feature/quality/integration acceptance
criteria remain unverified. The existing 14 tests establish the shared contract
baseline, not an implemented root/context or retrieval algorithm.

### Next implementation step

Start TC-01 in `src/tree_cbir/segmentation/root.py`,
`src/tree_cbir/features/root.py`, task-local `root_*.py` helpers as needed, and
`tests/unit/test_root_*.py`. Keep all TC-01–TC-07 checklist items incomplete until
their matching evidence exists.

1. Define a root observation/measurement boundary that reuses the existing
   `ComponentSegmentation[RootGeometry]` and optional trunk observation.
2. Test X20–X25 against independent expected values on known masks, including
   width support, skeleton length and base-connected root departures.
3. Cover complete/missing trunk, uncertain base, unreliable or zero width,
   confirmed absence and uncertain empty masks. An estimated ROI alone must not
   produce a reliable detection; X22 requires positive measured trunk width.
4. Version experimental configuration and carry A12–A14/A20 calibration and
   interpretation decisions forward. Do not promote fixture assumptions to a
   production profile.

Stage I uses synthetic data only and needs neither PostgreSQL nor the 507-image
corpus. Later real-data validation depends on accepted A/B components, M2 extractor,
M3 gallery/fit and frozen references. No real-image quality, ranking or UI result
has been measured in this setup step. Algorithm-improvement rounds used: 0.

## 2026-12-02 — Implementation roadmap

Planning only: this roadmap completes no TC-* item and changes no production
profile. Use the package checklist and progress record as the completion index.

### Development approach

First validate numerical features on known observations, then validate image
segmentation, then integrate retrieval. Reuse canonical preprocessing, shared
result types and utilities. Keep segmentation, measurement, semantic labels,
ranking, orchestration and presentation separate. Introduce component-local typed
configuration and reproducible versions rather than unexplained thresholds.

Start with a classical-CV baseline. An explicitly versioned supervised alternative
trained only on authorized group-owned data is an option if development evidence
justifies it. It is not a prerequisite. Use no pretrained vision model, external
AI inference, learned replacement embedding or filename-specific production rule.
At most three meaningful additional algorithm-improvement rounds are available
by default across this package; feature-math tests are not segmentation tuning.

### Stage I — Independent, fixture-based delivery

| Order | Work and proposed method | Reviewable output and completion evidence |
| --- | --- | --- |
| TC-01a | Define the root observation boundary using shared RootGeometry and optional trunk geometry. Calculate X20/X21 on masks; X22 on eligible thickness samples and measured trunk width; X23 on a configured skeleton graph; X24 on supported base-connected departures; X25 on the full-image edge map restricted to the root mask. | Root feature implementation and independent, hand-computed tests for all six positions, float64/bool contract, finite storage values and per-feature reasons. This is a checkpoint within TC-01, not completion of real-image segmentation. |
| TC-01b | Complete root observation handling: trusted vs estimated ROI, positive observation vs confirmed absence vs uncertainty, missing/uncertain base and width, skeleton support and boundary/junction exclusions. Count exterior skeleton components connected to the base anchor, excluding unrelated fragments. | Complete TC-01 fixture evidence, including uncertain/missing trunk, unreliable/zero width, isolated fragments, branching/rejoining paths and empty observations. X22 must remain invalid without a positive measured canonical trunk width. |
| TC-02 | Form the known tree/root union. Build disjoint ground and background masks with explicit exclusion and lower-ROI provenance. Calculate color fractions, population grayscale variance, edge fraction and unique in-mask line length per area. Detect edges/lines before region masking. | Context source and tests for X26–X37, cutoff boundaries, clipping/duplicate lines, incomplete exclusions, and mask disjointness. Supply M1 root/context interfaces, versions and diagnostics to A/B. |
| TC-03 | Implement a pure ranking layer over a deterministic in-memory gallery. Use the A22/A23 bounded shared-valid distance proposal as an explicit candidate profile. Search all eligible records and sort deterministically by score and stable image ID. | Independent hand-calculated score/rank oracle; full/partial/no overlap, constant/unavailable dimensions, wrong versions, malformed weights, context-only overlap, ties and 0–4 eligible results. No DB or real relevance claim. |
| TC-04 | Implement the query service with supplied extractor and gallery/fit readers. Build one Streamlit query workflow and an evaluation runner. Keep labeled synthetic fixtures isolated from production dependencies. | Fixture upload/workflow, results and calculation trace; tests for input errors, missing production dependency, insufficient evidence and fixture labeling. Metric arithmetic tested against explicit fixture relevance labels. |

Do not modify A's extractor/shared contracts or B's normalization/SQL to work
around a missing dependency. Use task-local adapters/read doubles within the
existing boundary and request incompatible interface changes from the owner.

### Ranking candidate and trace

For each group use the frozen active dimensions, excluding fit-unavailable and
constant dimensions. Calculate measured differences on shared valid positions,
and retain the fixed group denominator. The reference candidate is:

```text
D_g = (sum of shared absolute normalized differences + missing active count)
      / active dimension count
D_total = sum_g(weight_g * D_g)
similarity = 1 - D_total
```

Validate query coverage, pair coverage and morphology overlap before ranking.
Never redistribute weights per image when evidence is missing. A missing
coordinate must not improve the score or eligibility. A group with no active
dimensions has zero weight in the predefined index profile. Record shared counts,
measured and effective distances, weights, contributions and eligibility reasons.
Final production metric/weights/coverage remain pending A22/A23 decisions; numeric
fixtures use explicit assumptions and are not production sign-off.

### Stage II — Actual images and integration

| Order | Dependency and action | Completion evidence |
| --- | --- | --- |
| TC-05 | Consume A's accepted trunk base/width/mask and B's accepted canopy/branch observations. Start a classical root-candidate baseline in the trunk-base ROI using component-local appearance/edge/morphology/connected-structure logic. Validate lower ROI/context exclusions on development images; preserve uncertainty where support is inadequate. | Freeze selected settings after development comparisons. Report root positive/negative/unknown cases and false positives; separate ground/background pixel quality and contamination; publish component profiles and limitations for M2. Do not claim full-corpus quality from selected examples. |
| TC-06 | Receive A's M2 production extractor and B's M3 candidate read API, normalized records, validity and gallery/fit IDs. Replace doubles and retain the same ranking core. | Same canonical preprocessing and compatible versions; exhaustive eligible-rank reference agreement, actual trace, reproducible database integration, explicit production failures, approved final ranking profile. |
| TC-07 | Freeze query/gallery lists, independent relevance rubric, extraction/fit/ranking profiles and evaluation settings before held-out runs. Compare full-vector retrieval with declared ablations and weight variants. | Precision@5; Recall@5 only with known relevant totals; completion/coverage, failures and latency with denominators. M4 real unseen-image Top-5 demo plus a separate degraded case, screenshots/trace and reproduction instructions for A's combined report. |

References and labels for real segmentation/retrieval must have independent,
authorized provenance. Holdout results cannot be used to retune the same method
and then presented as an untouched test. Exact rank correctness and human-judged
relevance are separate outcomes. Quality targets and sufficient reference-case
coverage remain subject to A24; missing judgments cannot establish relevance.

### Coordination and delivery

- A supplies trunk observation semantics, shared extraction registration and the
  M2 extractor/profile. Request changes to A-owned files through A.
- B supplies the selected canopy ROI and foliage/branch masks, normalization fit,
  exact candidate reads and the M3 gallery/bootstrap. C consumes these interfaces
  and owns ranking; SQL and Min-Max fitting remain B's responsibility.
- Project-owner decisions needed for production include root departure semantics,
  context/color and exclusion choices as applicable, ranking weights/coverage and
  quality/relevance acceptance. Continue explicit fixture work while those
  production choices remain open.
- Keep the single query UI focused on upload, query inspection, eligible results
  and the reconstructable calculation trace. Extra pages are outside the initial
  delivery plan.
- After each meaningful checkpoint run the relevant focused tests, update the
  task checklist/progress/log and preserve a recoverable code checkpoint.
  Shared synthetic contracts remain a cross-cutting check. Run real integration
  only when its prerequisites are available.
- Prepare separate reviewable changes for root/context, retrieval and UI/evaluation
  against develop, as required by TASK-C. Do not publish fixture quality as actual
  performance or mark later gates complete before their evidence exists.

Immediate work unit: TC-01a root measurement contract and X20–X25 mathematical
tests. No new test run is needed for this documentation-only roadmap.

## TC-01 fixture checkpoint

Implemented observe_roots in segmentation/root.py and measure_root_features in
features/root.py. The caller supplies the observed mask, its state and the
full-image edge map. The adapter computes the box and skeleton on the canonical
grid. The measurement profile root-math-v1 records its explicit experimental
anchor radius and minimum exterior component length. A14 calibration remains open.
Border contact conservatively invalidates extent, thickness, length and departure
count. Unknown observations return six invalid flags.

The independent fixture tests in tests/unit/test_root_features.py cover the six
values on a strip, exact area and edge counts, diagonals, a detached fragment,
a rejoining loop, clipping, missing and unreliable trunk inputs, a singleton and
confirmed versus uncertain empty masks. Run from the repository root with:

    ./.venv/Scripts/python.exe -m pytest -q tests/unit/test_root_features.py tests/unit/test_component_contracts.py --junitxml=outputs/evaluation/task_c_tc01/tests.xml

Exit 0, 28 passed in 2.03 s (14 root, 14 shared). Ruff check passed on the two
source files and new test file. Fixture evidence only. Real root detection from
RGB, annotation comparisons and selection/calibration on development images
belong to TC-05. Algorithm improvement rounds used on actual images: 0.
Next fixture task is TC-02. Local recovery files and hashes are in
outputs/evaluation/task_c_tc01/checkpoint/ against the base listed above.

## Stage I implementation and fixture handoff, TC-02 to TC-04

TC-02 exposes observe_context(lower_roi, components, version, roi_source, roi_reliable)
and measure_context_features(rgb, observation, config). Pass trunk, canopy, branch
and root observations keyed by FeatureGroup. The result includes canonical masks,
source, unresolved exclusions and numeric validity reasons. Missing observations
invalidate the context measurements. Empty trustworthy regions invalidate just the
six dimensions using that region. HSV predicates and detector parameters belong to
a versioned profile. The tests pin color endpoints, variance, edge fractions,
duplicate/reversed lines and clipping across exclusions.

TC-03 implements exhaustive ranking in similarity.py. rank consumes compatible
normalized records and an explicit fit/profile, applies the proposed missing cost
and returns eligible count, ordered matches, per-group contributions and rejected
candidate reasons. The fixture requires shared positive-weight trunk or canopy
evidence. Tests cover independent arithmetic, missingness, coverage, ties,
incompatible profiles, duplicate IDs, constant dimensions and invalid weights.

TC-04 wires preprocessing, extraction and ranking through services/retrieval.py,
the local Streamlit app and scripts/evaluate.py. The synthetic palette adapter
measures X4 and X9 and invokes the root/context measurement code for X20-X37.
Gallery fit and scoring profiles are fixture-fit-v2 and fixture-a22-v1. Fixture
thresholds and weights are experimental. Upload the provided PNG, inspect the
query masks, raw values, scoring dimensions and the group trace, and repeat
with the three-record option. Production mode reports the missing M2/M3 inputs.

Run from the checkout using the local venv:

    ./.venv/Scripts/python.exe -m streamlit run app.py
    ./.venv/Scripts/python.exe scripts/evaluate.py --fixture
    ./.venv/Scripts/python.exe -m pytest -q tests/unit/test_context_features.py tests/unit/test_similarity.py tests/unit/test_retrieval.py tests/unit/test_demo_ui.py tests/unit/test_component_contracts.py tests/unit/test_root_features.py --junitxml=outputs/evaluation/task_c_stage1/tests.xml

44 passed, 0 failed or skipped, 8.13 s, exit 0. Focused Ruff check passed.
Fixture evaluation for size 25 returned tree-28, tree-22, tree-16, tree-34,
tree-40 from seven eligible records. Two gallery records satisfied the
predefined size-based relevance rule. The local evidence directory contains
tests.xml, fixture_metrics.json and checkpoint/ with patch and new file copies.

TC-05 needs accepted upstream trunk/canopy/branch observations and authorized real
images and references. Local standardized data contains only .gitkeep. TC-06 and
TC-07 require M2, M3 and frozen evaluation profiles/judgments. Remote develop had
the original base during this run. No new real-image quality results or tuning
rounds. No remote publication.

## TC-05 experimental root candidate (partial)

Added segmentation/root_candidate.py and tests/unit/test_root_candidate.py. The experimental
candidate uses measured trunk geometry and basal bark Lab color to select connected pixels
outside the trunk. Component version includes a configuration fingerprint. Fixture-only
parameters were 4, 1 and 4 trunk widths (horizontal, above, below) and Lab distance 5.
Positive candidates remain partial and empty searches uncertain pending real validation.
The context handoff excludes all candidate pixels and flags unresolved root evidence.

    ./.venv/Scripts/python.exe -m pytest -q tests/unit/test_root_candidate.py tests/unit/test_root_features.py tests/unit/test_context_features.py --junitxml=outputs/evaluation/task_c_tc05_candidate/tests.xml

24 passed in 2.12 s including 5 new cases. Focused Ruff passed. No development-image tuning
round ran. The checkout contains no dataset JPEGs. Remote develop remains at the original
base with canopy/branch placeholders. Resume with compatible real A/B observations and
authorized development images with independent root, ground and background references.
Measure attached soil/grass false positives, root misses and context contamination. No
real segmentation acceptance or M2 handoff yet.

## 2026-12-03 — Develop sync and C M1 consumer handoff

### Identification and scope

- TASK-C, P06/P07/P10/P11 and evaluation preparation for P12; overall **PARTIAL**.
  Mathematical/fixture integration is verified. Real-image TC-05–TC-07 remain
  **BLOCKED**, not complete or LIMITED.
- The workspace user requested continuation of their Task C and supplied the
  team message to pull the merged A work. No named claim was invented in A's
  shared index. The workspace claim note and this task's progress carry that gap.
- Branch: `feature/root-context`. New base/HEAD:
  `23a9e3cb4f2375f831e4b803005f5d9de2e4283f`, merged TASK-A Stage I PR #1.
  Remote: `origin`, `https://github.com/phanmanhcuongdev/tree-cbir.git`.
- Reviewed the updated AGENTS, workflow, A's M1 handoff, ComponentInputs,
  registrations/profile identities and dependency guards. Reused the five task
  skills. No A/B-owned source, schema, shared contract or release file was edited.

### Synchronization and preservation

Git was invoked through the machine-local MinGit executable recorded above.
Before synchronization, saved the binary tracked diff and eight new task files
with SHA-256 hashes under
`outputs/evaluation/task_c_resume_2026-12-03/pre_pull_checkpoint/` at base
`2a330fbfa54a05f4e49086652c3b51e17f535589`.

```powershell
git status --short --branch
git fetch origin
git log --oneline --decorate -10 origin/develop
git diff --stat HEAD origin/develop
git stash push --include-untracked -m 'TASK-C pre-pull 2026-12-03 recovery'
git merge --ff-only origin/develop
git stash pop
git fetch . refs/remotes/origin/develop:refs/heads/develop
```

Fast-forward and stash restoration succeeded without conflicts. The local
`develop` ref was also fast-forwarded from the fetched, reviewed remote ref
without switching away from the working feature branch. All prior Task C
work was retained. The incoming task checklist guidance and local checked Stage I
items were both retained. No reset, force push or remote write was used.

### Completed code and interfaces supplied to A/B

1. **TC-05 / M1 preparation**: new
   `segmentation/root_component.py::make_root_registration(candidate, measurement,
   canny_low=..., canny_high=...)` consumes `ComponentInputs.trunk`, runs the RGB
   basal-bark candidate and returns a typed root ComponentResult. Its version pins
   candidate/math/edge settings and numerical dependencies. Candidate roots stay
   PARTIAL/UNCERTAIN and do not acquire valid measurements through registration.
   Missing, unreliable or absent base/width remains an abstention. The callback
   works with A's actual Hybrid adapter on a synthetic RGB scene; this is API
   compatibility evidence, not real-image quality.
2. **TC-02/TC-05 / context M1 preparation**: `observe_context` accepts optional,
   explicitly sourced independent regional component observations. They must have
   reliable or confirmed-absent status. All supplied known positives are excluded;
   ground and background remain disjoint. Regional quality permits supported
   background measurements while unresolved ground stays invalid (and conversely).
   `measure_context_features` forwards `independent_exclusions` into feature
   diagnostics for A's dependency gates. It preserves legacy reliable observations.
   `context_component.py::make_context_registration(config, select_regions,
   roi_profile=...)` takes an explicit `ContextRegionInput` ROI provider, snapshots
   color predicates and pins the policy/settings/dependencies.
3. **Production boundary**: both new C registrations have FIXTURE kind, explicitly
   pending real validation and approvals. A's orchestrator rejects them in a
   production registry. No production M2 registration was enabled. Independent
   regional observations in tests are synthetic; held-out reference labels must
   never supply runtime exclusions.
4. **TC-06 preparation**: `services/retrieval.py::ExtractorQuery` calls A's
   `extract_features` under a pinned profile. B supplies a callable
   `normalize(FeatureExtractionResult) -> Record` reusing the frozen gallery fit.
   The adapter requires `Record.extractor_id == ExtractionProfile.identity` and
   the expected fit ID; it rejects fixture/production registration mixing and
   invented valid/inactive coordinates. It performs no SQL or fitting. B must
   still supply the real normalizer and complete compatible candidate gallery.
5. **TC-03/TC-04/TC-07 preparation**: an independent scalar oracle checks exhaustive
   five-group scores/eligibility/order on 80 deterministic synthetic candidates.
   `build_query_trace` exports raw and normalized 38-position values, validity,
   mask pixel counts, active dimensions, profile/fit, query coverage, group
   operands/contributions, rejected IDs and actual matches. The UI offers this
   JSON download and a distinct insufficient-query message.
6. **Evaluation runner**: `EvaluationCase` and `evaluate_queries` reuse supplied
   extraction/gallery/ranking dependencies, materialize candidate iterators once,
   check unique query IDs and ID/hash separation, retain failure/abstention cases,
   and report completion, valid/scoring feature counts, median/p95 latency and
   end-to-end versus successful-only relevance metrics with denominators. Unknown
   relevance is null; partial judgments do not silently become negatives, and
   Recall@5 needs a known positive relevant total. Each successful row includes
   the full numeric trace. Timing includes preprocessing, extraction, supplied
   normalization, ranking and trace construction; gallery setup/rendering is
   excluded. Single-run fixture timing is not a production latency benchmark.

The new callback config IDs used for the reproducible test examples are in
`component_versions.json`: root `experimental-root-component`, revision `1`,
`74ce731ff273525bb5c76f6c7d705c7e55fc571bc2289639b6952c28578fc428`;
context `experimental-context-component`, revision `1`,
`cb524fda0c2df596cfe2c4b4631e540bff7b5e2578bcab39d21542023baad9a8`.
The context example uses empty color predicates and the fixture ROI policy;
these IDs are not approved production profiles.

### Validation and reproducibility

All commands use `./.venv/Scripts/python.exe` from the repository root.
Evidence directory: `outputs/evaluation/task_c_resume_2026-12-03/` (local/ignored).

| Check | Command after interpreter prefix | Observed result / artifact |
| --- | --- | --- |
| Post-pull baseline | `-m pytest -q tests/unit/test_component_contracts.py tests/unit/test_extractor.py tests/unit/test_root_features.py tests/unit/test_root_candidate.py tests/unit/test_context_features.py tests/unit/test_similarity.py tests/unit/test_retrieval.py tests/unit/test_demo_ui.py --junitxml=outputs/evaluation/task_c_resume_2026-12-03/baseline.xml` | Exit 0; 87 passed, 0 failed/skipped, 29.10 s. |
| C M1 callbacks and context math | `-m pytest -q tests/unit/test_root_component.py tests/unit/test_context_component.py tests/unit/test_context_features.py --junitxml=outputs/evaluation/task_c_resume_2026-12-03/m1_callbacks.xml` | Exit 0; 15 passed, 6.68 s. Initial local integration test had one failure because its legacy branch fixture omitted A's new `canopy_roi_used`; corrected only C's test adapter to declare the selected ROI, then verified. No shared fixture or assertion was weakened. |
| Query adapter checkpoint | `-m pytest -q tests/unit/test_retrieval.py --junitxml=outputs/evaluation/task_c_resume_2026-12-03/query_adapter.xml` | Exit 0; 5 passed, 5.68 s before subsequent evaluation/trace cases. |
| Batch evaluation checkpoint | `-m pytest -q tests/unit/test_retrieval.py --junitxml=outputs/evaluation/task_c_resume_2026-12-03/evaluation_runner.xml` | Exit 0; 7 passed, 6.51 s before the final trace serialization case. |
| UI / trace checkpoint | `-m pytest -q tests/unit/test_retrieval.py tests/unit/test_demo_ui.py --junitxml=outputs/evaluation/task_c_resume_2026-12-03/ui_trace.xml` | Exit 0; 9 passed, 14.42 s before the final trace case. Upload, actual changed fixture ranking, bad bytes, three-result degradation and production-unavailable mode exercised. |
| Exhaustive oracle | `-m pytest -q tests/unit/test_similarity.py --junitxml=outputs/evaluation/task_c_resume_2026-12-03/exact_oracle.xml` | Exit 0; 7 passed, 0.34 s. |
| Integrated unit regression | `-m pytest -q -p no:cacheprovider tests/unit --deselect=tests/unit/test_trunk_annotations_and_splits.py::test_annotation_rasterization_and_dimensions --deselect=tests/unit/test_trunk_annotations_and_splits.py::test_curated_dataset_splits_disjoint_and_complete --junitxml=outputs/evaluation/task_c_resume_2026-12-03/unit_regression.xml` | Exit 0; **220 passed, 0 failed/skipped, 2 deselected/BLOCKED**, 93.06 s. Includes all final Python changes. The two historical A tests require private annotation/split artifacts; no sealed split was opened. |
| Task hygiene | `-m ruff check <19 changed task Python paths>` and `-m ruff format --check <same paths>` | Exit 0 for both; logs `ruff_check.log` and `ruff_format_check.log`. Only owned Python paths checked/formatted. |
| Dependencies / whitespace | `-m pip check`; `git diff --check` | Both exit 0. No broken requirements. No dependency changes. |

Fixture comparison command (exclusive-create output refuses to overwrite prior
frozen results; choose a fresh output filename for reruns):

```powershell
./.venv/Scripts/python.exe scripts/evaluate.py --fixture --comparisons --output outputs/evaluation/task_c_resume_2026-12-03/fixture_comparisons.json
./.venv/Scripts/python.exe -m streamlit run app.py
```

The fixed query has synthetic size 25 and predefined relevant IDs `tree-22` and
`tree-28`. Baseline (`fixture-a22-v1`, `fixture-fit-v2`, `fixture-palette-v2`)
returns `tree-28, tree-22, tree-16, tree-34, tree-40`; 7 eligible, 5 results.
Predeclared no-root, no-context, trunk/canopy and two weight-priority variants
each complete 1/1 fixture query, Precision@5 0.4 and Recall@5 1.0. Some lower ranks
change as recorded in JSON. These six runs demonstrate arithmetic/comparison
wiring only. They establish no real relevance, optimum weights or quality gain.
Algorithm-improvement rounds on actual development images remain **0**.

UI walkthrough: start the command above, keep the labeled synthetic mode, download
or upload its PNG, run the query, inspect masks/values and group calculations,
download JSON, then repeat with the three-image option or invalid bytes. Real
gallery mode explicitly reports pending M2/M3. This is T3 fixture evidence; T6
real upload/demonstration remains BLOCKED.

### Dataset verification and failed prerequisite

The user identified a local image folder during this turn. Located
`E:/Projects/HCSDLDPT/500 Ảnh` and audited its files without running inference or
altering any image. It contains 449 files: 428 JPG, 1 JPEG, 10 WEBP and 10 AVIF;
179,807,440 bytes and 449 unique SHA-256 values. Both filename-based and full
content-hash checks against all source and output hashes in the accepted 507-row
P02 manifest found **0 matches**. Renaming alone does not explain the mismatch.
Evidence: `local_dataset_audit.json` and `local_dataset_hash_audit.json`.

The initial PowerShell-to-Python inline probe lost a non-ASCII path character;
the corrected audit discovered the actual directory by its filesystem name and
hashed all files. The results above are from the corrected audit, not that probe.

The official Drive page was reachable via an HTTP read and showed 50 JPEG names
in its initial listing; this does not establish a downloaded/checksummed corpus.
No replacement images were collected. No local unverified image was ingested,
converted, used for tuning, copied into a checkpoint or staged. The user was
informed of the mismatch, asked for verified DATA-STD/RAW and replied that no
other version is currently available. Dataset verification therefore remains
**BLOCKED**. Preserve the supplied folder unchanged as user work.

### Acceptance and next action

| Layer / criterion | State | Action / accountable dependency |
| --- | --- | --- |
| C's mathematical and fixture integration, TC-01–TC-04 plus M1 consumer compatibility | PASS within the logged synthetic scope | A/B review C's callbacks, version pins, exclusion behavior and query normalizer boundary. Whole-team M1 still requires team confirmation. |
| TC-05, real AC-X20–X37 / AC-Q-ROOT / AC-Q-CONTEXT / AC-P06/P07 | BLOCKED | Obtain verified DATA-STD/RAW, approved development split and independently authored root/ground/background references; consume accepted B providers, then run/freeze the bounded candidate comparison. |
| TC-06 / production AC-P10 | BLOCKED | A supplies accepted M2 registry/profile; B supplies M3 complete gallery, valid-only frozen fit and candidate read API. Approve A22/A23. Do not substitute C's fixture normalizer/gallery. |
| TC-07 / real AC-P11 / C's P12 / M4 | BLOCKED | Freeze A24 relevance protocol and unseen split, then run real evaluation plus successful Top-5 and separately degraded UI examples. No real relevance metric or screenshot exists yet. |
| Full artifact/DB regression | BLOCKED where prerequisites are absent | A's two private artifact tests were explicitly deselected. No production PostgreSQL/gallery test was claimed or simulated. |

The owner must resolve applicable A14/A18/A19 and A22–A24 decisions; no LIMITED
approval is inferred. Request B's `normalize(result) -> Record` and exhaustive
read handoff and A's M2 profile through their owned paths. Shared status/contract
documentation stays with A. No further image tuning is justified without the
verified inputs, references and development split.

### Recoverable checkpoint

No local commit was possible because Git author identity remains unset; none was
guessed or configured. No remote branch/PR/merge was published. Final cumulative
patch and new-file copies are in
`outputs/evaluation/task_c_resume_2026-12-03/checkpoint/` against full base SHA
`23a9e3cb4f2375f831e4b803005f5d9de2e4283f`. `manifest.json` records each recovery
file's SHA-256. Only the 22 explicit Task C source/test/document paths are included;
the unverified image folder and other user artifacts are excluded. A separate
`evidence_sha256.json` covers this run's results. Previous checkpoints remain intact.

To resume, verify hashes, branch and diff first. On this workspace retain the
current edits. To restore elsewhere, use an isolated clean checkout at the full
base SHA, run `git apply --check` on `tracked.patch`, apply it, then restore the
new files at their recorded repository-relative paths. Follow TC-05's next action
after the authorized dataset/reference and upstream gates become available.

## 2026-12-03 — Stage I publication preparation

The workspace user explicitly authorized pushing Task C to Git so other packages
can consume the completed independent work. Publication scope is TC-01–TC-04 and
the recorded fixture/development M1 callbacks plus integration preparation.
TC-05–TC-07 remain open; no production quality or real-data acceptance is claimed.

Pre-publication fetch confirmed `origin/develop` still at
`23a9e3cb4f2375f831e4b803005f5d9de2e4283f` and no remote C branch. The tracked
diff exactly matched `checkpoint/tracked.patch`, and all 12 new task files exactly
matched the checkpoint copies. The preserved regression XML confirms 220 passed,
0 errors/failures/skips; the two artifact-dependent A cases remain deselected and
BLOCKED. Code and dependencies have not changed, so that evidence is reused.
Only documentation is updated for publication. A non-mutating
`git -c credential.interactive=false push --dry-run origin HEAD:refs/heads/feature/root-context`
succeeded; remote authentication is available. Git author name/email were absent
and were requested from the user without guessing an identity.

Separately, the user requested removal of the unverified image collection. Its
449 image files and directory were moved to the Windows Recycle Bin; subsequent
checks confirmed that `500 Ảnh` is absent and Task C source/checkpoint remain
present. The earlier dataset audit describes the pre-removal state. Images and
private ignored evidence are excluded from the outgoing commits.

The user supplied `phanthek2@gmail.com` for Git author identity. Configured only
this repository with that email and display alias `phanthek2`; global Git settings
were unchanged. Created the following small, scoped commits:

- `8fbe25f`: root/context segmentation, measurements, development registrations
  and component tests (TC-01/TC-02 and M1 preparation).
- `6e148f6`: exact ranking, pinned query adapter, JSON trace, evaluation runner
  and retrieval/math tests (TC-03/TC-04).
- `4ea65f4a523985a5fb7bf3f2e86d3e7ff6ca9547`: labeled synthetic UI and UI tests
  (TC-04). This is the cumulative code checkpoint; later docs do not change it.

Scoped publication checks passed: Ruff lint and format on 19 Python files,
whitespace check, literal credential scan on all 22 outgoing task paths, and
comparison to the previously tested checkpoint. No new algorithm change or
real-image tuning occurred. Only the 19 owned Python files and three Task C
documents are included. Historical local recovery paths remain in this log for
provenance; teammates can reproduce the synthetic checks from the branch without
those ignored files.

Publication target: `origin/feature/root-context`. The handoff is Stage I only:
use A's shared `ComponentInputs` and registrations, review C's fixture pins and
regional exclusion evidence, and keep production registry/gallery dependencies
explicitly unavailable. C's proposal for B remains
`normalize(FeatureExtractionResult) -> Record` with exact extraction profile
identity, frozen fit ID and a complete candidate read. A/B should review those
interfaces before production M2/M3 integration. The PR base is `develop`; no direct
push or merge to `develop`/`main` is part of this publication.

Publication succeeded with
`git -c credential.interactive=false push --set-upstream origin feature/root-context`.
GitHub created the remote branch and local upstream tracking was set. A separate
`git ls-remote --heads origin refs/heads/feature/root-context` confirmed published
head `4b8e1d900e07e2ea05febb696361b148cf0eb2f0` exactly matched local HEAD. The
following documentation-only confirmation retains code checkpoint `4ea65f4`.
Remote verification is also recorded locally in `publication_result.json`.
No PR was opened or merged by this push. Teammates can review the
[published branch](https://github.com/phanmanhcuongdev/tree-cbir/tree/feature/root-context)
or prepare a [PR against develop](https://github.com/phanmanhcuongdev/tree-cbir/compare/develop...feature/root-context?expand=1).

## 2026-12-03 — Independent preparation for TC-05–TC-07

### Scope, readiness and references

The user requested completion of remaining C-owned work that can proceed without
new A/B artifacts. Resumed clean `feature/root-context` at published base
`424252efc900edd1f17f1eb6f55eabaa452872ef`; fetch found no newer A/B/develop work.
Re-read task/progress, five repository skills, updated A handoff, ownership,
acceptance and the canonical real-image evaluation protocol. No additional agent
was delegated. All edits stay in C-owned paths and add no dependencies or SQL.

Delivered independent preparation **TC-05-P, TC-06-P and TC-07-P**. These are
preparation checkpoints, not completion of TC-05/06/07, not M2/M3/M4 acceptance,
and not an owner-approved LIMITED release. Numerical and runtime-boundary
verification is **PASS on synthetic/test-double inputs**. Real quality and live
integration remain **BLOCKED** by verified data, independent references/splits,
accepted A/B producers and the applicable owner decisions. Real-image
algorithm-improvement rounds remain **0**; no images or sealed artifacts were
restored, predicted, annotated, tuned on or collected in this continuation.

### Changes and reviewable handoff

- **TC-05-P / offline quality:** added bool-mask pixel arithmetic and a
  checksum/provenance-checked saved-prediction scorer in `scripts/evaluate.py`.
  It reports root visibility/abstention/failure counts, visible-reference pixel
  quality including failed/abstained cases, false-positive area/image rate on
  verified negatives, separate ground/background metrics, tree contamination
  and region overlap. Empty/empty overlap and unsupported denominators are null;
  unknown root visibility earns no pixel score. Strict canonical lossless masks,
  independent annotation metadata, tree/root reference consistency and reference
  disjointness are checked. Labels are offline inputs only, never inputs to
  production extraction or normalization.
- **TC-06-P / runtime port:** `RetrievalBackend` takes an accepted production
  `ExtractorQuery`, complete gallery records, gallery ID, exact image hash map and
  supplied image-reader callable. It rejects fixture profiles and incompatible
  snapshots, copies/fixes numeric gallery arrays read-only, and verifies image
  bytes before display. `load_backend` loads only an explicitly configured local
  `module:factory`; factory/normalizer/image-reader error messages are sanitized.
  Query raw values/validity are preserved before a normalizer can mutate them.
  A/B still supply the real implementations; no persistence or fit logic is
  invented in C.
- **TC-06-P / UI:** real mode can consume the supplied backend through
  `TREE_CBIR_BACKEND`; it has a real upload workflow, missing-upload/dependency
  errors, exact ranking and trace display. Missing configuration remains
  unavailable. Synthetic PNG/gallery/sample fallback stays isolated in fixture
  mode. Production-shaped test doubles exercise this path but provide no actual
  M2/M3 artifact or real demonstration evidence.
- **TC-07-P / configuration:** added strict versioned ranking serialization and
  complete-policy digest in `similarity.py`. This identifies changed settings
  even when a profile name is reused. The metric is unchanged. Profile
  serialization carries no owner approval or fitted normalization parameters.
- **TC-07-P / frozen evaluation:** the runner can validate and consume an explicit
  frozen retrieval protocol, verify approved-manifest image membership, image
  bytes/canonical shape, ID/hash/known-group separation, judgment scope/provenance
  and backend gallery/full ranking-policy compatibility. Complete relevance
  requires the full gallery pool; partial relevance never silently supplies a
  recall denominator or treats unknown judgments as negatives. Unknown group
  identities stay disclosed. Query failures retain their denominator and only
  exception classes are recorded. The frozen protocol hash links complete input
  and judgment provenance. Reports retain `quality_gate: NOT_ASSESSED`.
- **Drafts and guide:** the owned Task C checklist now includes a practical
  root/context labeling guide, independent relevance proposal, input schemas,
  commands and proposed A/B runtime port. CLI creates empty draft manifests and
  a clearly uncalibrated ranking proposal without data/approval/profile IDs.
  Drafts cannot run as frozen evaluations and existing artifacts cannot be
  overwritten by generation. Dataset/group/fit custody and human review still
  need the accountable owners; syntactic validation cannot certify them.

Review requests for the accountable owners, not approvals:

| Owner | Request / pending input |
| --- | --- |
| Project owner / A14, A19, A24 | Review `task-c-label-guide-proposal-v1`, the independent reference/ignore rules and actual positive/negative/unknown case coverage/targets before real runs. |
| Project owner / A22–A24 | Review `task-c-relevance-proposal-v1` and the generated ranking starting hypothesis (weights 0.35/0.30/0.15/0.10/0.10, query coverage 0.50, pair 0.45). These are draft development hypotheses, not calibrated or enabled defaults. |
| A / M2 | Supply the accepted production profile and registrations after component review. No shared model/contract/extractor file changed here. |
| B / M3 | Adapt the complete exact-candidate read, frozen-fit normalizer, gallery ID, image hashes and image bytes to the documented port. Query Record validity is scoring validity, a subset of measured raw validity and fit-active dimensions; raw validity is retained separately. Supply fit-corpus provenance proving exclusion of held-out queries, not only a fit ID. |
| C / remaining work | After verified data and approvals arrive, prepare/review independent annotations and judgments, run the bounded development comparison, freeze settings, integrate actual M2/M3 and perform held-out quality/demo. |

### Verification

Run directory: `outputs/evaluation/task_c_independent_2026-12-03/` (ignored/local).
All Python commands below use `./.venv/Scripts/python.exe` from the repository root.

| Check | Exact selector / arguments after interpreter | Result |
| --- | --- | --- |
| Focused final preparation | `-m pytest -q tests/unit/test_root_evaluation.py tests/unit/test_retrieval.py tests/unit/test_demo_ui.py tests/unit/test_similarity.py --junitxml=outputs/evaluation/task_c_independent_2026-12-03/final_focused.xml` | Exit 0, **31 passed**, 0 failed/skipped, 18.57 s before the final report-metadata/error-wrapping changes; final regression below includes those final changes. |
| Integrated unit regression | `-m pytest -q -p no:cacheprovider tests/unit --deselect=tests/unit/test_trunk_annotations_and_splits.py::test_annotation_rasterization_and_dimensions --deselect=tests/unit/test_trunk_annotations_and_splits.py::test_curated_dataset_splits_disjoint_and_complete --junitxml=outputs/evaluation/task_c_independent_2026-12-03/unit_regression.xml` | Exit 0, **234 passed**, 0 failed/skipped, **2 deselected/BLOCKED**, 86.02 s. The same private artifact-dependent A cases remain unavailable. |
| Scoped lint/format | `-m ruff check` and `-m ruff format --check` on app.py, scripts/evaluate.py, services/retrieval.py, similarity.py and the four changed C test files | Both exit 0, 8 files formatted; ruff_check.log / ruff_format.log. |
| New drafts | `scripts/evaluate.py --init-protocols outputs/evaluation/task_c_independent_2026-12-03/drafts --output outputs/evaluation/task_c_independent_2026-12-03/draft_generation.json` | Exit 0; **DRAFT**, three files created, all approval/runtime-data IDs unresolved. |
| Draft cannot claim a frozen run | `scripts/evaluate.py --validate-protocol outputs/evaluation/task_c_independent_2026-12-03/drafts/retrieval_protocol.json` | Expected exit **1**, BLOCKED with a draft/frozen diagnostic. This negative-path check passes; no real evaluation was attempted. |
| Missing producer remains unavailable | `scripts/evaluate.py --protocol outputs/evaluation/task_c_independent_2026-12-03/drafts/retrieval_protocol.json` | Expected exit **2**, requires configured M2/M3 backend; no fixture substitution. |
| Fixture arithmetic compatibility | `scripts/evaluate.py --fixture --comparisons --output outputs/evaluation/task_c_independent_2026-12-03/fixture_comparisons.json` | Exit 0, explicit synthetic mode; retained fixed baseline and five comparison runs. No new weight selection or real relevance claim. |
| Dependency integrity | `-m pip check` | Exit 0; no broken requirements. |
| Publication hygiene | Scoped literal credential scan and `git diff --check` | PASS; no protected data/credentials or external artifacts selected. |

The first backend test run had one assertion mismatch because the test supplied
both an incomplete hash map and a stale fit, so hash validation correctly ran
first. Fixed the test to preserve the full candidate/hash set while changing
only the fit; subsequent focused and integrated checks passed. Initial failure
XML remains in the run directory. No production assertion was weakened.

The only successful production-shaped executions in this turn are explicit
synthetic doubles in test files/temp directories. They must not be counted as
real owner-approved profiles, relevance, corpus evidence, PostgreSQL integration
or the M4 demonstration. No DB acceptance was claimed. The two excluded legacy
tests remain BLOCKED and were not replaced with synthetic evidence.

### Review description prepared for the Task C branch

**Title:** feat(task-c): prepare independent mask evaluation and M2/M3 integration

The branch provides fixture-verified root/context producers and exact retrieval,
plus the C-owned preparation needed before real artifacts arrive: a configurable
production backend port/UI, frozen-input evaluation tools and draft annotation,
relevance and ranking protocols. Stage I TC-01–TC-04 and preparation TC-05-P/06-P/
07-P have synthetic evidence. TC-05–TC-07 real gates remain open. No shared
contract, schema, SQL, normalization fit or production component configuration
was changed. Request A's interface/profile review, B's normalizer/gallery read
review and owner review of the clearly pending protocol decisions. Validation:
234 unit tests passed; two private A checks are explicitly blocked. No image or
reference artifacts are included. Base PR on `develop`; do not merge it as a
completed real-data Task C release.

### Recoverable checkpoint and publication target

Code checkpoint: `f5fe2549a4ba37b14a82a9d2880436e59142467f`, committed with
`feat(task-c): prepare backend and offline evaluation (TC-05-P/TC-06-P/TC-07-P)`.
The commit includes exactly the eight reviewed Python paths, including the new
`tests/unit/test_root_evaluation.py`. The subsequent documentation commit includes
only this log, C's checklist/guide and C's progress record. Git author settings
remain the user-authorized repository-local identity from the earlier push.

Continue the already authorized branch publication to `origin/feature/root-context`
using a normal fast-forward push, then verify local/remote HEAD and a clean
workspace. Keep `develop`/`main` unchanged and do not self-merge a production
release. Final push verification and evidence hashes are retained locally in
`outputs/evaluation/task_c_independent_2026-12-03/`. Teammates can reproduce all
synthetic checks without the private/local artifacts. No PR or owner approval is
implied by publishing this continuation.

Next actionable work requires a state change: obtain verified DATA-STD and
independent development references, approve the proposed protocol and begin
TC-05's bounded real-image study; receive/review the actual A/B M2/M3 interfaces
before final integration, held-out evaluation and demonstration. Until then,
completed independent preparation is preserved and real gates stay BLOCKED.

## 2026-12-03 — Requested follow-up audit

The user asked for another verification of independent-scope completion. Fetch
confirmed no newer incoming branch changes and matching local/remote C head
`8363fa6caae81f355cfb6dfd9a1361b500395a2f`. The workspace was clean. All 20 C
Python files were byte-identical to code checkpoint `f5fe254` and passed scoped
Ruff lint/format; the published diff whitespace check passed. Reused the full
234-pass regression and five CLI smoke outcomes, as code/dependencies are unchanged.

Fresh focused command:

```powershell
./.venv/Scripts/python.exe -m pytest -q tests/unit/test_component_contracts.py tests/unit/test_extractor.py tests/unit/test_root_features.py tests/unit/test_root_candidate.py tests/unit/test_root_component.py tests/unit/test_root_evaluation.py tests/unit/test_context_features.py tests/unit/test_context_component.py tests/unit/test_similarity.py tests/unit/test_retrieval.py tests/unit/test_demo_ui.py --junitxml=outputs/evaluation/task_c_recheck_2026-12-03/tests.xml
```

Exit 0, **117 passed, 0 failed/skipped**, 25.69 s. The selector covers all C unit
tests and the shared component/orchestrator contracts. The two private
artifact-dependent A tests remain outside this focused selector and BLOCKED as
previously documented. `review.json` records the audited head, per-file hashes,
completed independent scope and missing inputs. No algorithm or production code
was changed during this audit; code checkpoint remains `f5fe254`.

Result: no additional actionable independent requirement was identified in this
review. TC-01–TC-04 and preparation TC-05-P/TC-06-P/TC-07-P remain verified within
the synthetic/draft scope. TC-05–TC-07 still require actual data/references,
owner-approved settings and accepted M2/M3 followed by C's real-image work. Root
and context registrations remain fixture-only on purpose; ranking/annotation
proposals remain pending owner review. This audit does not claim real-image or
full-package acceptance. Only the audit log/progress are updated and published.

## 2026-12-03 — Verified DATA-STD arrival and seen-image runtime diagnostic

The user supplied a new `ảnh/standardized` folder. Read-only audit found exactly
507 JPEG images, each matching an accepted `output_sha256` in the P02 manifest;
all 507 expected output records are present and no input image is unmatched.
470 files also equal the historical source hash; the other 37 are the accepted
transformed outputs. This is the correct DATA-STD corpus, distinct from the
previously removed 449-file collection. No original/source archive was supplied.

Preflight checked all destination paths and refused differing existing files.
Copied the 507 files byte-for-byte into ignored `data/standardized/`, preserving
the incoming folder and the tracked acceptance manifest. All images are JPEG,
RGB and 768x1024, passed image integrity checks and matched output hashes again
after copying. The official repository verifier then returned exit 0:

```powershell
./.venv/Scripts/python.exe scripts/verify_dataset.py
# PASS: 507 standardized JPEG RGB images match the manifest
```

Added only the incoming folder to repository-local `.git/info/exclude` so image
binaries are not accidentally published; A's shared `.gitignore` was unchanged.
No images, masks or annotation artifacts were staged. Evidence is local in
`outputs/evaluation/task_c_dataset_2026-12-03/`: `incoming_audit.json`,
`restoration.json` and `verify_dataset.log`.

### Runtime-only development diagnostic

The dataset transfer contains no annotation or split metadata. To avoid selecting
unknown holdout images, used only the six already published, historically seen
AUTO calibration cases: 1.jpg, 10.jpg, 100.jpg, 101.jpg, 102.jpg and 103.jpg, as
documented in `outputs/trunk/p03_2_auto/final_summary.md`. No sealed bundle or
holdout identity list was opened. No image names or labels reached production
inference; IDs select the offline development run only.

Before inference, saved `seen_runtime/freeze.json` with exact image hashes,
selection-source hash, component pins and configuration. Reused A's unchanged
Hybrid adapter and C's unchanged basal-bark candidate parameters (4/1/4 trunk
widths, Lab distance 5; measurement 0.25-width anchor/minimum departure 1 px).
The context diagnostic explicitly uses an **unvalidated/unreliable** lower-quarter
ROI and no approved color predicates. B canopy/branch providers are omitted and
their states remain unavailable. The overall profile kind is FIXTURE, explicitly
an unaccepted development/runtime profile on verified real RGB inputs; it is not
a synthetic-image run, accepted production profile or real-quality evaluation.

Reproduction requires the local untracked frozen diagnostic script/evidence:

```powershell
./.venv/Scripts/python.exe outputs/evaluation/task_c_dataset_2026-12-03/run_seen_diagnostic.py
```

The runner exclusive-creates `seen_runtime`; preserve that immutable result and
use a new same-depth evidence directory for a separately identified rerun. Its
source, freeze, output traces/masks and checksum manifest are local artifacts;
they can be transferred through the approved internal evidence channel if needed.

Observed results:

- **6/6** cases completed without runtime failure and returned 38 finite values
  plus 38 validity flags. Context excluded every returned known trunk/root
  positive with no detected overlap (this is a structural prediction-mask check,
  not comparison against independent tree references).
- Roots: **2 PARTIAL, 4 UNCERTAIN**; **0/6** have valid root measurements. Context:
  **6 UNCERTAIN**, **0/6** have valid context measurements. The conservative guards
  were retained. On these cases only X4–X7 were valid for two trunk observations;
  other slices stayed invalid. Runtime success does not establish useful root
  detection or satisfactory feature coverage.
- Per-case wall times were approximately 2.59, 3.93, 4.52, 2.41, 4.07 and 8.74 s;
  median 4.00 s. These include preprocessing/extraction and mask artifact writes,
  exclude the dataset restoration, use a single seen sample run, and are not a
  production timing benchmark or a comparison to A's historical timing boundary.
- No segmentation quality/relevance scores were computed. The summary explicitly
  retains `quality_gate: BLOCKED`, null reference masks and no production approval.
  No algorithm was changed or selected: **0 improvement rounds used**.

The image prerequisite is now **PASS**. TC-05 quality verification still needs
independently authored root/ground/background reference masks, visibility/ignore
judgments and an approved protocol; this is C's evaluation preparation, not an
extra image format or a requirement to substitute A's trunk labels. Actual M2/M3
and owner decisions remain pending. Code checkpoint is still `f5fe254`; no
production source or dependency changed, so earlier synthetic regression evidence
is retained without repeating unrelated tests.

## 2026-12-03 — TC-05 human-reference workflow

### Scope and actual progress

The user requested further Task C work after clarifying that TC-05–TC-07 are
still incomplete. Resumed clean branch at `50655d61ae99c0b492b6ee7c49a89ae058324309`;
fetch found no new upstream A/B work. The six-image runtime report still has no
valid X20–X37 and no qualified reference masks. No unsupported reliability or
validity flags were enabled to hide that outcome.

Implemented an actionable human labeling workflow for TC-05 in owned paths:
`segmentation/root_annotation.py`, `scripts/evaluate.py` and
`tests/unit/test_root_annotation.py`. It is an offline evaluation utility, not an
additional product query page. Root/context inference imports no annotation
inputs and the P11 app flow is unchanged. No dependency, SQL, shared contract,
producer algorithm, root/color threshold or production registration changed.
Algorithm-improvement rounds remain **0** until qualified development evidence is
available. Actual root/context quality and M2/M3/M4 acceptance remain **BLOCKED**.

### Delivered behavior

- The editor creates a versioned draft project from exact checksum-matching P02
  source images. Default selection is only the six already exposed AUTO
  calibration IDs. It displays original RGB only, never predictions, holdout
  lists, model suggestions or generated reference labels.
- People draw canonical x/y polygons for roots, other tree pixels, ground,
  background, uncertain/ignore and inspected root ROI. The library rasterizes
  exactly that entered geometry using pinned half-up rounding and OpenCV fill.
  Unpainted pixels remain ignored; tree reference includes manually marked roots.
  Overlapping positive classes, unsupported root visibility, uninspected absence,
  invalid coordinates and incomplete reviewer/independence metadata block export.
- Saving appends immutable draft revisions; exports create new reference folders
  with source/mask hashes and annotation author/reviewer/date/version. Export is
  explicitly `reference_draft_not_frozen`, not algorithm acceptance or owner
  approval. Author/reviewer claims must be provided truthfully by people; the
  software cannot certify their identity, independence or annotation quality.
- The loopback-only HTTP interface supports source-image reads and explicit
  manual save/export. It limits POST size/content type, rejects unrelated browser
  origins and case traversal, and rechecks source integrity. No external service
  is used. User messages are in Vietnamese for common labeling errors.
- A binder consumes all reviewed references and the already frozen prediction
  traces. It rejects missing cases, stale unreviewed edits and source-version
  mismatches, verifies reference/prediction masks, retains actual component
  states and records the prediction checkpoint/freeze hash. A missing prediction
  becomes an empty mask only for error accounting; it never becomes confirmed
  absence. The resulting evaluation protocol remains a draft without approval.

### Executed commands and evidence

New ignored evidence directory: `outputs/evaluation/task_c_annotation_2026-12-03/`.
All commands use `./.venv/Scripts/python.exe` from the repository root.

| Check | Command / procedure | Observed result |
| --- | --- | --- |
| Initial polygon/HTTP and pixel math | `-m pytest -q tests/unit/test_root_annotation.py tests/unit/test_root_evaluation.py --junitxml=outputs/evaluation/task_c_annotation_2026-12-03/annotation_tests.xml` | Exit 0, 15 passed, 3.96 s before binder additions. |
| Final focused annotation/binder consumers | `-m pytest -q tests/unit/test_root_annotation.py tests/unit/test_root_evaluation.py tests/unit/test_retrieval.py --junitxml=outputs/evaluation/task_c_annotation_2026-12-03/focused_fixed.xml` | Exit 0, **31 passed**, 0 failed/skipped, 6.25 s. |
| Complete available unit regression | `-m pytest -q -p no:cacheprovider tests/unit --deselect=tests/unit/test_trunk_annotations_and_splits.py::test_annotation_rasterization_and_dimensions --deselect=tests/unit/test_trunk_annotations_and_splits.py::test_curated_dataset_splits_disjoint_and_complete --junitxml=outputs/evaluation/task_c_annotation_2026-12-03/unit_regression.xml` | Exit 0, **245 passed**, 0 failed/skipped, **2 deselected/BLOCKED**, 47.44 s. No private/held-out A artifacts were opened. |
| Browser interaction | Installed Chrome headless, fresh isolated profile, synthetic JPEG/project and temporary local server; actual canvas clicks, unfinished-layer guard, metadata validation, save, reviewed export and reload | **PASS**, `browser_result_v3.json`, captured DOM/log and `annotation_browser_fixture_v3.png`. Browser-generated polygons are explicitly synthetic test fixtures and are never copied into the real project. |
| Scoped hygiene | Ruff lint and format on all 22 C Python paths; whitespace check | PASS, ruff_check.log / ruff_format.log. No new library installed for browser testing. |
| Real project creation | `scripts/evaluate.py --init-annotations outputs/evaluation/task_c_annotation_2026-12-03/human_project --output outputs/evaluation/task_c_annotation_2026-12-03/project_creation.json` | Exit 0, `DRAFT_NO_HUMAN_LABELS_YET`, six source cases, no real references generated. |
| Editor startup | `scripts/evaluate.py --serve-annotations outputs/evaluation/task_c_annotation_2026-12-03/human_project/project.json --port 8766` | Service running at http://127.0.0.1:8766; GET /api/project confirmed six cases. `handoff_state.json` recorded zero reviewed real references at that check. |

An intermediate export test found a UTC alias NameError after import formatting;
fixed the alias and retained the failed focused XML. A browser negative-test
assertion also had a non-ASCII PowerShell input encoding mismatch; corrected the
test harness and verified the final UI on Chrome. Final focused/full tests and
browser check pass. No assertion or runtime quality guard was weakened.

### Handoff and remaining human input

The editor was started as the task's local helper (exec session 57649). It is not
publicly hosted and does not require M2/M3. If the process ends, restart with the
documented command; do not reinitialize over the existing project. All real
annotation changes made through the UI stay private in ignored `human_project`.
No author name, reviewer, reference polygon, absence judgment or independence
declaration was supplied by the agent for actual tree images.

Next action is human input: people annotate/review the selected original images,
then use the documented binder command and record the applicable protocol/owner
decisions before quality scoring. Only then is there qualified evidence to
diagnose/tune C's root/context method within the bounded budget. The current
source tool and data-entry readiness do not complete TC-05. TC-06/TC-07 still need
accepted A/B artifacts and real evaluation. This is a concrete reference-data
handoff, not a claim that all independent C requirements are finished.

Code checkpoint: `68ef1cfd4899ffc721d2c600fe75e7e6d85f0f2d`. The existing six-case
prediction artifacts were produced at `f5fe254`, remain immutable and are not
re-extracted against labels. Publish source/tests and the three owned task docs
through the already authorized `feature/root-context` branch; exclude all actual
and synthetic image/label artifacts, browser profiles and local evidence. No
direct develop/main merge or production approval is implied.

## 2026-12-03 — User-requested replacement annotation images

The user reported that the original six photos lack clearly exposed roots and
requested six different cases. Preserved `human_project`, its eight saved draft
revisions and its live port 8766. No image, draft or existing baseline was
overwritten, deleted or automatically relabeled as absent.

Created `replacement_project` with 120.jpg, 160.jpg, 205.jpg, 333.jpg, 398.jpg and
418.jpg after verifying each source against P02. The first four are named as
development sample candidates in A's `run_slic_experiments`; the last two are
explicit `_NEW_VALIDATION` IDs. Full original split metadata is still unavailable,
so the new project explicitly records candidate/split-confirmation-pending status
and source provenance. No sealed identities or archive contents were opened.
Neither agent inspection nor a model assigned root visibility/positive labels.
Human review must determine whether each image is suitable and its visibility
class. Do not treat the replacement as an independent test or tune until the
development assignment is confirmed.

Added `--annotation-images`/`--selection-ref` CLI support and provenance metadata
for newly created projects. Custom CLI IDs require an explicit selection reference;
new directories remain exclusive-create. The editor header now describes its
development purpose without assuming every custom case was previously inspected.
Only annotation tooling changed; no inference setting or academic semantics did.

Executed the documented initialization and started the new editor on
http://127.0.0.1:8767 (exec session 22348). GET /api/project verified the six new
IDs and zero reviewed new references. The old editor remains available separately.
Source/test checkpoint: `44fc073ae4f15265536974f01212cb98339213d6`.

Focused verification:

```powershell
./.venv/Scripts/python.exe -m pytest -q tests/unit/test_root_annotation.py tests/unit/test_root_evaluation.py tests/unit/test_retrieval.py --junitxml=outputs/evaluation/task_c_replacement_2026-12-03/tests.xml
```

Exit 0, **32 passed**, 0 failed/skipped, 6.25 s. Ruff lint/format on the three
affected Python files passed. The new synthetic test verifies replacement
provenance and preservation of old drafts. The previous full 245-pass regression
is retained rather than rerunning unrelated tests for this narrow tooling change.

Also froze and executed the unchanged-method runtime diagnostic on the six new
cases before opening the new editor: **6 completed, 0 runtime failures**, median
4.63 s including preprocessing/extraction/artifact writes. All root/context
states remain UNCERTAIN and all X20–X37 invalid. This reports pipeline limitations,
not root visibility or segmentation quality. No algorithm changed or was selected;
improvement rounds remain **0**. Original runtime artifacts are preserved.

Private evidence: `outputs/evaluation/task_c_replacement_2026-12-03/` contains
selection.json with exact source-code hashes, the runtime freeze/traces/masks,
summary and tests.xml. The copied runner retained the old calibration-source
digest in its freeze metadata; `selection_provenance_correction.json` explicitly
links the unchanged freeze hash to the correct replacement source ledger. No
frozen result was rewritten and no numerical output or acceptance claim was
changed by that metadata correction.

Next: the human annotator reviews/labels the replacement images. Bind them only
to their matching replacement runtime, not the original six-image run. Retain
old difficult/unknown or reviewed-negative cases for required coverage. TC-05
quality, full split confirmation, protocol decisions and M2/M3 dependencies remain
open. Publish only the tooling/tests and owned notes, excluding all images/labels.

## 2026-12-03 — Plain Vietnamese annotation guidance

User found the annotation terminology difficult. Updated only presentation in
`scripts/evaluate.py`: everyday region names, per-region explanations, three
drawing steps, plain completion/undo/save/review buttons and actionable errors.
Annotation version remains persisted but hidden; optional notes/storage paths
are collapsed. Metadata keys, polygon coordinates, validation, review requirements
and revision persistence are unchanged. No human references were created or
edited by this work. Algorithm improvement rounds remain 0; TC-05 remains open.

Code checkpoint: `ea589f8`. Verification:

```powershell
./.venv/Scripts/python.exe -m pytest -q tests/unit/test_root_annotation.py --junitxml=outputs/evaluation/task_c_annotation_plain_language_2026-12-03/tests.xml
./.venv/Scripts/python.exe -m ruff check scripts/evaluate.py
./.venv/Scripts/python.exe -m ruff format --check scripts/evaluate.py
```

Exit 0: **12 passed**, no failures/skips, 2.80 s; lint/format PASS. Reused the
existing synthetic Chrome browser harness: draw polygons, block unfinished-region
switching and unreviewed export, save/export after explicit fixture review, then
reload persisted polygons/metadata. PASS; result JSON, screenshot and DOM are in
the ignored `outputs/evaluation/task_c_annotation_plain_language_2026-12-03/`.
Browser automation used a separate synthetic project, never the human projects.
Prior broader regression evidence is reused for this presentation-only change.

Started the updated server for the existing replacement project at
http://127.0.0.1:8768 (exec session 41804). Read-only HTTP checks confirmed updated
HTML and the six expected IDs. Kept both old servers running so the user's old
tab can still save; opening the new UI should follow saving the old tab. No old
image, draft or reference was overwritten. Next: human annotation/review with
unchanged split/protocol and A/B dependencies; see progress record.

## 2026-12-03 — Published B compatibility and human-drawing checks

Resumed the authorized C branch at `af2ef5e` with a clean worktree. `git fetch
origin` found new B branch `duckieyhl-task-b-canopy-branch`, head `88272b8`
(implementation `2dbe7de`). Remote develop remains `23a9e3c`; no upstream merge
was made into C, develop or main. Read B's progress, normalization, dataset and
persistence interfaces. B explicitly records provisional work and pending
quality/M2/M3 acceptance. Its source is now available; earlier statements that
all B code is absent are superseded.

### TC-06 preparation: actual B fit API consumer

Added `FrozenFitNormalizer` in C-owned `services/retrieval.py`. B's normalization
retains supported constant validity, whereas C's query contract forbids valid
inactive ranking dimensions. The adapter masks ranking validity consistently for
query and gallery, without changing B's data or Min-Max formulas. It checks
extractor/fit identity, active support, clipping policy, output shapes and
query-validity invention. Query inputs and resulting records are copied; the
ranking active mask is snapshotted. No SQL, ingestion, fitting or production
provider promotion is performed. Code checkpoint: `59b7f4b`.

Prepared a detached rehearsal worktree at
`outputs/evaluation/task_c_b_compat_2026-12-03/worktree`, based on B `88272b8`,
then copied only C-owned changed Python paths into it. No B files were edited.
The new synthetic cross-package test uses B's real `prepare_gallery_batch`,
`MinMaxFit` and `normalize_features`, then C's record bridge and exact ranking.
An independent scalar oracle checks result ordering/scores; constants,
unavailable query dimensions, clipping and unchanged fit bounds/ID are checked.
Synthetic fixture paths are explicit and never opened as actual photos.

The initial attempt put the test at the allowed integration filename
`test_retrieval.py`; pytest's default import mode collided with the same unit
basename during collection. Moved the test into the existing C unit module and
removed only the new temporary test file. Collection failure is not a successful
test result; the final commands below passed. No shared pytest config changed.

### TC-05: inspect drafts without altering human labels

Added `inspect_annotation`/`inspect_annotation_project`, `/api/check`, the
**Kiểm tra bản vẽ** UI action and `--check-annotations` CLI. The check identifies
tree/ground/background conflict pixels and connected-region boxes using manual
polygons only, respecting explicitly human-marked ignore areas. It highlights up
to 50 largest regions per class pair, warns if truncated and enlarges tiny boxes
only for display. Validation/counts still include every nonignored conflict.
Review declarations, required metadata and root-domain validation remain intact.
No tolerance threshold, class precedence, inferred ROI or automatic ignore mask
was introduced. Missing positive context examples are coverage warnings, not
new fabricated acceptance gates. First geometry error and independent metadata
issues are shown together. Changed input clears the displayed audit, and stale
HTTP results are not applied to newer drawings. Code checkpoint: `b040158`.

The six real drafts are saved, with four drawings containing overlaps, 333.jpg
declaring visible roots without a root review ROI, and metadata/coverage gaps.
Zero currently pass export checks and there are zero reviewed exports. During
this turn the user explicitly confirmed **no other person has reviewed them**.
Do not fill a reviewer name or mark review on their behalf. A read-only audit
compared all six semantic draft hashes before/after the work: all unchanged.
Source hashes remain verified; no real draft, reference or frozen prediction was
modified. No real image was automatically labeled or semantically judged.

Commands and final evidence:

```powershell
# C branch: B's implementation is not merged here.
./.venv/Scripts/python.exe -m pytest -q tests/unit/test_root_annotation.py tests/unit/test_root_evaluation.py tests/unit/test_retrieval.py tests/unit/test_similarity.py --junitxml=outputs/evaluation/task_c_b_compat_2026-12-03/focused_final.xml
# In the detached B+C rehearsal worktree, with its src on PYTHONPATH:
E:/Projects/HCSDLDPT/.venv/Scripts/python.exe -m pytest -q tests/unit/test_retrieval.py tests/unit/test_normalization.py tests/unit/test_root_annotation.py tests/unit/test_root_evaluation.py tests/unit/test_similarity.py --junitxml=../compatibility_final.xml
./.venv/Scripts/python.exe -m ruff check scripts/evaluate.py src/tree_cbir/segmentation/root_annotation.py src/tree_cbir/services/retrieval.py tests/unit/test_root_annotation.py tests/unit/test_retrieval.py
./.venv/Scripts/python.exe -m ruff format --check scripts/evaluate.py src/tree_cbir/segmentation/root_annotation.py src/tree_cbir/services/retrieval.py tests/unit/test_root_annotation.py tests/unit/test_retrieval.py
```

C-focused: **44 passed, 1 skipped**, 6.42 s. Required B-dependent integration is
**BLOCKED on this checkout** until B's implementation is merged. Isolated actual
B+C rehearsal: **54 passed, 0 failed/skipped**, 6.73 s. An earlier normalization/
retrieval-only rehearsal passed 27 cases. Lint/format PASS. Chrome synthetic-only
browser QA passed drawing, conflict display, unchanged source polygons, review
blocking, reviewed fixture export, save/reload and stale-audit clearing. No
production integration occurred, so prior broader regression is reused.

Private evidence is in `outputs/evaluation/task_c_b_compat_2026-12-03/`, including
the test XMLs, browser DOM/screenshot/result, drawing audits and hash ledger.
`evidence.json` SHA-256:
`ace9e62fa75f35eaefc405ecb6cedc9a093ae04db7d8486c6098c746b2389d5f`.
Actual labels/images, browser profiles and detached worktree are not published.

Latest editor serves the existing replacement project at
http://127.0.0.1:8769 (exec session 4366). HTTP read checks passed. All older
servers remain live so unsaved old tabs can still save before opening this UI.
TC-05/TC-06/TC-07 remain open. Next: human corrections/review, confirmed split
and protocol decisions, then binding to the matching frozen replacement run;
accepted M2/M3 and compatible complete candidate reads are still required for
production retrieval. Algorithm-improvement rounds remain **0**.

## 2026-12-03 — User-authorized self-review and coarse context diagnostic

The user explicitly states they are the reviewer and directs continuation without
another person. The canonical evaluation protocol records reviewer/adjudication
when applicable; it does not require a reviewer different from the author. The
previous C handoff's demand for another person was too restrictive and is
superseded. No additional permission or separate reviewer is required. This is
self-review, not independent adjudication or project-owner approval of A24.

Created six new metadata-only draft revisions with author/reviewer `phanthek2`
and `reviewed: true`. Identity comes from the user's existing author fields on
120.jpg and 333.jpg. The user expressly states they drew the six images and are
the reviewer. Kept all polygon coordinates, notes, dates, visibility, inspected
root flags and independence declarations unchanged. Verified all **45** earlier
draft revisions retain their exact hashes. The acknowledgment sidecar records
authorization, old/new hashes and the metadata-only nature of this action.
No independence checkbox was silently inferred or marked true.

Exports now disclose `review_mode: self_review` when author/reviewer identities
match, otherwise `named_reviewer` without asserting independent adjudication.
The editor explains self-review is allowed. Strict geometry, independent-label
provenance, source integrity and frozen-protocol checks are unchanged. New
synthetic coverage verifies matching author/reviewer succeeds, is disclosed and
does not bypass overlap validation. Code checkpoint: `0b2d0f7`.

Validation:

```powershell
./.venv/Scripts/python.exe -m pytest -q tests/unit/test_root_annotation.py tests/unit/test_root_evaluation.py --junitxml=outputs/evaluation/task_c_self_review_2026-12-03/tests.xml
./.venv/Scripts/python.exe -m ruff check scripts/evaluate.py src/tree_cbir/segmentation/root_annotation.py tests/unit/test_root_annotation.py
./.venv/Scripts/python.exe -m ruff format --check scripts/evaluate.py src/tree_cbir/segmentation/root_annotation.py tests/unit/test_root_annotation.py
```

Exit 0: **20 passed**, 0 failed/skipped, 3.95 s; lint/format PASS. Prior broader
and actual B/C checks are reused for this narrow metadata/UI change. Started
updated editor at http://127.0.0.1:8770 (exec session 99775), using the same saved
replacement project; HTTP read check passed and all old servers are preserved.

### Exploratory result, explicitly outside formal acceptance

Ran the private, reproducible one-off analysis:

```powershell
./.venv/Scripts/python.exe outputs/evaluation/task_c_self_review_2026-12-03/run_context_diagnostic.py
```

This only compares coarse self-reviewed manual context regions to the already
saved replacement predictions. It does not call production inference, fit,
tune, export qualified references, freeze an approved protocol, or promote
feature validity. A separate diagnostic derivation policy is written before
prediction-mask reads: score explicitly labeled pixels, excluding human ignore
and contradictory manual class assignments symmetrically. No class wins a
conflict; exclusions and scored coverage are reported per image. The resulting
derived masks are separate artifacts; source polygons and strict export rules
remain unchanged. Domains depend only on manual geometry, not prediction errors.
All pre-existing prediction artifact hashes are verified unchanged after the run.

Observed, on the applicable positive-reference subsets (including all abstaining
predictions): ground macro IoU **0.5709** / Dice **0.7133**, n=4; background macro
IoU **0.1599** / Dice **0.2361**, n=3. Missing positive labels are not verified
negative images or perfect overlaps. Every context prediction remains
`UNCERTAIN_DETECTION`; X20–X37 remain invalid in the frozen runtime. Roots are
**NOT_EVALUATED**, as no manual inspected-base domain exists. The original
visible-root declaration on 333.jpg and unknown declarations elsewhere are
preserved, not reassigned by the agent.

These are exploratory mask overlaps, **not independent quality evidence**:
coarse self-review, full split confirmation pending, five independent-creation
declarations unconfirmed, incomplete positive context coverage, no root domain,
and no approved targets/protocol. Report explicitly retains
`quality_gate: NOT_ASSESSED`, `acceptance: NOT_CLAIMED`. No algorithm was changed,
selected or tuned; rounds remain **0**. Formal TC-05, TC-06 and TC-07 stay open.

Private evidence directory: `outputs/evaluation/task_c_self_review_2026-12-03/`.
Diagnostic report SHA-256:
`6fdf130705cf78fe8cd345a791d40293ad2a89430f32397ed6eb74d0cc53e615`.
Evidence ledger SHA-256:
`ebe116c2738229815bc6e3bd98976ca14ef9c2a18c897a9decc8669a62afcc9c`.
Publish only the three owned source/test files and task notes; exclude actual
drafts, derivative masks, dataset and private reports. Next work requires the
remaining root-domain/provenance and protocol decisions, and accepted M2/M3;
another reviewer is explicitly not an outstanding dependency.

## 2026-12-03 — Verified newly saved 333.jpg root inspection region

User reports the yellow region is finished. Read the latest saved revision at
`2026-12-03T10:05:02.997172+00:00`: it has one root polygon, one tree polygon and
one manually drawn root-review ROI. Author/reviewer are `phanthek2`; independent
creation, self-review and inspected-root flags are true. Required metadata is
present and there are no context class conflicts on this image. Do not keep
reporting that the inspected-base ROI is absent.

Strict reference validation finds only **9 root pixels outside the ROI**, out of
16,402 total (0.05487%). Preserve the user's polygons; do not auto-expand the
inspected region or claim the strict export passes. No redraw is needed for the
separate exploratory diagnostic: its domain is exactly the manually drawn ROI
intersected with known, non-conflicting manual labels, excluding human ignore.
The nine unsupported source pixels are explicitly disclosed outside the domain.
This does not change the strict scorer/exporter or frozen protocol requirements.

Compared to the existing matching replacement run, with image/freeze/trace
identity checks and no new inference: **16,393 supported positive root pixels**,
16,423 total scored pixels, TP=0, FP=0, FN=16,393. The saved root mask is missing;
counted as empty for diagnostic error accounting, with its original
`UNCERTAIN_DETECTION` state retained. IoU, recall and Dice are **0**; precision
is undefined. The missing root candidate is a pipeline limitation, not a missing
human annotation or verified absence. One coarse self-reviewed development case
cannot establish overall quality or support tuning before split confirmation.

Artifacts: `outputs/evaluation/task_c_root_333_2026-12-03/` contains report.json,
the manual-derived root/domain/excluded-9-pixel masks, derivation policy and
checksum-pinned replay script. Report SHA-256:
`92cf66a8b2a949aab635175db887a6324fc6479eb2a880208ff7ada647e1e000`.

```powershell
./.venv/Scripts/python.exe outputs/evaluation/task_c_root_333_2026-12-03/replay.py
```

Exit 0, replay PASS; derived-mask hashes, original prediction-trace hash and
exact arithmetic verified. All original human draft content remained unchanged.
No source code or algorithm changed; reuse the prior 20-pass scorer/annotation
tests and code checkpoint `0b2d0f7`. Rounds remain 0; acceptance NOT_CLAIMED.
Next work is protocol/split confirmation and bounded diagnosis of missing root
candidates, then accepted M2/M3 integration. Do not require another reviewer.

## 2026-12-03 — User-requested actual A/B/C component integration

Fetched origin from clean C head `fbdb093`. Remote A `feature/trunk` remains
`27e4266`, included in develop `23a9e3c`; B is
`88272b8277e680a7e368aac89beaee5f6f915628`. No newer A/B commits appeared in this
fetch. Both packages' code is available locally. No reset, force-push, A/B source
edit or develop/main merge was performed. Created a new detached B-based
rehearsal worktree and copied current C-owned Python paths into it, preserving
the prior rehearsal and all human/reference/prediction artifacts.

Added C's reproducible `--development-components` runner. It wires actual A
Hybrid extraction, B canopy/branch observers and C root/context callbacks through
A's published typed orchestrator. All registrations are explicitly FIXTURE for
development; this does not substitute for A's approved M2 production registry.
Callbacks receive RGB and typed observations only. The annotation project's
image IDs/hashes select the offline cases, without reading manual polygons,
review metadata or references into inference. Inputs are SHA verified; versions,
code hashes and configurations are frozen before running. Output directory is
exclusive-create. Per-image traces retain states, reasons, validity and mask
hashes. Known A/B/C positive masks are checked for zero context overlap.

Corrected an ordinary C diagnostic error: an existing but uncertain trunk was
reported as `missing_trunk`. It now yields `unreliable_trunk` plus the actual
upstream status; only None yields `missing_trunk`. Detection thresholds, required
geometry and reliability guards are unchanged. Root component pin is revision
**2**, including the diagnostic-schema change. No inferred reliable root,
fallback geometry or class-confirmed absence was introduced. Checkpoint:
`538c1b7`.

Focused validation:

```powershell
# Main C checkout, without B merged:
./.venv/Scripts/python.exe -m pytest -q tests/unit/test_root_candidate.py tests/unit/test_root_component.py tests/unit/test_root_annotation.py tests/unit/test_root_evaluation.py --junitxml=outputs/evaluation/task_c_abc_integration_2026-12-03/c_focused.xml
# In outputs/evaluation/task_c_abc_integration_2026-12-03/worktree,
# using the main venv and this worktree's src on PYTHONPATH:
E:/Projects/HCSDLDPT/.venv/Scripts/python.exe -m pytest -q tests/unit/test_root_candidate.py tests/unit/test_root_component.py tests/unit/test_root_annotation.py tests/unit/test_root_evaluation.py tests/unit/test_context_component.py tests/unit/test_context_features.py tests/unit/test_retrieval.py tests/unit/test_normalization.py tests/unit/test_canopy_segmentation.py tests/unit/test_branch_segmentation.py --junitxml=../abc_focused.xml
E:/Projects/HCSDLDPT/.venv/Scripts/python.exe -m pytest -q tests/unit/test_extractor.py tests/unit/test_component_contracts.py tests/unit/test_trunk_component.py --junitxml=../a_contracts.xml
```

Main checkout: **32 passed, 1 skipped**, 5.70 s; actual-B test is BLOCKED there
until its implementation is merged. Combined worktree: **78 passed**, 0 skipped,
10.71 s; additional A contracts: **76 passed**, 0 skipped, 5.13 s. New coverage
uses only an explicitly synthetic local project and proves real callbacks run,
known tree pixels are excluded, human/source bytes stay unchanged, production
promotion does not occur and previous output cannot be overwritten. Ruff lint
and format on all five affected Python files and `git diff --check` PASS.

Executed on the six verified development candidates, in the combined worktree:

```powershell
E:/Projects/HCSDLDPT/.venv/Scripts/python.exe scripts/evaluate.py --development-components E:/Projects/HCSDLDPT/outputs/evaluation/task_c_annotation_2026-12-03/replacement_project/project.json --runtime-output ../abc_runtime --producer-ref 88272b8277e680a7e368aac89beaee5f6f915628
```

**6 completed, 0 runtime failures**. A trunk: 6 UNCERTAIN; B canopy: 6 PARTIAL;
B branch: 6 UNCERTAIN; C root/context: 6 UNCERTAIN each. All 38 feature validity
counts remain zero. All six root diagnostics identify `unreliable_trunk`.
Known tree/context overlap is zero. Median 4.734 s per image includes
preprocessing, extraction and mask PNG writes; excludes preloaded source reads,
freeze loading and trace JSON writes. Do not directly compare this timing to a
runner with a different I/O boundary.

An exploratory comparison reused the exact frozen manual-derived references and
exclusion masks from the previous coarse self-review report, checking hashes and
image identities. It did not recompute exclusions from predictions or relabel
the source. Ground macro IoU remains **0.5709** on 4 positive-reference images;
background increases **0.1599 to 0.2715** on 3. This measures the effect of
consuming B's known canopy/branch masks, not production quality acceptance. No
weights, thresholds or algorithm variants were tuned/selected; rounds remain 0.
All acceptance/protocol/split limitations remain disclosed.

Private evidence: `outputs/evaluation/task_c_abc_integration_2026-12-03/`.
Fixed-reference comparison SHA-256:
`9a858c124e024ba368398b7c1bc5efbf081b2a08de5f17da8a2cad8f25fac266`.
Evidence ledger SHA-256:
`8ab69ba85f3d25c48c3fa73ba52b5a2bebca2e48b5e47b2617dbb62577d685e5`.
Final C runtime source hashes exactly match the executed frozen snapshot.
Publish only C-owned source/tests/notes; data and detached worktree stay private.

Handoff: source availability is resolved. A needs to qualify supported trunk
base/width/status (all six current outputs uncertain); B needs qualified
canopy/branch ROI evidence and actual M3 snapshot/complete read API. C still owns
root candidate qualification, a justified context ROI and color profile, and
real-image evaluation with approved development/protocol decisions. The unchanged
bottom-quarter/unapproved-color diagnostic cannot serve as a finished C method.
Do not report TC-05 as done, or claim all remaining work is merely awaiting pushes.
TC-06/TC-07 production evidence remains blocked on accepted M2/M3. No additional
human reviewer is required; user's self-review and 333.jpg inspected ROI persist.

## 2026-12-03 — Completion audit, estimated candidates and persistent query UI

User requests all remaining C work and preparation for their own Git push.
Resumed clean `778a383`, fetched origin; A/develop and B producer remain at the
same published revisions. Latest code is committed locally for the user to push;
no further remote push, develop/main merge or producer-owned edits are included.

### TC-05-P2 bounded implementation

Added `root_fallback.py` and `context_region.py`, extended root candidate/callback
and the owned development runner. The optional estimator uses the largest
supported connected visible trunk component, its lowest supported point and
median lower-band row width. Support limits/fractions are explicit immutable
configuration; empty, sparse and excessively wide observations abstain. Estimated
geometry never replaces A's measured geometry or modifies its arrays. Candidate
roots use the same connected basal CIELAB rule and unchanged distance setting.
The estimated context boundary uses the visible foot/width with an explicitly
labeled fixed fallback. ROI reliability stays false. Known A/B/C positives are
still excluded from both context regions.

Strict callback revision 2 remains the default. Opt-in revision 3 is fixture-only
and pins estimator configuration. Nonempty candidates remain PARTIAL/UNCERTAIN;
all dependent real feature validity remains false. No measured geometry,
confirmed absence, calibrated color rule or production quality was fabricated.
Candidate code checkpoint: `b89bd6c`.

Before running, froze `experiment_plan.json`: one candidate only, existing six
already-exposed local images, unchanged source/reference masks and B defaults,
no parameter tuning or new holdout identities. Formal split/protocol remains
unconfirmed; the comparison is exploratory and cannot qualify acceptance. This
is **meaningful method round 1/3**, not another zero-round tooling change.

Ran in a new detached B+C worktree, preserving both earlier combined worktrees:

```powershell
E:/Projects/HCSDLDPT/.venv/Scripts/python.exe scripts/evaluate.py --development-components E:/Projects/HCSDLDPT/outputs/evaluation/task_c_annotation_2026-12-03/replacement_project/project.json --runtime-output ../candidate_runtime --producer-ref 88272b8277e680a7e368aac89beaee5f6f915628 --estimated-root-fallback --estimated-ground
```

**6 completed, 0 runtime failures**; 6 PARTIAL root candidates, 6 UNCERTAIN context
observations; **all 38 feature positions remain invalid**. Median run boundary
5.112 s (same preprocessing/extraction/mask-write boundary as the previous ABC
runner). The private comparison script reuses the exact frozen manually derived
domains: ground IoU **0.5709 to 0.6843** (n=4), background **0.2715 to 0.3958**
(n=3). On 333.jpg the candidate recovers **2/16,393** supported root pixels,
FN=16,391, IoU/recall=0.000122, Dice=0.000244. Other five references are unknown;
there are **0 verified-negative root cases**. Precision's defined value on this
tiny, incomplete domain must not be advertised as high-quality detection.

Keep/drop decision: retain the opt-in implementation as an explicit experimental
candidate, **do not select/promote it as the production method**, keep the strict
default and stop additional label-driven rounds until adequate positive/negative
references and split/protocol are available. No parameter was retuned after
seeing these results. Improved coarse context overlap does not complete TC-05.

### TC-04-R UI correctness

Previously the query result was rendered only inside the search-button branch,
so a Streamlit rerun could remove the result/trace. Session state now retains a
completed result across reruns and keys it to query bytes, mode, gallery resource,
ranking profile and small-gallery choice. Changed context or failed search clears
the old result. Missing real backend clears cached results and does not fall back
to a fixture. Both fixture and production-shaped test-backend flows are covered.
UI checkpoint: `690d791`.

The initial extended UI test incorrectly assumed the nearest result for synthetic
query size 25 was tree-22; the actual full-vector result is tree-28. Corrected
the test to use an exact known gallery image (size 28), giving an unambiguous UI
input-change expectation rather than weakening ranking. Final tests pass; the
initial failed XML is preserved separately.

### Checks and release audit

```powershell
# Main C geometry/math selectors:
./.venv/Scripts/python.exe -m pytest -q tests/unit/test_root_candidate.py tests/unit/test_root_component.py tests/unit/test_context_component.py tests/unit/test_context_features.py tests/unit/test_root_features.py --junitxml=outputs/evaluation/task_c_completion_2026-12-03/geometry_tests.xml
./.venv/Scripts/python.exe -m pytest -q tests/unit/test_demo_ui.py --junitxml=outputs/evaluation/task_c_completion_2026-12-03/ui_tests_final.xml
# In the detached combined worktree, with its src on PYTHONPATH:
E:/Projects/HCSDLDPT/.venv/Scripts/python.exe -m pytest -q tests/unit/test_root_candidate.py tests/unit/test_root_component.py tests/unit/test_root_features.py tests/unit/test_context_component.py tests/unit/test_context_features.py tests/unit/test_root_annotation.py tests/unit/test_root_evaluation.py tests/unit/test_retrieval.py tests/unit/test_normalization.py tests/unit/test_canopy_segmentation.py tests/unit/test_branch_segmentation.py --junitxml=../combined_tests.xml
E:/Projects/HCSDLDPT/.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider tests/unit --deselect=tests/unit/test_trunk_annotations_and_splits.py::test_annotation_rasterization_and_dimensions --deselect=tests/unit/test_trunk_annotations_and_splits.py::test_curated_dataset_splits_disjoint_and_complete --junitxml=../unit_regression.xml
./.venv/Scripts/python.exe -m pip check
./.venv/Scripts/python.exe -m ruff check .
./.venv/Scripts/python.exe -m ruff format --check .
```

Results: geometry **40 passed**, 3.88 s; UI **3 passed**, 6.67 s; combined focused
**97 passed**, 11.31 s; available combined unit regression **292 passed**,
**2 deselected/BLOCKED**, 43.30 s. The two unavailable A private artifact tests
were not opened or relabeled successful. `pip check` PASS; repo lint PASS;
formatting on all 10 changed C Python paths PASS. Whole-repo format check exits 1
only for an existing A-owned Python code fence in `docs/module_contract.md:125`;
154 other files formatted. Git verifies that file is unchanged from HEAD. Route
its formatting through A; do not modify shared documentation without ownership.
`git diff --check` PASS. DATABASE_URL is unset (only its presence was inspected,
not credentials); DB/gallery acceptance is BLOCKED, not simulated.

Evidence: `outputs/evaluation/task_c_completion_2026-12-03/` contains the frozen
plan/runtime, fixed-domain comparison, comparison script, all test XMLs and hash
ledger. Final inference source hashes match the executed frozen snapshot; app
and UI test hashes are recorded separately. Candidate comparison SHA-256:
`9b243cda16b13409c045842fbfd8e03d95607682c376f3f8e28f1e3e0ee42a18`.
Evidence ledger SHA-256:
`8352493913009710f97be6e67c41cd2bcf15c31f4d11cd6bdbad5fce7a985d24`.
No actual image, annotation, derivative mask, private test data, secret or
detached worktree is staged for publication.

The completed handoff matrix in TASK-C.md records every remaining deliverable:
mathematical/fixture implementation is verified; root quality is still insufficient;
C context profile/real-image qualification and owner decisions remain open; A
needs accepted production extraction/provider evidence, B needs accepted M3,
complete reads and connection/replay, and C then needs independent relevance
evaluation/demo. No separate reviewer is requested. TC-05/TC-06/TC-07 stay open;
neither PASS nor LIMITED is invented to satisfy the requested completion wording.

### Follow-up: why the frozen 333 root candidate misses almost all support

Read-only diagnosis of the existing round-1 outputs, without any parameter or
source-image/annotation change: supported human root area 16,393 pixels; estimated
search ROI contains only 1,585 (9.67%). Its estimated base is (326,986), width
18 px; search box [254,968,399,1024) while the manual root bounds are
[100,911,620,1021). Thus most annotated roots are never searched. Of the 1,585
covered pixels, 278 overlap A's predicted trunk mask and are excluded; of the
remaining 1,307, only 11 satisfy the unchanged Lab-distance-5 predicate, and only
2 survive basal connectivity. These identify C's search geometry/appearance
limitations and imperfect upstream trunk exclusion separately. No conclusion
that the human must redraw follows from this diagnosis. Private pinned counts:
`outputs/evaluation/task_c_completion_2026-12-03/failure_diagnosis_333.json`.
This is failure analysis of an already exposed coarse example, not a new tuned
candidate or independent quality claim; method-round count stays 1.

## 2026-12-03 — Requested root-search repair, bounded rounds 2 and 3

User explicitly requests fixing the diagnosed root misses. Started from clean
local C `6b5736e`. Added opt-in `RobustRootSearchConfig` and classical helper
functions in `root_search.py`; extended candidate/callback/owned runner without
editing A/B files. For estimated geometry the search spans full image width and
uses a vertical band at least a fixed fraction of visible component height.
It no longer treats a small estimated trunk width as a reliable lateral bound.
Callbacks still see only RGB and typed observations, with no filenames or human
reference input. Strict default and previous estimated modes are preserved.

### Round 2: support expansion plus relaxed illumination appearance

Predeclared `experiment_plan.json` before inference. Settings: component-height
fraction 0.25, basal radius 2 widths, luminance weight 0.25, 3 deterministic basal
brightness strata, 3x3 closing, 2px attachment gap. No RNG or external model is
used. Same six already-exposed development candidates and frozen coarse manual
domains; no new holdout identity was opened. Formal split/protocol remains
unconfirmed, so no independent or production-quality claim follows.

Created a separate detached B+C snapshot, preserving prior runs. Executed:

```powershell
E:/Projects/HCSDLDPT/.venv/Scripts/python.exe scripts/evaluate.py --development-components E:/Projects/HCSDLDPT/outputs/evaluation/task_c_annotation_2026-12-03/replacement_project/project.json --runtime-output ../robust_runtime --producer-ref 88272b8277e680a7e368aac89beaee5f6f915628 --estimated-root-fallback --estimated-ground --robust-root-search
```

6 completed without runtime failure; roots PARTIAL/context UNCERTAIN; all feature
validity remains false. On 333.jpg the search now contains all 16,393 supported
reference pixels. TP=1,476, FP=9, FN=14,917 on its scored domain; recall 9.0038%,
IoU 0.089989, Dice 0.165119. Total candidate area 6,054 includes **4,569 pixels
outside that scored domain**. Do not describe its 0.9939 in-domain precision as
representative detection quality: the domain is mostly human-positive pixels.

Cross-check on all six coarse context references: predicted-root overlap with
manually labeled ground rises **25 to 30,829 pixels**, other-tree overlap
**144 to 14,481**; total predicted roots **199 to 54,223**. These are coarse
other-class overlaps, not verified-negative image outcomes. Ground IoU drops
0.6843 to 0.6410 (n=4); background is essentially unchanged, 0.3958 (n=3).
Decision: **reject relaxed illumination/appearance as the default**, despite
recovering more root pixels. Do not hide the contamination or unknown-domain area.

### Round 3: final conservative geometry-only control

Predeclared `control_plan.json`; no threshold search or further alternatives.
Retain expanded support but restore exact original appearance: luminance weight
1, one median, basal radius 1 width, closing size 1 (identity), attachment gap 1.
The control uses another preserved B+C snapshot with the same command/options
and `../control_runtime` as the exclusive output directory. This isolates support
from the rejected appearance change.

6 completed, no runtime failures; all 38 positions remain invalid. Search
coverage on 333.jpg is **100%** of scored reference roots, but TP remains **2**,
FN=16,391, IoU/recall 0.000122; the known color/connectivity limitation persists.
Total predicted root area over all six returns to 199; ground overlap 25 and
other-tree overlap 144 match round 1. Ground/background coarse scores return to
0.6843 / 0.3958. Median runtime boundary 4.967 s; round 2 was 4.849 s (single
runs with the prior declared preprocessing/extraction/mask-write boundary).

Decision: retain the geometric repair as an **opt-in conservative candidate**,
with original appearance defaults; no root classifier/feature/production quality
is declared fixed. The default strict callback is still revision 2, prior
estimated mode revision 3, opt-in support-aware callback revision **5**. The
new config can explicitly describe a rejected experimental appearance, but it
is not enabled implicitly. All remain fixture/development registrations.
Code checkpoint: `b8376c0`.

Three meaningful rounds are now used (**3/3 default budget**). Stop further
method optimization rather than tune the one inspected positive image. Project
owner direction on the next method/data scope or a recorded LIMITED scope and
adequate references/split are needed; no additional human reviewer is required.
This is an unmet quality result, not completed TC-05 acceptance.

### Verification and reproducibility

New tests cover lateral roots outside narrow-width support, remote same-color
distractors, illumination changes versus different chroma, config validation,
distinct version pins, continued invalid feature flags, and rejection of
experimental CLI options in unrelated modes. Main focused checks: **26 passed**.
Round-2 combined root/context/retrieval/UI selectors: **88 passed**, 15.97 s.
Final combined available regression:

```powershell
E:/Projects/HCSDLDPT/.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider tests/unit --deselect=tests/unit/test_trunk_annotations_and_splits.py::test_annotation_rasterization_and_dimensions --deselect=tests/unit/test_trunk_annotations_and_splits.py::test_curated_dataset_splits_disjoint_and_complete --junitxml=../control_regression.xml
```

**298 passed, 2 deselected/BLOCKED**, 42.52 s. The unavailable private A cases
remain unverified; no sealed fixture was inspected. Ruff lint and format on all
7 affected Python files and `git diff --check` PASS. After the run, one helper
docstring was clarified; AST comparison with docstrings removed verifies final
implementation equals the tested control snapshot. No inference behavior was
changed after these measurements.

Private evidence: `outputs/evaluation/task_c_root_fix_2026-12-03/`, with both
predeclared plans, snapshots, freeze/traces/masks, comparisons, other-class
conflict reports, focused.xml and control_regression.xml. Round-2 comparison
SHA-256: `514e0f542491df6b59608b527fb9dd1bc02bdbe538ac1f7f4d2733a0550bb625`.
Control comparison SHA-256:
`bc7ccfcdeaab2de2186780a2bf9e34a44ff226a9f49c5d08847a964addff744a`.
Evidence ledger SHA-256:
`6e2992ac7c239a07795c6d846fa8ea35624274280a4865a7dda5fcc7cd86b94d`.
All actual annotations, images and prior frozen results are preserved and remain
excluded from Git. Local source/docs commits are prepared for the user's push;
no further remote publication or shared-branch merge is performed.

## 2026-12-03 — Complete C-side prepared-gallery publication bridge

User requests completion again and, when asked about runtime artifacts, says
they do not know the module/path. Did not make them locate unknown internals.
Fetched origin: develop remains `23a9e3c`, B producer remains `88272b8`; C has
six previously prepared local commits at this turn's start. Read B's published
progress directly: full ingestion/M3 publication is explicitly pending accepted
M2 and qualification. A production registry likewise remains unprovided. A
targeted ignored-file-aware search found no local gallery/fit/backend artifact
by the searched filename patterns; this is not treated as an exhaustive proof of
all external locations. The producer's own status is the authoritative finding.

Added `backend_from_prepared_gallery` in C-owned `services/retrieval.py`:

- Consumes B's `PreparedGalleryBatch`/fit/normalized observations, A's pinned
  registrations, a ranking profile, B's normalization function, image reader and
  independently published expected image/hash map plus manifest digest.
- Rejects fixtures, empty or incomplete registration sets, wrong manifest/fit/
  profile IDs, duplicate/nongallery rows, partial/unexpected membership, image
  digest mismatches, invented normalized validity and stale normalized values.
- Reapplies B's frozen fit to verify persisted normalization, with absolute
  float serialization tolerance 1e-12; performs no fitting, SQL or ingestion.
- Uses the existing immutable backend record/hash snapshots. Gallery identity
  binds manifest, extraction profile and fit, so equal images with a different
  fit cannot masquerade as the same normalized snapshot.
- Leaves release acceptance outside construction; it does not invent an
  accepted M2/M3 bundle or turn fixture registrations into production providers.

Code checkpoint: `18b4ab7` (TC-06-P2). The concrete A/B handoff table in TASK-C.md
states what artifact types/read functions are needed in plain Vietnamese; no
additional human reviewer is requested and no external messages were sent.

Verification uses explicit synthetic data only. A production-shaped test double
exercises complete queries, retained records, source-array mutation independence,
fit-specific gallery identity and eleven publication corruption cases. An actual
B API test calls `prepare_gallery_batch`, builds the C backend, invokes A's
shared query assembler with synthetic production-shaped callbacks, applies the
same frozen fit and compares exact C results to an independent exhaustive scalar
oracle. B's valid supported constant remains preserved but inactive for C
ranking. Query application never changes/refits the gallery fit.

```powershell
# Main C checkout:
./.venv/Scripts/python.exe -m pytest -q tests/unit/test_retrieval.py --junitxml=outputs/evaluation/task_c_gallery_bridge_2026-12-03/c_snapshot_fixed_tests.xml
# In the new detached actual B + C rehearsal worktree, with its src on PYTHONPATH:
E:/Projects/HCSDLDPT/.venv/Scripts/python.exe -m pytest -q tests/unit/test_retrieval.py tests/unit/test_normalization.py tests/unit/test_demo_ui.py --junitxml=../actual_b_snapshot_tests.xml
./.venv/Scripts/python.exe -m ruff check src/tree_cbir/services/retrieval.py tests/unit/test_retrieval.py
./.venv/Scripts/python.exe -m ruff format --check src/tree_cbir/services/retrieval.py tests/unit/test_retrieval.py
```

Main C: **30 passed, 2 skipped/BLOCKED**, 5.22 s; those tests need B's unmerged
implementation. Combined actual B + C: **44 passed, 0 failed/skipped**, 10.70 s.
Lint/format and `git diff --check` PASS. A missing json import in an intermediate
snapshot-identity change was caught by lint/tests and corrected before commit;
initial failed and final successful XMLs are preserved separately. The prior
298-pass available full unit regression is reused for this additive, focused
backend boundary; root algorithms/data and UI code are unchanged here.

Evidence: `outputs/evaluation/task_c_gallery_bridge_2026-12-03/` contains the
test XMLs, final source/artifact hash ledger and separate combined worktree.
Ledger SHA-256:
`628516bf288d137faf3b3180b94d8c9a54809f9dc00f528b45d455bbae448aaa`.
No actual image/reference/private artifact or credential is staged. Local
source/docs are prepared for the user's push; no remote push or shared merge.

TC-06 consumer construction is now concretely implemented and tested against B's
actual API. Actual TC-06/TC-07 acceptance still needs the accepted extractor,
complete populated gallery/fit, publication/connection and query/relevance
protocol. TC-05 root quality remains insufficient; three method rounds are used
and no additional optimization was performed. Do not report whole-task completion
or owner-approved LIMITED without the missing evidence/decision.

## 2026-12-03 — User-authorized publication and develop integration request

User first requested a push, then explicitly requested merging Task C into
develop. Rechecked the clean C source checkout and fetched origin. Audited all
**31 outgoing commits** from approved develop `23a9e3c` through `74540d3`:
every historical changed path belongs to C. No source image, reference label,
credential, private artifact, A/B-owned source or shared-file edit is included.
`git diff --check origin/develop...HEAD` passes. Pushed the eight prepared local
commits to origin/feature/root-context without force.

Ran the available main-checkout unit regression before submitting integration:

```powershell
./.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider tests/unit --deselect=tests/unit/test_trunk_annotations_and_splits.py::test_annotation_rasterization_and_dimensions --deselect=tests/unit/test_trunk_annotations_and_splits.py::test_curated_dataset_splits_disjoint_and_complete --junitxml=outputs/evaluation/task_c_merge_2026-12-03/unit_regression.xml
```

Exit 0: **276 passed, 3 skipped/BLOCKED, 2 deselected/BLOCKED**, 42.16 s.
The three skips need unmerged B APIs; the two private A cases still need
custodian artifacts. Latest combined actual B API checks remain 44 passed.
Source/code checkpoint `18b4ab7` and algorithm states/budget are unchanged.

Submitted [PR #2](https://github.com/phanmanhcuongdev/tree-cbir/pull/2),
`Task C: root/context measurements and exact retrieval application`, from
feature/root-context to develop. The reviewable description lists functionality,
exact checks, fixture/real distinctions, blocked prerequisites, rejected root
appearance variant and open TC-05/TC-06/TC-07 gates. User authorization covers
merging source; it does not grant production qualification or LIMITED approval.
GitHub initially reports develop unprotected with no required status contexts;
use its ordinary merge endpoint and respect actual review/check state, without
admin override or bypass. The PR records the eventual merge outcome/SHA.

Private publication evidence is under
`outputs/evaluation/task_c_merge_2026-12-03/`: scope_audit.json, unit_regression.xml,
the exact PR body and PR metadata. Git credentials are obtained through the
configured helper only in memory and are never written into the evidence or
printed. Publication notes change no inference source, data, tests or quality
claim. A source merge can proceed independently of final real-system acceptance.
