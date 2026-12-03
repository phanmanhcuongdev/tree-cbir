# Shared module contracts — 03/08

## Current redesign contracts

P02 and `DatasetImage` are shared. `extract_structure(rgb)` accepts canonical uint8 RGB and returns a finite bounded 108-vector, a Boolean usability outcome and source-independent diagnostics. The descriptor contains no filenames, labels or ground-truth data. `StructureObservation` validates dimensions and bounds and takes an immutable float32 snapshot. The per-image guard applies before ranking, while zeros in an otherwise usable vector keep their measurement meaning.

`publish_gallery` and `read_gallery` use a versioned PostgreSQL snapshot with SHA-256 membership and all four profile versions. `load_structure_gallery` performs the read in a repeatable-read transaction. Ingestion keeps every selected catalog record unless catalog integrity fails, publishes atomically and retains usability separately. Any existing ID with changed content is rejected. The physical namespace protects the baseline.

`StructureGallery.search(source)` accepts uploaded bytes and returns the canonical RGB array plus a JSON-compatible trace. The trace includes original descriptor values, any projected query used for scoring, candidate values, per-cell distance terms, final ordered scores and timings. A query can return `ok`, `already_indexed`, `insufficient_structure` or `insufficient_candidates`. Decode failures are handled by the caller. The remaining contracts are retained for legacy X0–X37 uses only.

The shared boundary is implemented in `src/tree_cbir/component_contracts.py` and reuses `RGBImage`, `BinaryMask`, `SegmentationResult` and `FeatureExtractionResult` in `src/tree_cbir/models.py`. Feature meanings and quality decisions live in the [feature specification](feature_spec.md) and [decision register](team_preparation/specification_decisions.md). This document is the source of truth for the implemented Stage I interfaces and the proposed component responsibilities. The contract accepts explicitly registered providers. Accepted production B/C registrations are still pending.

## Canonical representations

| Item | Contract |
| --- | --- |
| Image | NumPy `uint8` RGB with shape `(1024, 768, 3)`. P02 returns contiguous arrays. The boundary checks shape and dtype. Explicitly convert RGB to BGR if calling an OpenCV operation that expects BGR. |
| Mask or ROI | NumPy bool with shape `(1024, 768)`, aligned to the image. `True` is membership. Missing means the key is absent. An empty mask has no foreground and still requires a status to distinguish absence from uncertainty. |
| Point | `(x, y)` in pixel-center coordinates, origin upper left. Integer pixel indices or finite subpixel coordinates in bounds. Modeling coordinates are `(x, y)` while array access is `[y, x]`. |
| Bounding box | `(x, y, width, height)` in integer pixels, positive sizes and within the canonical image. The covered slice is `[y:y+height, x:x+width]`. A box at `(767, 1023, 1, 1)` is valid. A missing box is `None`. Box width and X4's coordinate span are separate measurements. |
| Feature values | `float64` vectors with one bool per position. Counts can be integral in meaning with float64 storage. Ranges/units are in the feature spec. Missing features use finite `0.0` and `False` in the assembled record. A measured zero uses `True`. |
| Measurement | `Measurement[T](value, quality)` uses `measured`, `estimated`, `unreliable` or `unavailable`. `None` is paired with `unavailable`. An estimated/unreliable value can be retained for diagnostics and for explicitly allowed fallback behavior. |
| Segmentation state | `ComponentState(status, confidence, version)` uses `SegmentationStatus`. `RELIABLE_DETECTION` is a supported positive observation, `PARTIAL_DETECTION` has partial usable evidence, `UNCERTAIN_DETECTION` is inconclusive, `CONFIRMED_ABSENT` is an inspected empty observation, `UNAVAILABLE` means no usable result was supplied, and `FAILED` is an isolated error or rejected output. `confidence` is optional and bounded to `[0,1]`, a heuristic score. `FAILED` and `UNAVAILABLE` have no confidence. |
| Version identity | `AlgorithmVersion(algorithm, revision, config_version)` identifies the component implementation and reproducible configuration. A component that ran has a version. An omitted component has none. Use a registry or stable configuration digest for `config_version`. Include segmentation method/checkpoint if applicable, feature measurement choices, calibration, and versions of numerical dependencies where these affect results. |

### Serialization and compatibility

