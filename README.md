# tree-cbir

**DEVELOPMENT FROZEN · 04/12/2026.** This academic release implements the 108-feature method described in the submitted Báo cáo 2. The original 38-feature design from Báo cáo 1 remains available for comparison. Start with the [frozen release and demo guide](docs/academic-release.md).

Local multimedia database course project for storing and retrieving mature woody-tree images. The owner-authorized redesign uses 108 spatial-gradient features, a separate PostgreSQL gallery and exact ranked search in Streamlit. See the [redesign workflow](GUIDE.md#spatial-gradient-gallery), [descriptor specification](docs/feature_spec.md#spatial-gradient-108-v1) and [design decisions and measured limits](docs/design-evolution.md).

## Historical X0–X37 baseline

The 38 handcrafted features, legacy Streamlit path and gallery remain available for comparison. P01/P02 and TASK-A Stage I were accepted in their recorded scopes. See the [current implementation status](docs/status.md).

**Start here:** Read [AGENTS.md](AGENTS.md), check availability in the [task index](docs/tasks/README.md), and follow the [claim and branch workflow](docs/team_workflow.md#claim-and-branch-workflow) for one package.

| Package | What it covers | Resume from |
| --- | --- | --- |
| [TASK-A](docs/tasks/TASK-A.md#agent-entry-point) | Trunk, extraction and integration | [A progress](docs/tasks/progress/TASK-A.md) |
| [TASK-B](docs/tasks/TASK-B.md#agent-entry-point) | Canopy, branches, normalization and database | [B progress](docs/tasks/progress/TASK-B.md) |
| [TASK-C](docs/tasks/TASK-C.md#agent-entry-point) | Roots, context, retrieval and UI | [C progress](docs/tasks/progress/TASK-C.md) |

[Agent prompts and local setup](docs/agent_quickstart.md) · [Implementation status](docs/status.md) · [Authoritative references](AGENTS.md#authoritative-references) · [Testing](docs/testing.md) · [Acceptance](docs/acceptance_criteria.md)

[Install from a clean checkout](GUIDE.md#python-environment) · [Dataset and artifact setup](docs/dataset_setup.md) · [Publication checklist](docs/team_preparation/handoff_checklist.md)

Use the [official module contract](docs/module_contract.md#p08-orchestrator-handoff-ta-04) to register components and try the fixture example. Run the [compatibility tests](GUIDE.md#stage-i-compatibility-tests) from a clean checkout. Restore authorized external artifacts for the corresponding task or integration gate.

## Dataset Download and Setup

1. Sign in to Google Drive with your authorized team account and download the JPEGs from [500 Ảnh](https://drive.google.com/drive/folders/1GcqBCnZpZZ9-VF6Kf1MTsOCyAioII_4h?usp=drive_link), the official source. Extract the download into a temporary folder and keep both copies of `475.jpg` separate until you check their hashes.
2. Follow the [dataset setup guide](docs/dataset_setup.md#obtain-the-authorized-files) to match source SHA-256 values, place the 507 accepted originals directly under `data/processed/`, and generate `data/standardized/`. Alternatively, restore the verified `DATA-STD` archive from the project owner.
3. From the repository root run `./.venv/Scripts/python.exe scripts/verify_dataset.py`. Expect 507 JPEG RGB images at 768 × 1024 px. Keep all downloaded and generated images outside Git.
