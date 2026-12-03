# TASK-C progress

[Task entry point](../TASK-C.md#agent-entry-point) · [Resume procedure](../../team_workflow.md#resume-after-interruption) · [Acceptance criteria](../../acceptance_criteria.md)

| Field | Current record |
| --- | --- |
| Task ID | TASK-C |
| Ownership status | Workspace user identified TASK-C as their package. Shared task index still records UNASSIGNED; no named ownership or project-owner approval entry was added. |
| Current branch | Published `feature/root-context`, tracking `origin/feature/root-context`, based on merged `develop` `23a9e3c`. User-authorized Stage I push succeeded and remote head `4b8e1d9` was verified on 2026-12-03; later documentation commits preserve the code checkpoint below. [Branch](https://github.com/phanmanhcuongdev/tree-cbir/tree/feature/root-context). |
| Last completed subtask | TC-01 through TC-04 have synthetic evidence. Added C's M1 callbacks, integration with A's orchestrator/Hybrid, query adapter, JSON trace and batch-evaluation preparation. These do not close Stage II. |
| Next incomplete subtask | TC-05: obtain checksum-matching DATA-STD/RAW, an approved development split and independent root/context references; then consume accepted B masks and evaluate the frozen candidate with A's trunk. |
| Completed acceptance criteria | Stage I fixture checkpoints TC-01 to TC-04. Real-image and integrated acceptance remain open. |
| Pending or failed criteria | Real-image AC-X20 to AC-X37, AC-Q-ROOT, AC-Q-CONTEXT, AC-P06/P07/P10/P11 and C's P12 evidence. |
| Latest test results | Integrated unit regression: 220 passed, 0 failed/skipped, 2 artifact-dependent cases deselected/BLOCKED, 93.06 s. Scoped Ruff lint/format: PASS on 19 Python files. `pip check` and `git diff --check`: PASS. |
| Evidence paths | [Task log and M1 handoff](../../logs/TASK-C.md#2026-12-03--develop-sync-and-c-m1-consumer-handoff), outputs/evaluation/task_c_resume_2026-12-03/: unit_regression.xml, fixture_comparisons.json, component_versions.json, local_dataset_hash_audit.json and checkpoint/. |
| Latest checkpoint commit | Code checkpoint `4ea65f4a523985a5fb7bf3f2e86d3e7ff6ca9547`: component commit `8fbe25f`, retrieval/evaluation commit `6e148f6`, UI commit `4ea65f4`. Subsequent documentation commits keep this field pinned to the code checkpoint. Earlier patch recovery files remain under outputs/evaluation/task_c_resume_2026-12-03/checkpoint/. |
| Outstanding integration dependencies | A's shared M1 contract is present and C's fixture callbacks are verified. B's accepted canopy/branch providers and M3 normalization/candidate reads are absent; A's accepted M2 production registry is pending. Whole-team M1/M2/M3/M4 remain open. |
| Pending owner decisions | A14 root counting, A18/A19 root/context labels and exclusions, A22/A23 ranking profile and A24 relevance/quality gates as applicable. [Decision register](../../team_preparation/specification_decisions.md) |
| Known blockers | The former local `500 Ảnh` folder had 449 files and 0 hashes matching the accepted P02 source/output manifest. At the user's explicit request, that folder was moved to the Windows Recycle Bin and is no longer in the workspace. Verified DATA-STD/RAW is still unavailable. References/split, accepted M2/M3 and ranking/quality approvals remain unavailable. Shared assignment record is still unsynchronized. |

Update this record after each meaningful subtask. Put exact test commands/results, code and artifact IDs, experiment rounds and relevant decisions in `docs/logs/TASK-C.md` once substantive task work starts.