- Serialize points and boxes as JSON arrays in the defined order and enum values as strings. Serialize unavailable measurements, confidence or versions as `null` with appropriate state fields. Store finite JSON numbers, not NumPy scalars or NaN/Infinity. Treat masks as separate keyed mask artifacts or bool arrays and preserve their grid. Missing mask keys and zero-area artifacts retain distinct meanings. Record both segmentation and feature diagnostics with explicit observation or dependency reasons.
- Store the raw vector and bool validity as separate fields in canonical order. Persist an extractor/feature-profile version and a normalization fit ID with the indexed vectors. Map the five group slices by `FEATURE_GROUP_SLICES`. Normalize or compare only compatible feature versions. Stage I has no production serializer, gallery schema or automatic provider registry. Pack profile identity and component pins explicitly for persistence. The immutable pin mapping is not a generic dataclass serialization format.
- Keep calibration numeric values in module-local typed configuration. The trunk profile identifies its expected-height estimator and bark representation. The canopy profile identifies the hue scale and averaging convention. The branch profile has separate `visibility_threshold` and `skeleton_length_threshold` fields. The context profile records the exclusion policy and lower ROI provenance. Keep the distance, weights and minimum coverage in a separate versioned ranking profile. Derive or assign `config_version` after these choices are recorded. Missing required settings are unavailable to the dependent measurement. An experimental profile must identify itself explicitly.
- Core contract arrays are read-only by convention after handoff. The assembler owns new values and validity arrays, and passes mask references. Producers must copy before modifying a referenced array. Frozen dataclasses do not freeze NumPy storage.
- Legacy `PreprocessedImage` and `SegmentationResult` constructors retain their generic dimension validation. Call `validate_image` and use `ComponentSegmentation` at shared component boundaries. Existing experiments can still use smaller images and masks through their legacy interfaces.

## Executable result types

- `ComponentSegmentation[T](group, state, result, geometry)` wraps an existing `SegmentationResult` with strict dimensions, owned mask keys and typed optional metadata. Reliable detection must include a nonempty primary component mask (for context, ground or background). Confirmed absence explicitly includes an empty primary mask for the four tree groups. Failed or unavailable components have no masks or geometry.
- `TrunkGeometry` holds independent `Measurement` values for `bbox`, `base`, `upper`, `width`, `observed_height`, `expected_height`, `centerline` and `bark_color`. Mask membership is carried separately as `result.masks["trunk"]`. The centerline is an ordered sequence of image `(x, y)` points. Width is the representative outer-coordinate span in px, and heights are in px. Check each field's quality independently of the overall detection status. A positive measured width is required for X22.
- `ComponentResult[T](segmentation, feature_ids, values, valid, diagnostics)` binds component output to the exact `FEATURE_IDS[FEATURE_GROUP_SLICES[group]]` tuple. The constructor rejects wrong order, repeated/missing IDs, wrong dimensions, wrong dtype and any valid nonfinite value. Unavailable or failed results cannot mark a feature valid. Per-feature reasons can go in `diagnostics`, alongside other feature evidence.
- `run_component(group, rgb, version, operation)` validates the shared input, then calls the explicitly registered operation. Bind optional upstream inputs and versioned algorithm configuration in the supplied callable. An exception raised by the operation records `FAILED`, the version, and the exception class. It leaves that slice invalid without swallowing process-level interrupts. A group/version mismatch after a return is a registration error and raises. There is no implicit algorithm or mock fallback.
- `assemble_feature_groups(results)` accepts any order and also accepts partial input. An omitted group receives `UNAVAILABLE`, no version and an invalid slice. Duplicate groups are rejected. Invalid feature positions are filled with `0.0`, yielding a finite DB-ready raw vector with exactly 38 bool flags in the same order. `FeatureExtractionResult.masks` uses unique keys, `diagnostics` is keyed by group and includes nested `features` diagnostics, and `components` carries state and version per group. The legacy constructor remains usable with its original positional arguments. Normalization is separate.

| Group | Positions | Typed geometry | Owned mask keys |
| --- | --- | --- | --- |
| `trunk` | X0–X8 (9) | `TrunkGeometry` | `trunk` |
| `canopy` | X9–X16 (8) | `CanopyGeometry` | `canopy`, `canopy_roi` |
| `branch` | X17–X19 (3) | `BranchGeometry` | `branch` |
| `root` | X20–X25 (6) | `RootGeometry` | `root`, `root_roi` |
| `context` | X26–X37 (12) | Region coverage and reliability in diagnostics | `ground`, `background`, `lower_roi` |

## Component boundaries and fallback

The planned segmentation entry points consume the canonical image and a typed, module-owned configuration passed explicitly. Return `ComponentSegmentation` before measuring features. Feature calculators consume that observation and only necessary image/ROI/upstream metadata, then package a `ComponentResult`. The tests can directly supply either observation or result. Use `None` for an optional upstream `ComponentSegmentation` that is missing, or inspect its status, available masks and individual geometry quality when supplied.

