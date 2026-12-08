# Retained effort scope recovery

Booth 9 exposed a missing recovery contract: accounts created during framework revision 0 exploration correctly rejected continuation after acceptance of revision 1, but the orchestrator could not record a reassessment. Changing only a framework revision label would not satisfy the actual affected-scope binding.

The orchestrator now has `reconcile_effort_scope`. Its effort context supplies a preview token binding the retained account, latest settled task, accepted framework and unchanged owner boundary. The action records a compatibility judgment and pinned saved evidence, retains the complete previous account in history, increments the account revision and adopts the actual accepted scope binding. It preserves consumed effort, allowances, ceilings, owner sessions, restrictions and all historical jobs/reports. It creates no execution task. A separate ordinary assignment or effort revision can follow in the same atomic report.

This bounded recovery requires an aligned and reviewed current framework, unchanged owner boundary, unchanged selected goals and requirement bindings, and no live, held, pending or unsettled owner work. Changed goals, owner boundaries and requirements retain their dedicated review paths. Stale preview tokens reject accounting or scope changes. Ordinary reassessment within accepted scope requires no additional client execution-plan or time-funding approval.

A direct request that only reconciles effort scope ends after the repair. It preserves the existing project disposition instead of generating an idle coordination repair. Owner-return, checkpoint and recovery turns retain their normal disposition obligations.

The retained administrator context-maintenance helper also now updates the actual scope binding and verifies the continuation contract. Its preview and receipt record the before/after binding. The legacy HTTP maintenance routes remain disabled in v3. Live v3 repair uses the orchestrator's normal report action, with no exception to the Stage 1 capability boundary.

Regression coverage includes accepted-boundary recovery, exact accounting/history preservation, stale previews, unsettled execution, unchanged restrictions, role and evidence checks, read-projection stability, same-account continuation and atomic rejection. Live maintenance receipts and sanitized preservation checks are saved in `validation/effort-scope-repair/`; no live client answers or Twin predictions are used as test fixtures.
