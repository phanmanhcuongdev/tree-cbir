# TASK-C progress

[Task entry point](../TASK-C.md#agent-entry-point) · [Resume procedure](../../team_workflow.md#resume-after-interruption) · [Acceptance criteria](../../acceptance_criteria.md)

| Field | Current record |
| --- | --- |
| Task ID | TASK-C |
| Ownership status | Workspace user identified TASK-C as their package. Shared task index still records UNASSIGNED; no named ownership or project-owner approval entry was added. |
| Current branch | `feature/root-context`, tracking `origin/feature/root-context`, based on merged `develop` `23a9e3c`. This continuation started at published head `424252e` on 2026-12-03. [Branch](https://github.com/phanmanhcuongdev/tree-cbir/tree/feature/root-context). |
| Last completed subtask | TC-05 now has a working local human-reference polygon editor, revisioned exports and reviewed-reference/frozen-prediction binder. DATA-STD and the 6-case seen runtime baseline are preserved. Tool/browser tests pass; actual image references and TC-05 quality acceptance are not complete. TC-06/TC-07 integration remains open. |
| Next incomplete subtask | Open http://127.0.0.1:8766 on this machine and have group annotators label/review the 6 selected source images. Bind reviewed exports to the frozen runtime outputs with the documented CLI, record protocol decisions, then run TC-05 quality scoring and a bounded development comparison. A/B still supply accepted M2/M3 later. |
| Completed acceptance criteria | Stage I fixture checkpoints TC-01 to TC-04 and technical verification of the restored DATA-STD prerequisite (507 matching hashes, JPEG RGB 768x1024). Six real-image runtime cases completed; no root/context quality or integrated acceptance follows from that. |
| Pending or failed criteria | Real-image AC-X20 to AC-X37, AC-Q-ROOT, AC-Q-CONTEXT, AC-P06/P07/P10/P11 and C's P12 evidence. |
| Latest test results | Full available unit regression: 245 passed, 0 failed/skipped, 2 private A cases deselected/BLOCKED, 47.44 s. Focused annotation/evaluation/retrieval: 31 passed, 6.25 s. Chrome headless synthetic editor workflow: PASS (draw/save/reload/export and rejection of unreviewed export). Ruff lint/format: PASS on all 22 C Python files. |
| Evidence paths | [Human annotation workflow](../TASK-C.md#human-reference-editor-for-tc-05), [execution log](../../logs/TASK-C.md). outputs/evaluation/task_c_annotation_2026-12-03/: unit_regression.xml, focused_fixed.xml, browser_result_v3.json, annotation_browser_fixture_v3.png, human_project/project.json. Dataset/runtime and earlier evidence remain preserved. |
| Latest checkpoint commit | Human-reference tooling code checkpoint `68ef1cfd4899ffc721d2c600fe75e7e6d85f0f2d` (TC-05). The frozen six-image prediction baseline still uses `f5fe254`; no inference algorithm changed. Later documentation commits retain the tooling checkpoint here. |
| Outstanding integration dependencies | A's shared M1 contract is present and C's fixture callbacks are verified. B's accepted canopy/branch providers and M3 normalization/candidate reads are absent; A's accepted M2 production registry is pending. Whole-team M1/M2/M3/M4 remain open. |
| Pending owner decisions | A14 root counting, A18/A19 root/context labels and exclusions, A22/A23 ranking profile and A24 relevance/quality gates as applicable. [Decision register](../../team_preparation/specification_decisions.md) |
| Known blockers | DATA-STD blocker resolved: the new incoming `ảnh/standardized` folder matches all 507 accepted output hashes and was copied intact into ignored `data/standardized/`. Raw originals were not supplied or regenerated. Qualified root/context references, approved split/protocol, accepted M2/M3 and applicable owner decisions remain unavailable. Runtime root candidates yielded 2 PARTIAL/4 UNCERTAIN states; X20–X37 remained invalid on all six diagnostic cases. Shared assignment record remains unsynchronized. |

Update this record after each meaningful subtask. Put exact test commands/results, code and artifact IDs, experiment rounds and relevant decisions in `docs/logs/TASK-C.md` once substantive task work starts.