| Group | Inputs and outputs | Fallback and guards |
| --- | --- | --- |
| Trunk | RGB and trunk config. Return mask, box, base and upper point, representative width in px, observed and expected heights in px, optional centerline `(x,y)` sequence and bark measurements when representation is selected. Provide quality individually and compute X0–X8 according to the registered profile. | Geometry may be partly observable. Keep estimated height separate and versioned. Lack of a trusted height makes X0 invalid. `segment_trunk` keeps its current signature and `hybrid` default. Future glue must explicitly map `TrunkSegmentation` and `TrunkMeasurements` into the new fields and must verify definitions, e.g. older median pixel count vs. canonical X4 width span. No legacy measurement is silently promoted. |
| Canopy | RGB, optional trunk observation, canopy config. Return `canopy_roi`, foliage mask, `CanopyGeometry.roi_quality` and bounding box quality. Compute X9–X16. | Can supply a separately validated trunk-independent ROI. Tag its origin in diagnostics. If ROI cannot be trusted, visibility is invalid and any other measurements require independently trustworthy foliage evidence. Measured empty foliage may give valid X9 = 0. Geometry and color remain unobserved. The contract checks mask containment when the ROI is supplied. |
| Branch | RGB, selected canopy ROI and its reliability, optional trunk and foliage observations plus branch config. Return visible woody `branch` mask and `BranchGeometry.skeleton` with quality, then X17–X19. | Use an independently corroborated canopy ROI if trunk-guided localization was unreliable. Reuse that selected ROI for canopy and branch to preserve the denominator. If no adequate shared ROI exists, leave X17 invalid and mark X18/X19 valid only if an approved independent observation supplies trustworthy branch topology. When no such observation is available, return an invalid slice. A reliable unbranched skeleton may give valid X19 = 0. Branch validates its mask against the ROI supplied as input. |
| Root | RGB, optional trunk observation (base, positive representative width, mask and approved color), root config. Return `root_roi`, root mask, skeleton and bounding box quality, then X20–X25. | A fallback search ROI can be retained as `estimated`; that alone gives no root detection guarantee. Defer ROI/location-dependent measurements when the base or coverage is uncertain. X22 requires a positive `measured` trunk width using the canonical width definition. The assembler enforces this dependency even if the root producer marks X22 valid. Other root dimensions retain their own validity. Mask containment is checked when a root ROI is present. |
| Context | RGB, available trunk/foliage/branch/root observations and their quality, lower ROI/config. Return `ground`, `background`, optional `lower_roi` and X26–X37, with per-region quality and exclusion diagnostics. | Use the known tree-pixel union including root when selecting regions. A reliable explicit empty observation is evidence of absence, while missing or unreliable regions indicate contamination risk. Producer checks region support and marks affected dimensions invalid unless independent evidence covers missing exclusions under the chosen profile. The assembler flags unresolved upstream states; if a context mask overlaps any returned tree-component mask it fails context, removes its masks, and invalidates X26–X37 without discarding other groups. The context masks must be disjoint and ground must lie inside the supplied lower ROI. |

Recommended diagnostic keys for component producers include `roi_source`, `invalid_features` (X ID to reason code), `ground_quality`, `background_quality` and `contamination_risk` where applicable. The same contract accepts outputs from experiments and production under distinct versions. Keep experimental vectors out of a production index unless their profile is explicitly selected and validated.

## P08 orchestrator handoff (TA-04)

The implemented entry points are:

```python
# tree_cbir.segmentation.trunk_component
segment_hybrid_trunk(rgb: RGBImage) -> ComponentSegmentation[TrunkGeometry]
extract_hybrid_trunk(rgb: RGBImage) -> ComponentResult[TrunkGeometry]

# tree_cbir.extractor
extract_features(
    rgb: RGBImage, *, profile: ExtractionProfile,
    registrations: Iterable[ComponentRegistration] = (),
    component_results: Iterable[ComponentResult[object]] = (),
    metadata: ImageMetadata | None = None,
) -> FeatureExtractionResult
```

`segment_hybrid_trunk` returns the typed observation from frozen Hybrid. `extract_hybrid_trunk` runs the same backend once and attaches its X0–X8 feature result. Both use `HYBRID_TRUNK_VERSION`. For an explicit trunk registration, bind an `operation(rgb, inputs)` wrapper that returns `extract_hybrid_trunk(rgb)`. The adapter leaves X0–X3 invalid while expected-height and bark decisions are open. X4–X8 each require supported mask or geometry evidence. An uncertain empty Hybrid result does not establish confirmed absence.

