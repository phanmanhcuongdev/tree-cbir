# TASK-C progress

[Task entry point](../TASK-C.md#agent-entry-point) · [Resume procedure](../../team_workflow.md#resume-after-interruption) · [Acceptance criteria](../../acceptance_criteria.md)

| Field | Current record |
| --- | --- |
| Task ID | TASK-C |
| Ownership status | Workspace user identified TASK-C as their package. Shared task index still records UNASSIGNED; no named ownership or project-owner approval entry was added. |
| Current branch | `feature/root-context`, tracking `origin/feature/root-context`, based on merged `develop` `23a9e3c`. This continuation started at published head `424252e` on 2026-12-03. [Branch](https://github.com/phanmanhcuongdev/tree-cbir/tree/feature/root-context). |
| Last completed subtask | TC-01–TC-04 and independent preparation TC-05-P/TC-06-P/TC-07-P. Verified/restored all 507 DATA-STD images on 2026-12-03. A frozen runtime-only diagnostic completed on 6 historically seen calibration photos, without quality labels or tuning. TC-05–TC-07 stay open. |
| Next incomplete subtask | DATA-STD is available. Obtain/prepare independently authored root/ground/background references and an approved development/evaluation protocol; review proposed guide/ranking settings, then conduct TC-05 quality verification. A/B review the documented port and later supply accepted M2/M3 for integration/evaluation. |
| Completed acceptance criteria | Stage I fixture checkpoints TC-01 to TC-04 and technical verification of the restored DATA-STD prerequisite (507 matching hashes, JPEG RGB 768x1024). Six real-image runtime cases completed; no root/context quality or integrated acceptance follows from that. |
| Pending or failed criteria | Real-image AC-X20 to AC-X37, AC-Q-ROOT, AC-Q-CONTEXT, AC-P06/P07/P10/P11 and C's P12 evidence. |
| Latest test results | Follow-up audit on the unchanged published code: 117 C/component/orchestrator tests passed, 0 failed/skipped, 25.69 s; Ruff lint/format passed on all 20 C Python files. Prior integrated regression remains 234 passed, 2 artifact-dependent A cases deselected/BLOCKED, 86.02 s. No code changes since that regression. |
| Evidence paths | [Independent preparation guide](../TASK-C.md#independent-preparation-annotation-and-evaluation-guide), [execution log](../../logs/TASK-C.md). New dataset/runtime evidence: outputs/evaluation/task_c_dataset_2026-12-03/ (incoming_audit.json, restoration.json, verify_dataset.log, seen_runtime/freeze.json and summary.json). Earlier recheck/independent/resume evidence is preserved. |
| Latest checkpoint commit | Independent-preparation code checkpoint `f5fe2549a4ba37b14a82a9d2880436e59142467f` (TC-05-P/TC-06-P/TC-07-P). Subsequent documentation commits keep this field pinned to code. Earlier Stage I checkpoint `4ea65f4` and all patch recovery files remain preserved. |
| Outstanding integration dependencies | A's shared M1 contract is present and C's fixture callbacks are verified. B's accepted canopy/branch providers and M3 normalization/candidate reads are absent; A's accepted M2 production registry is pending. Whole-team M1/M2/M3/M4 remain open. |
| Pending owner decisions | A14 root counting, A18/A19 root/context labels and exclusions, A22/A23 ranking profile and A24 relevance/quality gates as applicable. [Decision register](../../team_preparation/specification_decisions.md) |
| Known blockers | DATA-STD blocker resolved: the new incoming `ảnh/standardized` folder matches all 507 accepted output hashes and was copied intact into ignored `data/standardized/`. Raw originals were not supplied or regenerated. Qualified root/context references, approved split/protocol, accepted M2/M3 and applicable owner decisions remain unavailable. Runtime root candidates yielded 2 PARTIAL/4 UNCERTAIN states; X20–X37 remained invalid on all six diagnostic cases. Shared assignment record remains unsynchronized. |

Update this record after each meaningful subtask. Put exact test commands/results, code and artifact IDs, experiment rounds and relevant decisions in `docs/logs/TASK-C.md` once substantive task work starts.
