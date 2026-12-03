# TASK-C progress

[Task entry point](../TASK-C.md#agent-entry-point) · [Resume procedure](../../team_workflow.md#resume-after-interruption) · [Acceptance criteria](../../acceptance_criteria.md)

| Field | Current record |
| --- | --- |
| Task ID | TASK-C |
| Ownership status | Workspace user identified TASK-C as their package. Shared task index still records UNASSIGNED; no named ownership or project-owner approval entry was added. |
| Current branch | `feature/root-context`, tracking `origin/feature/root-context`, based on merged `develop` `23a9e3c`. This continuation started at published head `424252e` on 2026-12-03. [Branch](https://github.com/phanmanhcuongdev/tree-cbir/tree/feature/root-context). |
| Last completed subtask | TC-01–TC-04 plus independent preparation TC-05-P/TC-06-P/TC-07-P: annotation/relevance guide proposals, offline mask scorer, frozen protocol validation/runner, ranking serialization and configurable backend/UI port. All executable evidence is synthetic/test-double only; TC-05–TC-07 stay open. |
| Next incomplete subtask | Obtain verified DATA-STD/RAW, approved development split and independent references; review the proposed guide/ranking settings with the owner, then run TC-05 development verification. A/B review the documented backend port and later supply accepted M2/M3; use the prepared UI/CLI to integrate and evaluate. |
| Completed acceptance criteria | Stage I fixture checkpoints TC-01 to TC-04. Real-image and integrated acceptance remain open. |
| Pending or failed criteria | Real-image AC-X20 to AC-X37, AC-Q-ROOT, AC-Q-CONTEXT, AC-P06/P07/P10/P11 and C's P12 evidence. |
| Latest test results | Integrated unit regression: 234 passed, 0 failed/skipped, 2 artifact-dependent A cases deselected/BLOCKED, 86.02 s. Focused preparation tests: 31 passed, 18.57 s. Scoped Ruff lint/format on 8 changed Python files, `pip check`, whitespace check and 5 expected-result CLI smoke checks: PASS. |
| Evidence paths | [Independent preparation guide](../TASK-C.md#independent-preparation-annotation-and-evaluation-guide), [execution log](../../logs/TASK-C.md). New evidence: outputs/evaluation/task_c_independent_2026-12-03/ (unit_regression.xml, final_focused.xml, smoke_results.json, draft protocol/config files and fixture_comparisons.json). Earlier task_c_resume_2026-12-03/ evidence is preserved. |
| Latest checkpoint commit | Independent-preparation code checkpoint `f5fe2549a4ba37b14a82a9d2880436e59142467f` (TC-05-P/TC-06-P/TC-07-P). Subsequent documentation commits keep this field pinned to code. Earlier Stage I checkpoint `4ea65f4` and all patch recovery files remain preserved. |
| Outstanding integration dependencies | A's shared M1 contract is present and C's fixture callbacks are verified. B's accepted canopy/branch providers and M3 normalization/candidate reads are absent; A's accepted M2 production registry is pending. Whole-team M1/M2/M3/M4 remain open. |
| Pending owner decisions | A14 root counting, A18/A19 root/context labels and exclusions, A22/A23 ranking profile and A24 relevance/quality gates as applicable. [Decision register](../../team_preparation/specification_decisions.md) |
| Known blockers | The former local `500 Ảnh` folder had 449 files and 0 hashes matching the accepted P02 source/output manifest. At the user's explicit request, that folder was moved to the Windows Recycle Bin and is no longer in the workspace. Verified DATA-STD/RAW is still unavailable. References/split, accepted M2/M3 and ranking/quality approvals remain unavailable. Shared assignment record is still unsynchronized. |

Update this record after each meaningful subtask. Put exact test commands/results, code and artifact IDs, experiment rounds and relevant decisions in `docs/logs/TASK-C.md` once substantive task work starts.