Pass canonical RGB uint8 from P02. When available, pass the matching `PreprocessedImage.metadata` and its `rgb` together. The orchestrator runs on prepared RGB. Ingest and query callers are responsible for using the same P02 preprocessing before calling it.

The returned `FeatureExtractionResult` has `values` (38 raw finite float64 values), `valid` (38 bool flags), component masks, diagnostics, per-group state and an `ExtractionProfile` in `profile`. Unavailable positions have 0.0 with a false flag. Geometry and ROI references are passed between component calls via the typed observation. The assembled output retains component diagnostics and masks under the existing contract. Direct legacy construction or direct assembly can still return a result with `profile=None`.

### Registration and execution

A `ComponentRegistration(group, version, kind, operation)` names one group, its exact `AlgorithmVersion`, the declared `ExtractionProfileKind` and a callable `operation(rgb, inputs: ComponentInputs) -> ComponentResult`. Bind module configuration in the callable. A component may return a typed `FAILED` or `UNAVAILABLE` outcome with its pinned version. The orchestrator accepts a registration or a precomputed fixture result per group. Duplicates are configuration errors. Omitted groups stay `UNAVAILABLE`. Registrations and precomputed results can arrive in any order. Each callable executes at most once. Actual orchestration runs **Trunk → Canopy → Branch → Root → Context → Feature Assembler**. Root consumes trunk, so the preceding branch step adds no root dependency.

| Call order and output | Upstream observations in `ComponentInputs` | Consumer behavior |
| --- | --- | --- |
| Trunk · X0–X8 | None | Use the typed TA-03 output when explicitly bound under a compatible profile. |
| Canopy · X9–X16 | Trunk | Receives mask, geometry and measurement quality. A producer can supply an independently corroborated ROI when trunk is missing or uncertain. Use the canopy ROI and report its provenance as `roi_source` in observation diagnostics. |
| Branch · X17–X19 | Trunk, canopy | Use the selected `inputs.canopy_roi` and inspect `inputs.canopy_roi_quality`. Return the exact mask used as `BranchGeometry.canopy_roi_used`. |
| Root · X20–X25 | Trunk | Read base, width, mask, bark metadata and qualities separately. Mark estimated fallback ROI as estimated. |
| Context · X26–X37 | Trunk, canopy, branch, root | Use their mask union, statuses and geometry to choose exclusions. Own the lower ROI with its provenance. |

`ComponentInputs.metadata` is available to all registrations. An omitted dependency is `None`. A failed or explicitly unavailable dependency carries its state and diagnostics. Inconclusive observations can still contain a candidate mask or geometry. Confirmed absence has an explicit inspected empty mask. View input observations and their NumPy arrays as read-only.

### Validity and failure isolation

- Shared constructors check mask grids, owned keys, containment, ordered feature IDs, result shape, dtypes and finite valid values. The orchestrator revalidates returned snapshots. Operation errors and incompatible outputs are scoped to the reported component. Dependent callbacks still run with the available observations. Exceptions reported by the shared runner expose the exception class. Invalid values are zero-filled during assembly. For empty unknown masks, the corresponding visibility stays invalid. Confirmed absence can retain an explicitly measured valid zero visibility when its prerequisites hold.
- X9 needs a nonempty measured canopy ROI. X17 also needs the branch declaration of the same ROI by pixel equality. A branch mask outside its declared ROI fails the branch component. If the ROI is missing, unreliable, or mismatched, set X17 invalid. Only explicitly corroborated independent topology can retain X18/X19 in this case. Set `BranchGeometry.independent_topology=True` only when the producer has that evidence, with a nonempty measured skeleton contained in its branch mask. The orchestrator marks the branch observation partial then, preserving unresolved exclusion risk. Canopy output remains independent.
- X20 requires a measured nonempty root ROI, measured trunk base and positive canonical measured width. X24 requires a measured base as well as the producer's anchor evidence. The shared assembler invalidates X22 without a positive measured trunk width. Visible root measurements with independent support can remain valid.
- Context requires a nonempty region mask per feature block. With unresolved tree exclusions, the producer may declare independent coverage using feature diagnostics such as `{"independent_exclusions": {"ground": ("trunk", "root")}}`. Each declaration covers only the named region and groups. If any unresolved group lacks such coverage, X26–X31 or X32–X37 for the affected region are invalid. Report the evidence and its provenance in diagnostics. A context mask overlapping any returned tree mask fails the context component and leaves tree groups intact.

