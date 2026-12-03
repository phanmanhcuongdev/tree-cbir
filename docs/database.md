# Proposed database design (P09)

PostgreSQL 17 with pgvector will store image metadata and local file references, raw/normalized 38-vectors, validity masks, five component vectors (9, 8, 3, 6, 12), and Min–Max parameter provenance. Retrieval will use exact nearest-neighbor ranking and weighted group distances. Production schema is deliberately deferred to P09; P01 only initializes the extension.

## Local isolated database

Run a local Docker Engine and Docker Compose plugin with Linux containers. Pull the digest pinned in `compose.yaml`. Verified versions are PostgreSQL **17.12** and pgvector **0.8.7**. This setup initializes the `vector` extension on a new project volume through `sql/01_init.sql`. It sets up the development service and P01 smoke schema, with production migrations still assigned to P09.

For a fresh checkout only, copy `.env.example` to `.env`. Set a unique local `POSTGRES_PASSWORD`; `POSTGRES_USER` and `POSTGRES_DB` select the local DB identity, while `POSTGRES_PORT` is the host port. Choose a free port and a distinct Compose project name for each checkout. Keep the bind on `127.0.0.1` as defined by Compose. Example with an unused project name `tree-cbir-dev`:

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
# Edit the new local .env before continuing.
docker compose -p tree-cbir-dev config --quiet
docker compose -p tree-cbir-dev up -d --wait postgres
docker compose -p tree-cbir-dev ps postgres
```

Confirm `healthy` and the expected localhost port. Use the process-local `DATABASE_URL` wrapper documented under [PostgreSQL and full regression](testing.md#postgresql-and-full-regression) with `tests/integration/test_database.py` appended after `-v`. The check connects to your DB, creates a temporary vector table and tests exact operator behavior. A skipped DB test is a blocked integration check. Use `docker compose -p tree-cbir-dev stop postgres` to stop your service while retaining its volume. A reused volume does not run initialization SQL again automatically. Avoid pointing at the owner's database or reusing another checkout's project/port.

## Gallery migrations and persistence

The P09 adapter applies numbered, checksummed SQL files from `sql/migrations/` through `tree_cbir.database.apply_migrations`. An applied migration is immutable: changing its contents is an error; add a new numbered migration instead. The initial gallery migration keeps the extraction profile and component versions, manifest content hash and image count, manifest-to-image membership, source and standardized SHA-256 values, raw and normalized `vector(38)` values, per-position validity, component-group slices, component states, diagnostics and valid-only normalization-fit provenance.

`tree_cbir.services.dataset.prepare_gallery_batch` accepts a caller-supplied extraction function and **gallery-only** records. It verifies profile identity, rejects duplicate IDs, fits normalization only from the batch's valid observations and applies that frozen fit to each record. `persist_gallery_batch` writes the profile, manifest, hashes, fit and observations in one transaction. Replaying the same batch is idempotent. A changed fit or changed manifest record is rejected; publish a new manifest revision rather than mutating the old gallery. `normalize_query` reuses a stored fit and rejects a different feature profile.

The batch service does not discover or download images and does not infer a production profile from fixtures. Synthetic 38-position observations may verify math and persistence behavior; complete corpus ingestion still requires the authorized manifest, accepted extractor and reviewed dataset evidence. Apply migrations and run the integration tests only against the isolated local PostgreSQL service above. If `DATABASE_URL` is absent or the database cannot be reached, record the PostgreSQL gate as blocked, not passed.
