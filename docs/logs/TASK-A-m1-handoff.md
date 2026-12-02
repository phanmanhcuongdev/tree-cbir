# TASK-A Stage I and M1 handoff

## Status and revisions

TASK-A Stage I is **PASS** within the owner-accepted scopes of TA-01 through TA-04. The accepted Stage I code checkpoint is `2f6e4555d9e39a2853249347116e114f99ad3c0d`. The bounded P03 review at `15a2ce42e56a61d12b17ed1ca823ba0b3800188e` and the V3 code/documentation checkpoints `19b306768de1f5ae208d221539325315b34a2bec` and `d58e86680e730497f02dd22a95db73ec1b9c77a0` were also accepted. These are local provenance IDs.

B/C should use the **published head SHA** reported in the Stage I PR. Fetch `feature/trunk` to review it and sync to the verified `develop` after the PR merges. The release branch starts from the audited snapshot `789c70c9a3bebf054f34123d87bfbac07b340e28` on public base `2a330fbfa54a05f4e49086652c3b51e17f535589` and adds the final handoff documentation. The final release head supersedes `789c70c` as the SHA for handoff. Private history and evidence remain outside the publication ancestry.

**P03 remains PARTIAL.** Hybrid AUTO iteration 03 is the default and lacks production quality acceptance. The owner closed V3 after one bounded development fit and ruled out V4 or more segmentation optimization. Hybrid/V2/V3 source, weights and evidence remain preserved under their respective scopes. **M1 from TASK-A is ready for review. Whole-team M1 is pending. TA-05 is unopened.**

On 2026-12-02, the upstream repository exposed only `main` and `develop`, both at the base SHA, and no pull-request head refs. There is no verifiable B/C branch progress from upstream. This observation does not cover unpublished member work.

## Shared interfaces and evidence required

| Owner | Interface and dependencies | Evidence needed for M1 and TA-05 |
| --- | --- | --- |
| A / trunk | `segment_hybrid_trunk(rgb) -> ComponentSegmentation[TrunkGeometry]` and `extract_hybrid_trunk(rgb) -> ComponentResult[TrunkGeometry]`. Pin `HYBRID_TRUNK_VERSION` from the runtime. This is AUTO iteration 03 and its TA-03 profile with the NumPy/OpenCV/scikit-image versions in the config ID. | Shared mask and geometry quality fixtures are accepted. Current expected height and bark fields remain unavailable. |
| B / canopy X9–X16 | Register a callback with RGB and `ComponentInputs.trunk`. Return measured `canopy_roi` quality when supported and its `roi_source`. | Supply the versioned callback for M2 and M1 fixtures for missing/uncertain trunk, independent ROI, and leafless versus unknown. |
| B / branch X17–X19 | Use the selected `ComponentInputs.canopy_roi` and quality from canopy. Declare the actual mask via the added optional `BranchGeometry.canopy_roi_used`. Set the added `independent_topology` flag only with measured corroboration. | Demonstrate matching/mismatching ROI, containment, regular and independent topology, and per-feature validity. Provide the callable and pinned version. |
| C / roots X20–X25 | Receive mask and independent base/width/bark quality. X20 needs measured nonempty root ROI, measured base and positive measured canonical width. X22 uses the shared `has_measured_trunk_width` guard. X24 also needs independently supported base attachment. | Provide versioned root callback and fixtures for absent/uncertain/clipped base, zero or unreliable width, estimated fallback, ROI containment and independent root outputs. |
| C / context X26–X37 | Receive four tree observations. Use masks and their status for exclusions. Declare independently covered exclusions per region via `diagnostics["independent_exclusions"]`. | Supply versioned context callback and fixtures for root exclusion, explicit absence/uncertainty, partial independent coverage, and overlap rejection. |
| B/C / extractor consumers | `extract_features(rgb, profile=..., registrations=..., metadata=...)` takes canonical P02 RGB and explicit `ComponentRegistration(group, version, kind, operation)`. The callback takes `(rgb, ComponentInputs)`. The output appends optional `FeatureExtractionResult.profile` with identity and version pins. | Review once-only dependency execution, missing-group behavior, version compatibility, consumer handling of invalid slots and serialization. Share corresponding commands, observed pass/fail and version IDs. |

