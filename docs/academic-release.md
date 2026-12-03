# Tree-CBIR academic release

Development froze on 04/12/2026. The release uses the 108-dimensional spatial-gradient method described in the submitted Báo cáo 2. The original X0–X37 implementation from Báo cáo 1 remains available for comparison.

## Clone, install and restore the images

Use the documented [CPython 3.14.3 Windows environment](../GUIDE.md#python-environment). Run these commands in PowerShell from the checkout root.

```powershell
git clone --branch v1.0.0-academic-final https://github.com/phanmanhcuongdev/tree-cbir.git
Set-Location tree-cbir
python -m venv .venv
./.venv/Scripts/python.exe -m pip install --only-binary=:all: -r requirements-dev.txt -c constraints-win-py314.txt "setuptools==84.2.1"
./.venv/Scripts/python.exe -m pip install --no-deps --no-build-isolation -e .
./.venv/Scripts/python.exe -m pip check
./.venv/Scripts/python.exe scripts/restore_handoff_artifact.py DATA-STD ../handoff-artifacts/data-std-507.zip
./.venv/Scripts/python.exe scripts/verify_dataset.py
```

Obtain `data-std-507.zip` from the project owner or team storage. [Dataset setup](dataset_setup.md) gives the official Drive source and the inventory, checksums and restoration paths for the standardized corpus and historical artifacts. The tracked manifest verifies 507 RGB JPEGs at 768 × 1024 px. Restricted images, evaluation labels, reports and derived experiment artifacts are distributed by the group separately.

## Start PostgreSQL and publish the 108-feature gallery

Copy `.env.example` in a new checkout, set a local password and select a free loopback port. Keep `.env` private. The Compose service is pinned to PostgreSQL 17 with pgvector. Use a dedicated Compose project for the demo.

```powershell
Copy-Item .env.example .env
# Set the local password and free port in .env before starting.
docker compose -p tree-cbir-academic up -d --wait postgres
$cfg = Get-Content .env -Raw | ConvertFrom-StringData
$dbUser = [Uri]::EscapeDataString($cfg.POSTGRES_USER)
$dbSecret = [Uri]::EscapeDataString($cfg.POSTGRES_PASSWORD)
$dbName = [Uri]::EscapeDataString($cfg.POSTGRES_DB)
$env:DATABASE_URL = "postgresql://${dbUser}:${dbSecret}@127.0.0.1:$($cfg.POSTGRES_PORT)/${dbName}"
$env:PYTHONPATH = (Resolve-Path src).Path
New-Item -ItemType Directory -Force outputs/evaluation/academic | Out-Null
./.venv/Scripts/python.exe scripts/build_redesign_gallery.py outputs/preprocessing/standardization/standardization_manifest.csv data/standardized outputs/evaluation/academic/ingestion.json --gallery spatial-gradient-corpus-v1 --exclude 103.jpg 113.jpg
```

The builder verifies the image hashes, migrates `tree_cbir_redesign`, writes the snapshot transactionally and checks readback. Replay uses the same gallery ID and a fresh evidence filename. The demo indexes 505 images and holds back `103.jpg` and `113.jpg` from the gallery. The [38-feature schema and baseline](database.md) remain separate.

## Demo and verification

```powershell
$env:TREE_CBIR_STRUCTURE_GALLERY = 'spatial-gradient-corpus-v1'
./.venv/Scripts/python.exe -m streamlit run app.py --server.address 127.0.0.1 --server.port 8518
```

Open [localhost:8518](http://127.0.0.1:8518) and upload `data/standardized/103.jpg`. The expected top five are `105.jpg`, `334.jpg`, `89.jpg`, `115.jpg` and `240.jpg`. The technical view shows gradients, per-cell histograms, all 108 values and how the cell distances explain the ranking. The [manual verification guide](manual-acceptance.md) provides expected values and failure cases. Its workspace paths describe the original development machine.

With the same demo PostgreSQL connection, run the independent retrieval comparison and Streamlit checks. Choose a fresh output directory.

```powershell
./.venv/Scripts/python.exe scripts/redesign_evidence.py spatial-gradient-corpus-v1 outputs/evaluation/academic/demo data/standardized/103.jpg data/standardized/113.jpg
```

For the unit and PostgreSQL tests, point `DATABASE_URL` to a separate disposable database with pgvector. See [testing](testing.md) for broader regression and artifact requirements.

```powershell
./.venv/Scripts/python.exe -m pytest -q tests/unit/test_structure_descriptor.py tests/integration/test_redesign_gallery.py
```

The [algorithm explanation](algorithm-explanation.md) describes the 4 × 3 grid, eight unsigned orientation bins and edge energy per cell, and 80/20 distance. The [design evolution record](design-evolution.md) explains the comparison to 38D. Reproducing the frozen evaluation with `scripts/redesign_benchmark.py` requires the group’s separately stored split, labels and legacy raw observations.

## Scope and limits

The system returned five results for 12/12 assessment queries. P@5 = 0.400 and R@5 = 0.223 measure dominant-shape agreement on 51 reference images from one judging pass. The 507 candidates meet technical checks. Whether at least 500 meet every academic image criterion remains unverified. Background, viewpoint, clipping and near duplicates may affect results. Both demo queries belong to the wider corpus. Performance on outside-corpus images remains unverified.
