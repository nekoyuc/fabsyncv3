Retired V2-only behavioral expectations. The new owner contract has no legacy import or departmental execution path. These snippets are historical evidence, not executable acceptance tests.

tests/test_communication_contract.py::test_restart_preserves_returns_and_requires_human_coordination — V2 required a human restart approval. V3 Stage 1 tests autonomous confirmed-exit reconciliation and custody holds.

tests/test_communication_contract.py::test_human_restart_response_resumes_coordination_without_replaying_work — V2 human restart question removed; covered by V3 recovery, client pause and hard-bound tests.

tests/test_outcomes.py::test_external_owner_receipts_use_authenticated_idempotent_api — V2 external connector submission API is disabled in V3 Stage 1; internal causal receipts remain tested.

tests/test_legacy_result_delivery.py::test_parented_component_report_retains_its_label_and_commits — Parented departmental tasks without an outcome are not a supported V3 contract.

tests/test_effort_context.py::test_supported_http_preview_prepare_apply_and_independent_readback — V2 administrator context-repair API is outside V3 Stage 1; current effort state is exercised directly.

tests/test_administrative_actions.py::test_http_guard_get_readback_and_apply_on_disposable_project — V2 project maintenance API is outside V3 Stage 1; Stage 1 verifies disabled routes.