`BranchGeometry(skeleton)` and legacy `FeatureExtractionResult(...)` positional constructors remain compatible. Legacy direct assembly can return `profile=None`. Persist explicit profile identity, mode and version records. Generic `dataclasses.asdict(profile)` cannot serialize the immutable pin mapping. B/C should never promote a fixture tag to production. The approved M2 production configuration must use matching algorithm versions for ingestion and queries. [Full contract and runnable fixture](../module_contract.md#p08-orchestrator-handoff-ta-04)

## Synchronize and test

After the owner publishes the snapshot, verify the SHA in an isolated review checkout. If the clone uses a different remote name, substitute it for `upstream`.

```powershell
git fetch upstream refs/heads/feature/trunk:refs/remotes/upstream/feature/trunk
git rev-parse upstream/feature/trunk
git worktree add --detach ../tree-cbir-m1-review upstream/feature/trunk
```

Compare the output SHA to the owner's handoff before using the checkout. Keep task branches on the approved `develop` workflow. Review the interface in the snapshot before M1. Incorporate the interface in member branches from the approved `develop` after the project owner coordinates that integration. Run from the review checkout with the project environment described in [GUIDE](../../GUIDE.md).

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests/unit/test_extractor.py tests/unit/test_component_contracts.py
.\.venv\Scripts\python.exe -m pytest -q tests/unit/test_trunk_features.py tests/unit/test_trunk_component.py tests/unit/test_trunk_v3.py
git diff --check upstream/develop...HEAD
```

For a fixture registration, use the exact `AlgorithmVersion` from the provider's `ComponentState` in both `ExtractionProfile(..., kind=ExtractionProfileKind.FIXTURE, component_versions=...)` and `ComponentRegistration`. Precomputed results are fixture-only. For the eventual production registry, pass each accepted provider with `ExtractionProfileKind.PRODUCTION` and a pinned matching version after owner approval. Never assume positions with value 0 are measured. Check `valid` for every position.

## Production readiness and conditional LIMITED option

| Feature | Current adapter and requirement |
| --- | --- |
| X0 | **Invalid**. A01 requires independently qualified full-bole base and crown attachment for a positive expected height, a trustworthy observed span, and approved support/clipping/occlusion rules. Candidate formula is `H_mask/H_expected`. Retain the historical heuristic in replay evidence. |
| X1–X3 | **Invalid** in the adapter. The approved development candidate is D65 Lab median. Production needs A02 sign-off on the color representation, reviewed bark masks, real lighting/purity/coverage checks and minimum support, plus an approved profile version. |
| X4 | Can be measured from all supported rows as median coordinate span divided by image width. The adapter gates width when the mask is uncertain, support is absent or a side edge is touched. Zero can be a valid coordinate span and cannot supply X22. |
| X5–X6 | Can be measured when centerline support is trustworthy. X5 requires at least two distinct rows. X6 requires at least three and a trustworthy observed span. |
| X7 | Can be measured from trustworthy base/extent and supported rows in the closed 15–60% basal band, with fractional medians preserved. |
| X8 | Can be measured with reliable extent and observable topology. The current Hybrid adapter conservatively gates row gaps and side clipping. A valid measured mask may legitimately have zero junctions. |

**Proposed only, pending owner approval.** If any production quality gate remains unmet, consider an explicitly versioned **LIMITED supervised demonstration and development comparison**. Record the exact dataset, recipients, allowed uses, expiry/review condition and retained FAIL/BLOCKED clauses. Keep X0–X3 invalid. Expose X4–X8 only with individual evidence and report per-feature, per-group and per-pair coverage. This permits at most 5/9 trunk features and 34/38 total features even with every nontrunk dimension valid. Actual coverage can be lower. In the bounded 30-image diagnostic, only four observations passed the adapter's reliable/partial mask gate. This is a diagnostic upper bound on trunk measurement availability for that run, with no integrated corpus coverage claim.

- B may use independently corroborated canopy ROI when the trunk is unavailable. Branch area still needs the shared measured ROI. Independent topology must be explicitly evidenced.
- C must retain X20/X24 base guards and X22 positive measured width. An estimated root ROI remains a fallback quality state. Context needs rooted tree exclusions or independently supported region coverage.
- Ingestion must persist raw values, validity and approved profile/version; fit Min–Max on valid indexed observations and version the fit. Keep the limited gallery/profile separate if approved. For normal queries and degraded queries, score only compatible query/gallery evidence under approved A22/A23 coverage rules. Insufficient morphology or overlap yields an explicit degraded or abstained response. Show only actually eligible matches, with fewer than five reported honestly. Keep context-only matches ineligible.
- Owner sign-off on the LIMITED scope, A24 gate/protocol and applicable A25 profile/corpus migration is required before claiming any scoped release. This proposal does not waive the historical AUTO misses or the incomplete A01/A02 verification.

## Integration gates

1. **M1 / before TA-05.** B/C must return interface/version evidence and fixtures in the table, acknowledge shared changes, and agree the dependency/fallback behavior. The owner must confirm M1 and authorize TA-05 with accepted B/C producer entry points and candidate pins. The local fixture registry is not production wiring.
2. **M2 / extraction.** Wire A trunk and accepted B/C producers under one explicit profile after M1. Verify missing trunk, shared canopy ROI, width/ROI gates and context failures with targeted and integrated tests. Freeze real-image protocol and extractor/feature semantics. A01/A02 approval is needed to enable X0–X3. A24/A25 and the mandatory gates govern release, or the owner may explicitly scope a LIMITED candidate. Publish the profile, compatibility evidence and failure behavior to B/C.
3. **M3 / ingestion and normalization.** B must provide schema/migration and idempotent ingestion, standardization checks, dispositions for all 507 manifest entries, ≥500 report-eligible records for R01, fit artifact/hash, gallery ID and profile-compatible exact candidate reads. Verify round trips, rollback/replay, stale-profile rejection and query reuse of the same fit. C confirms the read path against a fixture and then the real gallery.
4. **M4 / retrieval and final evidence.** C must supply exact eligible Top-5 with stable ties, approved score/coverage settings, independent relevance evidence and working UI/demo traces for successful and degraded queries. B verifies rerun/replay. A compares ingestion/query profile and feature validity, runs the integrated regression, reconciles P12 evidence and reports unmet criteria before any release approval.

## Stage I pull request

**Title** · feat(task-a): complete Stage I trunk extraction and M1 interface handoff

**Base** · `develop` at `2a330fb`
**Compare** · `feature/trunk` (reviewed publication snapshot)

### Summary

- TA-01 records the owner claim, frozen Hybrid comparator and historical evidence. TA-02 adds canonical X0–X8 measurement and independent validity. TA-03 adapts Hybrid output to the shared trunk types. TA-04 adds explicit once-only orchestration, 38-slot assembly, profile pins and dependency/failure guards.
- Include isolated V3 tooling and its development summary for reproducibility. Hybrid remains the default. The owner closed V3 after the single comparison, which improved mean IoU but left usable masks at 2/14 and lost two Hybrid-usable thin cases. The model, images and private artifacts remain in local evidence storage.
- Shared review requested from B for canopy/branch ROI and topology provenance and from C for measured trunk dependencies and context exclusion. Verify complete and degraded fixtures, version IDs, compatible input/output types and profile identity use.

### Verification

- Unit regression **169 PASS, 0 FAIL, 0 SKIPPED**, with two artifact-dependent checks explicitly deselected and BLOCKED. Ruff lint and format passed on all 13 changed Python files. The cumulative diff whitespace check passed.
- Synthetic acceptance is limited to TASK-A Stage I. P03 remains PARTIAL, real production AC-P08 remains pending and whole-team M1 awaits B/C. TA-05 and production wiring are outside this PR.
- See the [contract and reproduction commands](../module_contract.md#p08-orchestrator-handoff-ta-04), [progress record](../tasks/progress/TASK-A.md) and [evidence log](TASK-A.md).

### Publication

The owner approved publication of the audited Stage I release, PR review and merge into `develop` after required checks. The final release branch is `codex/task-a-stage-i-release`. Verify the release head before pushing it to the remote `feature/trunk` with a non-force push. Keep the internal branch and research evidence.

```powershell
git rev-parse refs/heads/codex/task-a-stage-i-release
git ls-remote upstream refs/heads/develop refs/heads/feature/trunk
git push upstream refs/heads/codex/task-a-stage-i-release:refs/heads/feature/trunk
```

The PR targets `develop`. Review and merge it through GitHub's normal protection rules. Keep `main` and the remote feature branch intact. The Stage I PR is not whole-team M1 or permission to start TA-05.
