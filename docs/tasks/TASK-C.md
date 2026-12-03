# TASK-C — Roots, Context and Retrieval Application

- **Claim status** · UNASSIGNED
- **Workspace continuation** · The workspace user identified TASK-C as their package and requested resumption plus the merged `develop` baseline on 2026-12-03. The shared named-claim record remains unsynchronized; see [progress](progress/TASK-C.md).
- **Phases** · P06, P07, P10, P11 and P12 retrieval quality, ranking, UI and demonstration evidence
- **Features** · X20–X25 (roots), X26–X37 (ground/background). Ranking consumes the complete vector.
- **Academic objectives** · Accountable for R04, R04B and R05. Supports R01, R02, R03, R04A and R04C with component validation, information-value experiments and the query trace. [Requirement allocation](../team_preparation/task_allocation_matrix.md)

## Agent entry point

1. Confirm the claim and branch and open [TASK-C progress](progress/TASK-C.md). Read the [root/context feature blocks](../feature_spec.md#roots-x20x25), [ranking contract](../requirements.md#normalization-and-ranking-contract), [module contract](../module_contract.md), [acceptance gates](../acceptance_criteria.md) and the ranking decisions in the [register](../team_preparation/specification_decisions.md). Manually read the common [skills and database-development](../agent_quickstart.md#manual-skill-loading) for storage/read integration.
2. Start at **TC-01** on a new task. Inspect `src/tree_cbir/segmentation/root.py` and `src/tree_cbir/features/root.py` first. Use the synthetic tree cases for missing trunk and incomplete masks in roots/context. For ranking/UI, inspect `src/tree_cbir/similarity.py`, `src/tree_cbir/services/retrieval.py` and `app.py`. Use an in-memory fixture gallery with explicit fixture labeling until compatible M2/M3 artifacts arrive.
3. Apply `AC-P06`, `AC-P07`, `AC-P10` and `AC-P11`, and supply retrieval/demo evidence for `AC-P12`. Deliver component outputs for M1/M2 and require a real gallery and query for M4. [Independent and integration test commands](../testing.md#test-tiers-and-commands)

For Stage I, sync the reviewed baseline using the [team workflow](../team_workflow.md#sync-develop-and-work-on-a-claim). Use the [official registration and fixture guide](../module_contract.md#p08-orchestrator-handoff-ta-04). Supply C's pinned roots/context versions, measured-width and exclusion/fallback evidence for M1 as listed in the [handoff](../logs/TASK-A-m1-handoff.md#shared-interfaces-and-evidence-required). This guidance leaves the C checklist and claim status as recorded.

## Mission and starting point

Deliver root and context observations with reliable exclusion and per-feature validity. Implement exact eligible Top-5, a query service, and a focused Streamlit demonstration that exposes the actual calculations and limitations. Use synthetic observations and a fixture-only gallery in Stage I, then run real integration, evaluation and demo using the accepted extractor and populated DB.

At the published starting foundation, root/context segmentation and feature files, `similarity.py`, `services/retrieval.py` and `scripts/evaluate.py` were placeholders and `app.py` was a scaffold. C now has the fixture implementations and M1-compatible callbacks recorded in [progress](progress/TASK-C.md); real-image and production acceptance remain open. The component assembler invalidates X22 without positive measured trunk width and flags or rejects context contamination. The pgvector P01 smoke test proves DDL/operators on temporary synthetic data only. The [audit](../team_preparation/repository_audit.md) describes the historical starting point.

Reuse `synthetic_tree_factory`, component contracts, canonical preprocessing, geometry/color/morphology/edge utilities and existing overlay functions. Known risks include uncertain trunk bases, root–ground confusion, leaf or branch pixels leaking into context, and context similarity overwhelming morphology. Previous AUTO/V2 trunk limits justify conservative fallback. Context-only pairs and unsupported missing-group scores must not become favorable matches. A healthy database provides no evidence of rank correctness or relevance.

## Permitted paths and interfaces

| Scope | Permitted source and test paths |
| --- | --- |
| Roots and context | `src/tree_cbir/segmentation/root.py`, `src/tree_cbir/segmentation/context.py`, new task-local `src/tree_cbir/segmentation/root_*.py` and `src/tree_cbir/segmentation/context_*.py`, `src/tree_cbir/features/root.py`, `src/tree_cbir/features/context.py` |
| Ranking, service and interface | `src/tree_cbir/similarity.py`, `src/tree_cbir/services/retrieval.py`, `src/tree_cbir/utils/visualization.py`, `app.py`, `scripts/evaluate.py` |
| Task validation and notes | `tests/unit/test_root_*.py`, `tests/unit/test_context_*.py`, `tests/unit/test_similarity.py`, `tests/unit/test_retrieval.py`, `tests/unit/test_demo_ui.py`, `tests/integration/test_retrieval.py`, this task checklist, `docs/tasks/progress/TASK-C.md` and `docs/logs/TASK-C.md` |

C owns ranking, application retrieval, presentation and the retrieval evaluation script. Request A's shared contract or extractor changes through A. Request SQL/schema, exact-candidate reads or normalization changes through B. Keep SQL in B's persistence adapter and restrict app logic to presentation and service calls. [Shared-file map](../team_preparation/shared_file_ownership.md)

Use root base/width reliability from `TrunkGeometry` with classical connected structures, edges, morphology or a justified supervised model fitted on group data. Prefer conservative root candidates with explicit ROI provenance. Compute context only on disjoint masks that exclude all known tree/root positives. Use versioned color predicates, grayscale/edge and line conventions from the spec and evaluate parameters on development data. Retrieval consumes compatible normalized 38-position records, validity, gallery fit and an explicit profile. It returns deterministic Top-5 plus overlap, eligibility, per-group distances/weights/contributions and reasons for degradation. Test the bounded shared-valid distance and missing-evidence adjustment in A22/A23 as a candidate. Final metric, weights, coverage and morphology gate need approval. [Root and context definitions](../feature_spec.md#roots-x20x25) · [Module contracts](../module_contract.md) · [Ranking requirements](../requirements.md#normalization-and-ranking-contract)

## Stage I — Independent development

- [x] **TC-01** Implement root observation and X20–X25 using known masks and optional mock trunk geometry. Exercise `synthetic_tree_factory` complete, missing, uncertain base and unreliable width, exposed roots, and an explicit confirmed-absence fixture. Test root skeleton, thickness, base-connected branches and X22 invalidity. Estimated search ROI must retain its quality and may not imply a successful root detection.
- [x] **TC-02** Implement context observation and X26–X37 with complete and incomplete exclusions. Verify `incomplete_tree=True`, known roots excluded from ground and background, valid empty versus unavailable component, detector clipping and disjointness. Publish optional inputs, diagnostics, unit and fixture results for **M1**.
- [x] **TC-03** Implement exact eligible ranking over deterministic fixture records and an in-memory gallery/read double. Cover missing/no-overlap groups, constants, metric bounds, weight validation, ties by stable image ID, insufficient candidates, wrong profile/fit, and an independent hand-computed ranking oracle. Search the complete eligible gallery or prove equivalent exact results.
- [x] **TC-04** Implement query service, UI trace and evaluation runner against explicit synthetic records and a labeled fixture-only mode. Include query upload, Top-5, masks, values, validity, distances, weights, coverage and failure states. Label fixture mode prominently and isolate it from production mode and report claims. Production should surface an unavailable dependency if the gallery or extractor is missing. A deterministic relevance fixture can test metric arithmetic without claiming real performance.

## Stage II — Integration

2026-12-03 checkpoint: C's versioned fixture callbacks now consume A's merged
`ComponentInputs`/`ComponentRegistration` interface. Regional context exclusions,
the pinned-extractor query adapter, exact scalar ranking oracle, downloadable
JSON trace and evaluation/fixed-comparison runner have synthetic integration
evidence. See the [M1 handoff](../logs/TASK-C.md#2026-12-03--develop-sync-and-c-m1-consumer-handoff).
TC-05–TC-07 remain unchecked: no real-quality or production-gallery acceptance
follows from those fixtures. The initial unverified 449-file collection was
removed at the user's request. A later incoming DATA-STD folder now matches all
507 accepted output hashes and is restored locally; quality references,
protocol approvals and accepted M2/M3 are still pending.

- [ ] **TC-05** Wire accepted trunk and canopy/branch metadata into roots/context with A. Verify the intended fallback on actual images, freeze/compare component candidates on development data, and publish root/context quality and limitations to **M2**. Keep the canonical root exclusion and isolate context failure.
- [ ] **TC-06** Replace query and gallery doubles with the M2 extractor and B's M3 database/normalization. Check gallery and fit compatibility, complete eligible search, same preprocessing, exact oracle results, and real trace reproducibility. Record the ranking profile after owner sign-off and keep fixtures from production output.
- [ ] **TC-07** Run real held-out retrieval evaluation after freeze. Record relevance rubric, Precision@5, Recall@5 where defined, completion/coverage, latency, failures, group ablation and weight sensitivity according to the evaluation protocol. Run the real unseen-image demonstration with five distinct eligible results and a separately degraded example using B's setup. Provide the UI walkthrough and observed trace at **M4** for A's combined report and release.

Independent preparation delivered on 2026-12-03 (the three Stage II items above
remain open):

- [x] **TC-05-P** Draft root/context labeling rules and implement the offline
  prediction/reference mask scorer with provenance/checksum and contamination
  checks. Mathematical verification uses synthetic masks only.
- [x] **TC-06-P** Implement the explicit M2/M3 backend port, image integrity checks
  and configurable real-mode UI. Verify behavior using production-shaped test
  doubles; no actual accepted production backend is supplied here.
- [x] **TC-07-P** Implement frozen retrieval protocol validation/execution,
  versioned ranking serialization and draft protocol/config generation. Draft
  proposals await owner review and real-data calibration.
- [x] **TC-05-P2** Implement opt-in estimated root/base and lower-ground
  candidates, preserve estimated quality/invalid feature guards, and freeze one
  bounded development comparison. This completes the experimental implementation,
  not AC-Q-ROOT/CONTEXT or production qualification.
- [x] **TC-04-R** Keep completed query results across UI reruns and invalidate
  them when the query, gallery/profile, mode or candidate set changes. Verify
  successful, degraded and error paths without stale matches.
- [x] **TC-05-P3** Correct estimated search support, compare illumination
  relaxation with a conservative control, retain explicit opt-in/versioning and
  reject the contaminated appearance variant. Root quality acceptance stays open.
- [x] **TC-06-P2** Assemble a C backend directly from B's published prepared
  gallery plus A's pinned registrations, verifying complete membership, image
  hashes, fit/profile consistency and saved normalization. Test with B's actual
  APIs on synthetic data; accepted M2/M3 still required for real acceptance.

## Acceptance, evidence and handoff

- Apply `AC-X20`–`AC-X37`, `AC-Q-ROOT`, `AC-Q-CONTEXT`, `AC-P06`, `AC-P07`, `AC-P10`, `AC-P11` and C's retrieval/demo contribution to `AC-P12`. Use the [acceptance criteria and Definition of Done](../acceptance_criteria.md), [real-image protocol](../team_preparation/evaluation_protocol.md) and [test tiers](../testing.md) for M1/M4. Separate root visibility/false positives, exact rank agreement and judged relevance.
- Run the shared contract test, root/context tests, and `./.venv/Scripts/python.exe -m pytest -v tests/unit/test_similarity.py tests/unit/test_retrieval.py` once created. Validate real query and gallery compatibility with the configured DB integration suite and confirm fixture labeling/failure behavior. R04 requires five decreasing-similarity eligible results in the successful real case. Demonstrate deterministic ties, a degraded query without invented matches, and an intermediate trace that reproduces the rank.
- Record `docs/logs/TASK-C.md` with formula and real segmentation evidence separately, candidate runs, final gallery/fit/extractor/ranking IDs, query split and frozen relevance protocol, latency and coverage, exact metric commands, screenshot/trace and demo recipe. Track artifact paths and permission limits. Use the [evaluation requirements](../requirements.md#experimental-evaluation).
- Handoff using package/status, completed `TC-*` IDs, changed paths, tests and results, profile IDs, real vs fixture evidence, M1/M4 artifacts and unresolved approval/failure status. Stop at the shared round cap or when evidence shows no viable improvement. If M2 or M3 blocks real evaluation, preserve all independent results with the real gate reported `BLOCKED`. A `LIMITED` prototype requires owner review.
- Use the [evidence layout](../acceptance_criteria.md#evidence-layout) and [task handoff template](../templates/task_handoff.md). Label relevance metrics unavailable when judgments are insufficient.
- After claiming, branch `feature/root-context` from approved `develop`. Split reviewable root/context, retrieval and UI/evaluation PRs against `develop`. Request A for contract review and B for data/fit compatibility. [Git and PR workflow](../team_workflow.md#claim-and-branch-workflow)

## Independent preparation: annotation and evaluation guide

The following is C's **proposal for review**, not a change to the canonical
feature specification or an approval of A14/A19/A22–A24. Do not enable production
settings or report held-out acceptance merely because a manifest validates.

### Root/context labeling proposal v1 — TC-05-P

Use guide ID `task-c-label-guide-proposal-v1`. Annotate approved, checksum-verified
P02 images on the canonical 768-wide by 1024-high RGB grid. Store lossless,
single-channel PNG masks with 0 for excluded and 255 for included pixels. Keep
image bytes unchanged. Do not derive independent reference masks from predictions
or use model output as the initial reference. No external AI inference is used.

| Reference | Labeling rule and ambiguity handling |
| --- | --- |
| Exposed roots | Visible woody surface roots attached to the tree-base region. Exclude trunk/basal flare that cannot be distinguished as a root, soil, grass, stones, fallen branches and unrelated structures. Put ambiguous boundaries/attachment into an ignore mask and document the uncertainty. A14 counting/anchor parameters remain pending calibration and approval. |
| Root visibility | `visible`: independently observable exposed roots with nonzero annotated support. `confirmed_absent`: an adequately inspected, observable base region supports absence; the root reference is empty. `unknown`: occlusion, clipping or ambiguity prevents that decision. An empty unknown mask is not a verified negative. |
| Ground | Independently visible ground/support surface. Exclude all known tree/root pixels and uncertain boundaries. Do not copy the algorithm's lower ROI as the reference. Record horizon/ground ambiguity, especially buildings, containers, pavement and sloping terrain. |
| Background | Independently visible surroundings behind the tree. Exclude ground and all known tree/root positives. Ground/background reference masks must be disjoint on jointly annotated pixels. |
| Tree union | Independently annotate the union of visible trunk, foliage, woody branches and roots needed to quantify context contamination. It must include all annotated positive root pixels. Do not substitute the union of algorithm predictions for this reference. |
| Ignore masks | One optional mask per region for genuinely unobservable/unlabeled pixels. Freeze it before inspecting predictions. Preserve earlier annotation revisions and explain corrections; never hide known algorithm errors by enlarging ignore masks afterward. |

For every image retain ID and source hash, split and exposure/correlation records,
annotation author/pseudonym, reviewer, ISO date, tool and revision. Disclose coarse
polygons and disputed boundaries. Include visible roots, verified negatives,
unknown visibility, thin roots, soil/grass lookalikes, clipped/occluded bases,
natural/built settings and incomplete upstream exclusions in the development
plan. Minimum counts and numerical quality thresholds still require A24 review.

The offline scorer takes **saved** predictions; references are never passed to
`ExtractorQuery`, the backend factory, normalizer or production component inputs.
Root PARTIAL/UNCERTAIN predictions are conservatively classified as abstentions.
Their masks still count toward positive-case pixel quality and false-positive
pixels on verified negatives. Primary root IoU/Dice/precision/recall aggregate
only visible reference roots, including misses/abstentions. Empty/empty overlap is
undefined, not a perfect result. Unknown root references have no pixel-quality
claim. Negative false-positive image rate counts any predicted positive pixels,
even when the predictor abstains. Ground/background quality, known-tree
contamination and mutual prediction overlap are reported separately. All reports
retain `quality_gate: NOT_ASSESSED` until reviewed against approved targets.

### Retrieval relevance and ranking proposal v1 — TC-07-P

Use rubric ID `task-c-relevance-proposal-v1` pending owner approval. Review query
and candidate images independently of scores, ranks, filenames and feature
vectors. Judge overall woody-tree morphology at comparable framing: trunk form
and canopy structure are primary; exposed branches/roots provide supporting
evidence. Similar background/ground alone cannot establish relevance. Record
`relevant`, `not relevant` or `unjudgeable`, assessors/date and disagreement
adjudication. Encode known judgments as JSON booleans; omit unjudgeable items from
a partial pool. Do not silently encode unknown as false. Freeze the rubric,
assessor process and cases before scoring a held-out set.

- `judgment_scope: none`: no relevance claims; report coverage/completion only.
- `partial`: record exactly the judged pool. Precision@5 is unavailable if a
  returned item is unjudged. Recall@5 also needs an independently sourced positive
  total of relevant gallery items; a top-5 judged pool does not establish that total.
- `complete`: judge every image in the frozen gallery. The positive total is the
  count of true judgments. Recall is undefined when that count is zero.

Precision uses five slots even for fewer than five results. Failures and
abstentions remain in end-to-end denominators; successful-only metrics are
separate. Gallery-only fit provenance must be supplied by B: a matching fit ID
alone does not prove the query was excluded from fitting. Freeze ID/hash and
known same-tree/near-duplicate grouping across gallery and queries; unknown group
identities are reported explicitly rather than treated as verified independence.

The generated **uncalibrated proposal** uses group order trunk/canopy/branch/root/
context, weights `[0.35, 0.30, 0.15, 0.10, 0.10]`, query coverage 0.50 and pair
coverage 0.45, bounded MAE with a unit missing-coordinate cost and positive shared
trunk/canopy evidence. This preserves morphology priority and all five groups.
These numbers are starting hypotheses for approved development comparisons,
not production defaults or selected best settings. Derive active dimensions from
B's frozen fit; never hand-enable unavailable/constant dimensions. Predeclare
group-removal and weight alternatives before the holdout. Keep weights fixed per
profile; no per-query weight redistribution. Context-only matching stays ineligible.

### Reproducible draft generation and input schemas

Generate new empty drafts in an unused local directory:

```powershell
./.venv/Scripts/python.exe scripts/evaluate.py --init-protocols outputs/evaluation/task-c-protocol-drafts
```

This creates `retrieval_protocol.json`, `segmentation_protocol.json` and
`ranking_proposal.json`. They have `status: draft`, no invented image IDs/hashes,
no approval reference and no accepted profile/fit. They cannot run as a frozen
evaluation. Repeated generation refuses to overwrite existing files. Keep real
images/labels and completed manifests in the team's approved private artifact
store, not in the public source branch.

Both frozen schemas use `protocol_id`, `status: frozen`, explicit `mode` (`real`
or `synthetic_fixture`) and `split` (`development`, `held_out` or `fixture`). Real
protocols require a recorded `approval_ref` and `dataset_manifest` artifact. Each
artifact is `{ "path": "relative-or-absolute-file", "sha256": "64 lowercase hex digits" }`;
relative paths resolve beside the protocol. The approved dataset CSV must contain
the P02 `output_sha256` column, and every referenced real source image must belong
to that manifest. Masks are separate artifacts on the canonical grid.

| Schema | Required case/header fields beyond the common fields |
| --- | --- |
| `task-c-segmentation-v1` | Header `annotation_guide`; nonempty `cases`. Each case has `image_id`, `image` artifact, `prediction_profile_id`, `prediction_code_checkpoint`, `annotation` object (`independent: true`, author, reviewer, ISO date, tool, version), `tree_reference` artifact and `root`, `ground`, `background` objects. Each region has `reference` and `prediction` artifacts and optional `ignore`. Root additionally has `visibility` and `prediction_state` using the exact SegmentationStatus string. |
| `task-c-retrieval-v1` | Header `gallery_id`, `relevance_rubric`, serialized `ranking`, nonempty `gallery` and `queries`. Gallery rows have `image_id`, `image` artifact, `group_id` (known identity or null). Query rows have `query_id`, `image`, `group_id`, explicit `judgment_scope`, `judgments` (ID-to-boolean object or null), assessor list and ISO assessment date when judged. Partial judgments may provide `relevant_total` only with `relevant_total_source`. Complete judgments cover exactly the full gallery. |

Serialize the actual scoring configuration with
`ranking_profile_data(profile)`; restore with `ranking_profile_from_data(data)`.
The schema is `task-c-ranking-v1`, with metric
`bounded-mae-with-unit-missing-cost-v1`, exact extractor/fit/profile identities,
38 JSON boolean active flags, weights and coverage thresholds. The full policy
digest changes if settings change even when a caller reuses the same profile ID.

Validate inputs before loading a backend, then run with a fresh output filename:

```powershell
./.venv/Scripts/python.exe scripts/evaluate.py --validate-protocol PATH_TO_FROZEN_RETRIEVAL_JSON
./.venv/Scripts/python.exe scripts/evaluate.py --segmentation PATH_TO_FROZEN_SEGMENTATION_JSON --output NEW_MASK_REPORT_JSON
./.venv/Scripts/python.exe scripts/evaluate.py --protocol PATH_TO_FROZEN_RETRIEVAL_JSON --backend TEAM_MODULE:FACTORY --output NEW_RETRIEVAL_REPORT_JSON
```

Replace all uppercase placeholders with actual team-provided paths/factory. Input
validation checks artifact hashes, canonical source/mask formats, query/gallery
ID/hash separation, known correlated groups, judgment completeness/provenance
and configuration compatibility. It does not certify human judgment quality,
owner approval authenticity, segmentation quality or normalization fit custody.

### M2/M3 backend port and UI — TC-06-P

The local factory `TEAM_MODULE:FACTORY` returns C's
`services.retrieval.RetrievalBackend` with these explicit inputs:

| Input | Producer/responsibility |
| --- | --- |
| `query: ExtractorQuery` | C adapter wrapping A's accepted PRODUCTION ExtractionProfile/registrations, B's supplied frozen-fit `normalize(extraction) -> Record` and the approved RankingProfile. References/judgments are not inputs. |
| `records` | B's complete compatible gallery read, not ANN Top-N preselection. C materializes a fixed snapshot, verifies unique IDs/profile/fit and copies read-only numeric payloads before exact ranking. |
| `gallery_id` | B's published version identity. |
| `image_sha256` | B's exact mapping of candidate image IDs to source image hashes, covering every candidate. |
| `read_image(image_id) -> bytes` | B/team local image reader. C checks the returned bytes against the published hash before UI display. No SQL is introduced into the UI. |

The port rejects fixture extraction profiles in real mode and rejects malformed,
duplicate or mixed-version snapshots. It cannot establish M2/M3 acceptance without
the producer evidence. The module/factory name is an explicit deployment setting,
not a bundled fake production implementation. A/B can review this port now and
provide the adapter once their interfaces are published.

```powershell
$env:TREE_CBIR_BACKEND = 'TEAM_MODULE:FACTORY'
./.venv/Scripts/python.exe -m streamlit run app.py
```

Choose **Kho ảnh thật** and upload a JPEG/PNG. Missing configuration stays
explicitly unavailable. Restart the app when replacing a frozen gallery/backend
snapshot. The synthetic mode remains separately labeled with its own sample and
gallery; real mode never substitutes that sample/gallery. Tests of the real-mode
boundary use explicitly synthetic, production-shaped doubles in test paths;
they are not real-data demonstrations or owner-approved production profiles.

### Human reference editor for TC-05

The offline editor makes the current reference-data blocker actionable. It is
separate from the required query UI and uses no additional dependency. The
default selection is only the six historically seen AUTO calibration images;
it does not scan or display unknown holdout cases or algorithm predictions.

```powershell
./.venv/Scripts/python.exe scripts/evaluate.py --init-annotations outputs/evaluation/task_c_annotation_2026-12-03/human_project
./.venv/Scripts/python.exe scripts/evaluate.py --serve-annotations outputs/evaluation/task_c_annotation_2026-12-03/human_project/project.json --port 8766
```

The project has already been created locally. Reuse it with `--serve-annotations`;
initialization requires a new directory and will not overwrite existing work.
Open `http://127.0.0.1:8766` on this machine. The service binds only to loopback.

1. Select an image and a layer: exposed roots, other tree pixels, ground,
   background, uncertain/ignore, or the inspected root-base ROI. Click polygon
   vertices and close the polygon. Add further polygons as needed. Drafts can
   be saved before completion; switching images saves completed polygons first.
2. Label from the original image, without consulting algorithm masks. Tree
   reference is the union of manually marked tree and root positives. Unpainted
   pixels remain ignored, not assumed negative. Overlapping positive tree/ground/
   background classes must be corrected or explicitly ignored before export.
3. Use `visible` only with positive supported root labels and an inspected ROI.
   Use `confirmed_absent` only after actually inspecting the ROI, painting its
   known content (or explicitly ignoring uncertain pixels), and confirming no
   exposed roots. Unobserved/occluded cases stay `unknown`.
4. Record the real annotation author, reviewer, date/version and uncertainty
   notes. Confirm independent creation and completed review only when true, then
   export. Every save/export creates a new revision; source images and earlier
   revisions are preserved. The result is still `reference_draft_not_frozen`,
   without invented approval, algorithm prediction or acceptance status.

Once all selected images have reviewed references, bind them to the frozen
six-image runtime outputs without rerunning inference or showing predictions to
the annotator:

```powershell
./.venv/Scripts/python.exe scripts/evaluate.py --prepare-mask-protocol outputs/evaluation/task_c_annotation_2026-12-03/human_project/project.json --prediction-run outputs/evaluation/task_c_dataset_2026-12-03/seen_runtime --prediction-checkpoint f5fe2549a4ba37b14a82a9d2880436e59142467f --mask-protocol-directory outputs/evaluation/task-c-mask-protocol-v1
```

The binder refuses missing references, source mismatches, invalid masks and
manual drafts changed since review. It requires the recorded prediction code
checkpoint, preserves actual component states and treats missing predictions as
empty masks only for error accounting; it never infers confirmed absence. The
new protocol remains a **draft** with no approval. Freeze its identity/protocol
and record the actual owner decision before the real evaluation command described
above. This seen development pilot cannot serve as an untouched held-out result.

Actual image/reference projects, source data and browser profiles remain under
ignored local evidence directories. Browser and unit verification use separate
synthetic projects, never the real human project. No real-image reference labels
have been generated by the agent. TC-05 stays open until references, quality
measurement and the applicable review gates are actually complete.

To replace unsuitable development cases, create a **new** project rather than
overwriting saved labels. Use `--annotation-images` with explicit accepted IDs
and `--selection-ref` recording their development provenance. Custom selections
are marked as candidates with split confirmation pending, not certified holdouts:

```powershell
./.venv/Scripts/python.exe scripts/evaluate.py --init-annotations outputs/evaluation/task_c_annotation_2026-12-03/replacement_project --annotation-images 120.jpg 160.jpg 205.jpg 333.jpg 398.jpg 418.jpg --selection-ref "Published development sample selectors and explicit validation selectors; full split confirmation pending"
./.venv/Scripts/python.exe scripts/evaluate.py --serve-annotations outputs/evaluation/task_c_annotation_2026-12-03/replacement_project/project.json --port 8767
```

This replacement project already exists locally. Its four sample IDs come from
`run_slic_experiments.sample_names` in `services/trunk_dataset.py`; 398/418 are
explicit `_NEW_VALIDATION` IDs in `experiments/p03_v3/development.py`. The full
development split archive remains unavailable, so record that limitation before
optimization/evaluation and do not claim independent test separation. Visibility
must be judged by the annotator from the original RGB, not inferred from these
selectors. The original six-image project and draft history remain at port 8766.
Old cases may supply difficult/unknown or verified-negative coverage later, after
human review; do not automatically relabel them as absent based on this request.

The plain-language editor is now live at `http://127.0.0.1:8768`, serving the same
replacement project. Save in the old tab before opening the new address; the old
servers remain available so unsaved browser work is not interrupted. Restart it
with the replacement-project serve command above using `--port 8768`.
The UI calls polygon completion **Vẽ xong vùng này**, draft saving **Lưu để làm
tiếp**, and reviewed export **Lưu bản đã kiểm tra**. Each region has a short
explanation; version metadata is preserved internally and optional notes are
collapsed. Annotation formats, review declarations and export requirements are
unchanged. An export still does not freeze or approve the evaluation protocol.

### Drawing checks without changing labels

The latest editor is at `http://127.0.0.1:8769`, using the same replacement
project. Save any unfinished work in the old tab before opening the new address;
old servers are left running. Use the serve command above with `--port 8769` to
restart this version.

**Kiểm tra bản vẽ** checks the current drawing without saving, exporting or
changing polygons. Purple boxes locate overlap between tree/ground/background;
each pair shows at most its 50 largest connected conflict regions, with an
explicit warning if more exist. Small regions have enlarged display boxes only,
never enlarged masks. The check also lists missing author/reviewer/date/review
declarations and the first blocking geometry error. It warns about missing
positive ground/background examples separately from export readiness.

Correct clearly conflicting regions manually. Mark genuinely uncertain
boundaries using the existing gray ignore tool; do not exclude known prediction
errors after looking at outputs. Neither minor conflicts nor unreviewed human
drafts are automatically accepted. Checks are cleared when drawing/metadata
changes; late results for older content are discarded.

For a reproducible, read-only audit of saved drafts:

```powershell
./.venv/Scripts/python.exe scripts/evaluate.py --check-annotations outputs/evaluation/task_c_annotation_2026-12-03/replacement_project/project.json --output outputs/evaluation/NEW-drawing-audit.json
```

Reports retain `quality_gate: NOT_ASSESSED`. Passing export checks only validates
entered data/declarations, not actual reviewer identity or semantic correctness.
The user now explicitly confirms they are the reviewer. Self-review is allowed;
the reviewer need not be another person. Exports disclose `review_mode:
self_review` when author/reviewer identities match. Independent creation means
independence from the predictions being scored, not a requirement for two people.

The latest self-review wording is served at `http://127.0.0.1:8770`, using the same
saved project. Old servers/tabs are preserved. Six new metadata-only revisions
record the user's self-review under their existing `phanthek2` identity. Previous
revisions, polygon coordinates, visibility, inspected-root flags and existing
independence declarations remain unchanged. No project-owner protocol approval
or geometry correction follows from the user's review confirmation alone.

An exploratory context comparison has been run from these coarse drawings and
the already saved replacement predictions. It evaluates uncontested manually
labeled pixels only, excludes contradictory class pixels symmetrically and
reports all excluded counts. This separate, explicitly provisional diagnostic
does not export qualified references or relax the strict scorer/exporter. Root
quality is not evaluated without a manually defined inspected-base domain. The
private report and derivation script are under
`outputs/evaluation/task_c_self_review_2026-12-03/`; see the task log for results
and limitations. No parameter tuning is authorized by this diagnostic.

### Published B normalization adapter — TC-06 preparation

Remote `duckieyhl-task-b-canopy-branch` at `88272b8` now publishes B's provisional
Min–Max/batch APIs. They are not yet merged into `develop` or accepted as M3.
C's `FrozenFitNormalizer` consumes the supplied frozen fit and B's
`normalize_features` function. It never fits queries, performs SQL or changes B's
saved validity. B keeps supported constant dimensions valid; C consistently
excludes them using the ranking active mask. Profile/fit IDs, active support,
bounded clipping policy and normalized array shapes are checked. Gallery records
use the same adapter's `record(image_id, normalized_observation)` method.

```python
from tree_cbir.normalization import normalize_features  # Published B implementation required.
from tree_cbir.services.retrieval import ExtractorQuery, FrozenFitNormalizer

normalizer = FrozenFitNormalizer(supplied_fit, approved_ranking, normalize_features)
query = ExtractorQuery(supplied_extraction_profile, supplied_registry, approved_ranking, normalizer)
# Convert every record from B's complete, compatible snapshot through normalizer.record(...).
```

An isolated detached B worktree with C-owned source verified the real B API on
explicit synthetic observations, constants, unavailable dimensions, clipping,
unchanged gallery fit and an independently calculated exact ranking. This does
not supply accepted providers, a production extractor/gallery, or real retrieval
evidence. B still needs to publish compatible complete candidate reads and the
actual gallery/fit; A still owns accepted M2 production wiring. No B/shared files
were changed or merged by C.

### Actual A/B/C component rehearsal — TC-05

The published A Hybrid callback, B `observe_canopy`/`observe_branch` APIs and C
root/context callbacks can now be exercised together through the owned runner.
Use a combined development checkout containing B `88272b8` and C `538c1b7` or
later; the current C branch deliberately does not merge an unaccepted producer
branch into develop. The CLI fails clearly if B's APIs are absent.

```powershell
./.venv/Scripts/python.exe scripts/evaluate.py --development-components PATH/TO/project.json --runtime-output NEW_DIRECTORY --producer-ref 88272b8277e680a7e368aac89beaee5f6f915628
```

The project supplies only offline image IDs/hashes; inference callbacks receive
RGB and typed observations, never human polygons or review data. The runner
verifies source bytes, freezes configurations, source hashes and producer pins,
uses A's shared orchestration and writes new per-image masks/traces. B defaults,
C candidate parameters and the explicitly unreliable bottom-quarter context
ROI are unchanged. This is a development/fixture profile, not A's accepted M2
production factory. Existing results are never overwritten.

On six verified images all callbacks ran without runtime failure. B canopy/branch
inputs now exist; context excludes all their known positive pixels as well as
known trunk/root positives. A's trunk remains uncertain in all six cases, so C
correctly reports `unreliable_trunk`, with the upstream status, rather than
`missing_trunk`. C's root component pin is revision 2 for this diagnostic schema;
root mask/measurement rules and quality guards were not relaxed.

The same frozen coarse manual reference domains show background macro IoU
0.1599 to 0.2715 (3 positive-reference images); ground stays 0.5709 (4 images).
These are exploratory comparisons only. All 38 feature positions remain invalid
in this run; all root/context states remain uncertain. C still needs qualified
root observations, a justified ground ROI/color profile and formal real-image
validation, in addition to accepted upstream providers. Publishing code alone
does not resolve those quality/semantic gates. See the latest log for replay,
test evidence and owner-specific handoff.

### Completion checkpoint and bounded candidate — 2026-12-03

Initial local code: estimated candidates `b89bd6c`; UI persistence `690d791`.
The later root-search fix is `b8376c0`, described below. These commits are
prepared on `feature/root-context` for the user to push.
No develop/main merge or automatic production promotion is included.

The strict root callback remains the default. Opt-in development flags
`--estimated-root-fallback --estimated-ground` add a largest-supported visible
trunk-component estimator, lower-band median width and visible-foot anchor.
These are explicitly **estimated**, not measured biological geometry. The root
search still uses attached basal bark-color pixels. The ground boundary is a
provisional visible-foot/width rule with a disclosed fixed fallback; it never
asserts a reliable horizon. All known tree/root masks remain excluded. Source
images, upstream masks, annotations and earlier results are unchanged.

The opt-in root callback is revision 3; strict revision 2 is retained. Both
remain FIXTURE-only. Estimated observations cannot make X20–X25 valid or enable
confirmed absence. Ground/context validity remains blocked without trusted ROI
and exclusion evidence. No HSV thresholds, owner decisions or measured flags
were invented to create a usable production vector.

One predeclared candidate round used the six already-exposed local cases, with
the same frozen coarse reference domains and unchanged B defaults. Full formal
split confirmation remains pending, so this is not an independent test or
production calibration. Parameters were not adjusted after observing results.
It completed 6/6 images: root candidates PARTIAL in all six, context UNCERTAIN,
all 38 positions still invalid. Ground macro IoU changed 0.5709 to 0.6843 (n=4),
background 0.2715 to 0.3958 (n=3). On the single inspected positive root example,
333.jpg, only 2 of 16,393 supported root pixels were recovered (IoU 0.000122).
There are no verified-negative root examples. Do not advertise this as successful
root detection or enable the candidate by default. Keep it experimental and stop
further label-driven rounds until adequate reference/split evidence is available.
This initial checkpoint used **1/3 meaningful rounds**; the follow-up below
exhausts the default three-round budget.

The UI now persists a successful result/trace across reruns. Query bytes, mode,
gallery identity, ranking profile and small-gallery selection invalidate old
results; a failed query cannot resurrect them. Fixture and supplied real-backend
paths both have interaction tests. No cache or fixture is substituted for a
missing production backend.

#### Final checklist for the current checkpoint

| Deliverable | Verified status | Remaining requirement / accountable task |
| --- | --- | --- |
| X20–X37 measurement math, validity, clipping, exclusions | PASS on fixtures | Actual-image qualified regions still required (C, with A/B inputs). |
| Exact ranking, fit/profile compatibility, missingness, ties | PASS on fixtures; actual B normalization API consumed | Accepted complete gallery/fit read snapshot (B), accepted query extractor (A). |
| Upload, results, diagnostics, trace download, degraded/error UI | PASS on fixtures and production-shaped test backend, including reruns | Actual unseen-query demo over accepted real gallery (C after M2/M3). |
| Actual A/B/C callback wiring | PASS on six-image development runtime and combined contracts | Quality/provider acceptance remains pending; runtime success alone is insufficient. |
| Root detection quality | NOT ACCEPTED: single coarse positive, almost completely missed; no verified negatives | C method qualification and proper positive/negative evaluation; A's supported base/width or an accepted fallback. |
| Ground/background quality | PARTIAL exploratory overlaps only | C ROI/color/coverage policy, qualified exclusions and approved evaluation protocol. |
| PostgreSQL/gallery M3 | BLOCKED: no configured DATABASE_URL or accepted full read snapshot | B supplies accepted gallery/fit, complete candidate reads and reproducible connection/replay. C does not invent SQL/ingestion. |
| Held-out Precision@5, recall, ablations, latency and M4 | BLOCKED | C runs after accepted M2/M3, frozen split/ranking and real relevance judgments. |
| Available combined unit regression | PASS: latest 298 passed, 2 private A cases deselected/BLOCKED | A/custodian supplies private fixtures to the authorized runner. |
| Dependencies / lint / owned formatting | PASS | Whole-repo format check flags an unchanged A-owned code fence in docs/module_contract.md; route its formatting through A. |
| TC-05 / TC-06 / TC-07 / release acceptance | OPEN | Do not mark complete or LIMITED without the required evidence/owner decision. |

This matrix is the handoff for the user's requested completion audit. It
supersedes any earlier impression that all independent requirements or the whole
package were finished. Source and partial evidence are reviewable; academic
acceptance is not fabricated to satisfy a clean checklist. See the latest task
log/progress for commands, hashes and the next action.

### Root-search repair and rejected appearance relaxation

Local source checkpoint `b8376c0` adds `root_search.py` and
`--robust-root-search`, requiring explicit `--estimated-root-fallback` and
`--development-components`. Misplaced experimental flags are rejected rather
than silently ignored. Strict and previous estimated callbacks retain their
behavior; the opt-in support-aware callback is revision **5**, still FIXTURE-only.

When base/width are only estimated, the new search covers full image width and
uses a vertical uncertainty band based on visible component height. This avoids
claiming a few estimated trunk widths bound the actual roots. It uses no manual
ROI or image identity. On 333.jpg it covers all 16,393 scored reference pixels,
versus 1,585 before. This repairs the search-domain defect, not the root classifier.

Round 2 tested illumination weighting, three deterministic basal color strata
and short-gap closing. It recovered 1,476 supported root pixels (9.00% recall),
but overlap with coarse manually labeled ground across the six images increased
from 25 to **30,829 pixels**, and other-tree overlap from 144 to **14,481**.
There were also 4,569 predicted root pixels outside the single scored root domain.
The high precision inside that mostly-positive domain is not representative.
**Reject this relaxed appearance setting as the default.**

Round 3 kept the expanded ROI but restored original appearance/attachment:
full Lab distance, one median, radius one width, no closing expansion and one-pixel
attachment. Root predictions and coarse ground/background scores then matched
round 1: only 2 supported root pixels on 333.jpg, 25 ground-overlap pixels over
the six examples. This control isolates the remaining color/connectivity
limitation and avoids adding the rejected false positives. Current defaults for
the opt-in support-aware configuration use this conservative control. Neither
it nor the old strict callback is claimed to provide accepted root quality.

Three meaningful method rounds are now used (**3/3**). Stop further optimization
under the default budget; the project owner needs to choose the next method/data
scope or a documented LIMITED scope, and proper evaluation references/split are
still necessary. Self-review remains valid; no second reviewer is demanded.
The latest combined regression has 298 passing tests and 2 unavailable private
A cases. Detailed before/after counts and frozen snapshots are in the task log.

### Prepared-gallery backend constructor — TC-06-P2

`services/retrieval.py::backend_from_prepared_gallery` now accepts B's
`PreparedGalleryBatch`, A's production registrations, the chosen ranking profile,
B's `normalize_features`, an image reader and the separately published expected
image/hash map plus manifest digest. It performs no SQL, ingestion, fitting or
automatic qualification. The expected publication metadata must come from the
actual M3 release, not be synthesized from an accidentally partial candidate read.

The constructor rejects fixture profiles, empty/mismatched registrations,
wrong fit-manifest/profile IDs, duplicate or nongallery observations, missing or
unexpected images, hash mismatches, invented validity and stale normalized values.
It applies B's frozen normalizer to check saved vectors (absolute tolerance
1e-12) without refitting. The backend snapshots arrays/maps; its gallery identity
binds image manifest, extractor and fit. A changed fit cannot silently reuse the
same snapshot identity. Current strict/degraded/Top-5 semantics are unchanged.

The actual B API was exercised end-to-end on explicitly synthetic contents:
prepare B gallery/fit, build C backend, call A's shared query assembler with
production-shaped test callbacks, normalize with the same B fit, and compare C
ranking to an independent exhaustive oracle. This is not an accepted production
bundle or a claim of real retrieval quality. Latest checkpoint: `18b4ab7`.

#### Thông tin nhóm cần bàn giao để chốt Task C

Người dùng không cần tự tìm tên module. Hồ sơ Task B hiện vẫn ghi việc công bố
kho ảnh chạy thật là chưa hoàn thành; code đã push không đồng nghĩa đã có gói này.

| Bên bàn giao | Cần cung cấp cụ thể | C dùng để làm gì |
| --- | --- | --- |
| Task A | Bộ cấu hình và các hàm nhận diện đã được nhóm chấp nhận, có phiên bản rõ ràng và lệnh gọi lại được | Trích cùng bộ 38 đặc trưng cho ảnh truy vấn; ghi đúng phần chưa đáng tin cậy. |
| Task B | Kho ảnh đầy đủ, bộ chuẩn hóa đã lưu, danh sách ảnh kèm mã kiểm tra, cách đọc ảnh/dữ liệu và hướng dẫn kết nối/chạy lại | Nối trực tiếp vào bộ nhận dữ liệu mới của C; kiểm tra đủ ảnh, đúng phiên bản và không chuẩn hóa lại theo ảnh truy vấn. |
| Nhóm trưởng / người phụ trách nghiệm thu | Bộ ảnh dùng kiểm tra riêng, tiêu chí đạt và quyết định cho phần nhận diện còn hạn chế | Đánh giá đúng chất lượng rễ/ngữ cảnh và kết quả tìm kiếm; không tự ghi đạt khi chưa đủ bằng chứng. |

C đã có phần ghép và kiểm tra hợp đồng dữ liệu. Phần nhận diện rễ vẫn chưa đạt;
ba vòng thử mặc định đã dùng hết và không có ảnh âm tính về rễ đã xác minh. Việc
tự kiểm tra của người dùng được giữ nguyên; không yêu cầu thêm người kiểm tra.
TC-05/TC-06/TC-07 vẫn mở cho đến khi có kết quả và dữ liệu thực tế đáp ứng yêu cầu.
