# Guide

For the redesigned application, start with [the spatial-gradient gallery workflow](#spatial-gradient-gallery). The initial workflow below is retained for legacy baseline work.

Start with [AGENTS.md](AGENTS.md) and the [task index](docs/tasks/README.md). Use the [sync and claim workflow](docs/team_workflow.md#sync-develop-and-work-on-a-claim) to obtain the reviewed `develop` baseline and verify its SHA. The [handoff checklist](docs/team_preparation/handoff_checklist.md) distinguishes publication, external artifacts and local-only files.

## Python environment

The verified configuration is **CPython 3.14.3, Windows x64**. Reuse a working compatible venv or create one in the new checkout. Use `py -3.14` if the Windows launcher lists that installation, or the `python` command that reports 3.14.3. On other hosts use the corresponding venv executable and validate wheel availability and test results there. The Windows constraint file is a verified reference for this environment, not a certification of other platforms.

```powershell
python --version
python -m venv .venv
./.venv/Scripts/python.exe -m pip install --only-binary=:all: -r requirements-dev.txt -c constraints-win-py314.txt "setuptools==84.2.1"
./.venv/Scripts/python.exe -m pip install --no-deps --no-build-isolation -e .
./.venv/Scripts/python.exe -m pip check
./.venv/Scripts/python.exe -m pytest -v tests/unit/test_component_contracts.py
```

`requirements.txt` contains runtime libraries for Pillow preprocessing, NumPy contracts, OpenCV/scikit-image trunk analysis, scikit-learn and pandas experimentation/smoke checks, psycopg/pgvector and Streamlit. `requirements-dev.txt` adds pytest and Ruff. The isolated V3 experiment uses these numerical libraries. Its trained model is external to this repository and is unnecessary for the synthetic compatibility tests.

For offline Windows setup, obtain `WHEELS-WIN` from the approved internal store, restore it with the [artifact command](docs/dataset_setup.md#restoring-named-archives), and add `--no-index --find-links wheelhouse` to the first pip install above. Do not copy an existing venv from another machine.

## Stage I compatibility tests

Run these from the repository root after the Python setup. The synthetic suites need neither the image dataset nor PostgreSQL. The [module contract](docs/module_contract.md#synthetic-fixture-example) includes a registration example that uses `synthetic_tree_factory`.

```powershell
./.venv/Scripts/python.exe -m pytest -q tests/unit/test_component_contracts.py tests/unit/test_extractor.py tests/unit/test_trunk_features.py tests/unit/test_trunk_component.py tests/unit/test_trunk_v3.py
```

For a clean-checkout unit regression, record the two private-artifact cases as blocked when their prerequisites are absent. The split case also requires custodian authorization. Do not restore the sealed holdout for fixture work.

```powershell
./.venv/Scripts/python.exe -m pytest -q tests/unit --deselect=tests/unit/test_trunk_annotations_and_splits.py::test_annotation_rasterization_and_dimensions --deselect=tests/unit/test_trunk_annotations_and_splits.py::test_curated_dataset_splits_disjoint_and_complete
./.venv/Scripts/python.exe -m ruff check src/tree_cbir/extractor.py src/tree_cbir/component_contracts.py src/tree_cbir/models.py tests/unit/test_extractor.py
./.venv/Scripts/python.exe -m ruff format --check src/tree_cbir/extractor.py src/tree_cbir/component_contracts.py src/tree_cbir/models.py tests/unit/test_extractor.py
```

## Private evidence and integration

For data-dependent work, follow the [dataset and artifact setup](docs/dataset_setup.md). For integration, use a [local isolated PostgreSQL database](docs/database.md#local-isolated-database), then the [test tiers](docs/testing.md#test-tiers-and-commands). The [quickstart](docs/agent_quickstart.md) has copy-ready agent prompts.
## Spatial-gradient gallery

For a clean checkout of the frozen release, use the [standalone setup and demo](docs/academic-release.md). The commands below refer to the original multi-worktree experiment layout.

Configure `DATABASE_URL` for an isolated PostgreSQL/pgvector service. In a redesign worktree, set `PYTHONPATH=src` and use your existing Python environment. The paths below assume the authorized dataset is mounted at the parent workspace's `data/standardized` and this checkout lives in `outputs/redesign-worktree`.

```powershell
python scripts/build_redesign_gallery.py outputs/preprocessing/standardization/standardization_manifest.csv ../../data/standardized ../redesign/ingestion-new-run.json --gallery spatial-gradient-corpus-v1 --exclude 103.jpg 113.jpg
$env:TREE_CBIR_STRUCTURE_GALLERY = 'spatial-gradient-corpus-v1'
python -m streamlit run app.py --server.address 127.0.0.1
```

Upload an image outside the selected gallery, for example the held-out functional query 103.jpg. The interface shows results, per-cell distances and a downloadable trace. To replay ingestion, keep the same gallery ID and data and choose a fresh evidence filename. Baseline mode remains available with its original configuration when `TREE_CBIR_STRUCTURE_GALLERY` is unset.