### Profile compatibility

Create `ExtractionProfile(name, revision, kind, component_versions)` with expected versions for each allowed group. The pins are copied to a read-only mapping. Any registered kind or version mismatch, missing pin, or returned group/version mismatch fails that component. Precomputed results are accepted only in fixture mode. The identity `result.profile.identity` includes a fixture or production prefix and a SHA-256 digest of the name, revision, kind and sorted version pins. Runtime missingness does not change profile identity. Persist full profile identity alongside feature validity and fit provenance when production persistence is wired. TA-04 ships the interface and fixture coverage. B/C readiness, a production registration set and an approved production profile are pending.

### Synthetic fixture example

This example can run inside a pytest test using the repository's `synthetic_tree_factory` fixture. It demonstrates the injected trunk observation reaching a canopy callback.

```python
import numpy as np

from tree_cbir.component_contracts import ComponentResult
from tree_cbir.config import CANOPY, FEATURE_IDS, TRUNK, FeatureGroup
from tree_cbir.extractor import ComponentRegistration, extract_features
from tree_cbir.models import ExtractionProfile, ExtractionProfileKind


def test_component_wiring(synthetic_tree_factory):
    scene = synthetic_tree_factory()
    assert scene.trunk is not None
    kind = ExtractionProfileKind.FIXTURE
    trunk_version = scene.trunk.state.version
    canopy_version = scene.canopy.state.version
    profile = ExtractionProfile(
        "wiring-example", "1", kind,
        {FeatureGroup.TRUNK: trunk_version, FeatureGroup.CANOPY: canopy_version},
    )
    trunk = ComponentResult(
        scene.trunk, FEATURE_IDS[TRUNK], np.zeros(9), np.zeros(9, dtype=bool)
    )

    def canopy(rgb, inputs):
        assert rgb is scene.rgb
        assert inputs.trunk.geometry is scene.trunk.geometry
        masks = scene.canopy.result.masks
        values = np.zeros(8)
        valid = np.zeros(8, dtype=bool)
        values[0] = masks["canopy"].sum() / masks["canopy_roi"].sum()
        valid[0] = True
        return ComponentResult(scene.canopy, FEATURE_IDS[CANOPY], values, valid)

    result = extract_features(
        scene.rgb,
        profile=profile,
        registrations=(ComponentRegistration(FeatureGroup.CANOPY, canopy_version, kind, canopy),),
        component_results=(trunk,),
    )
    assert result.profile.identity.startswith("fixture:")
    assert result.valid[9] and result.valid.sum() == 1
```

Run from the repository root using the project Python environment.

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests/unit/test_extractor.py tests/unit/test_component_contracts.py
.\.venv\Scripts\python.exe -m pytest -q tests/unit/test_trunk_features.py tests/unit/test_trunk_component.py
```

For M1, B supplies evidence for canopy ROI provenance, branch ROI agreement and topology fallback. C supplies evidence for root width/base handling and context exclusions or independent coverage. Include actual component versions, fixtures, failure cases and test commands. TASK-A's synthetic orchestrator checks are ready. Whole-team M1 and production wiring in TA-05 require the provider evidence and contract review.

## Isolated development and verification

Run from the repository root with the project venv. This command collects only synthetic contract tests. It needs the installed Python dependencies and no dataset or `DATABASE_URL`.

```powershell
.\.venv\Scripts\python.exe -m pytest -v tests/unit/test_component_contracts.py
```

`tests/conftest.py` exposes the pytest fixture `synthetic_tree_factory`. Request it by name in a test and call it for fresh, deterministic arrays. `trunk_case` accepts `complete`, `missing`, `uncertain_base`, or `unreliable_width`. `foliage_case` accepts `leafy`, `leafless` (confirmed empty), or `unknown` (uncertain empty). Set `incomplete_tree=True` to produce a context fixture with incomplete exclusion; the fixture's `tree_mask` retains the full reference union for assertions. The scene includes a synthetic branch skeleton and exposed roots with a root skeleton. Its explicitly test-only version is `synthetic-contract-fixture`, revision `1`, config `test-only`. The production package imports no test fixture. These are deterministic contract inputs and carry no real-image accuracy evidence.

Full regression uses the existing complete test suite with the local database configured as described in the [local 03/08 evidence](../outputs/evaluation/team_preparation_03/validation.md). Some pre-existing tests exercise curated dataset files, independently of the synthetic suite. The local evidence directory is ignored by Git.
