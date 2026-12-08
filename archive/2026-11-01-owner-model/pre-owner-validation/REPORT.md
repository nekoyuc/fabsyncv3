# Stage 1 validation

FabSync v3 is running at http://127.0.0.1:8767 in its own service and project collection. The initial project is a clearly labelled, read-only frozen evidence sample. Create a new project for actual execution.

| Check | Observed result |
|---|---|
| Backend regression suite | 437 tests, 397 passed, 40 conditional skips |
| Stage 1 acceptance path | 18 tests passed |
| Real isolated web and Blender workers | 5 tests passed on the host |
| Native Codex integration | Assignment, owner output, read-back verification, published result and Guide document passed; 0 client questions |
| Browser | Desktop/mobile, feedback retry after a lost response, pause, client bounds, read-only reading and captured images passed |
| V2 isolation | 127 source files match their initial hashes; port 8766 remains separate |

The 40 conditional backend skips comprise 35 checks requiring historical project/snapshot fixtures and 5 opt-in worker checks. The latter 5 were separately run and passed on the host. One additional legacy Booth 6 funding-maintenance module needs an external immutable fixture and is excluded from the v3 capability surface. Exact details are in backend-tests.json and the saved logs.

The acceptance tests cover preserved framework/requirements, same-owner report correction, exact checkpoint acceptance, independent checks, version-pinned results, explicit feedback and same-account revision, allowance expansion without a client funding request, concurrent client-bound reservations, quiet conditional waits, repeated-progress control, stale affected results, pause/stop, autonomous confirmed-exit recovery, and exact scope approval returning to the team once. Private Guide document generation leaves execution unchanged; its captured image remains readable after the original file changes.

The contract has 4 mandatory report fields instead of 37. These are structural counts, not measured token or economic savings. Resource records distinguish elapsed execution-session time, received per-turn usage, observed children and unknown billing/child usage.

Stage 1 establishes the operating model and supported workflow. Stage 2 must evaluate real coordination, design quality, creativity, time and cost outcomes on a representative project.

Implementation: ../src/fab_sync/web/v3_runtime.py, v3_protocol.py, v3_policy.py, v3_results.py and v3_reading.py. The agreed complete proposal, including all three stages, is retained in ../docs/Agreed_v3_Proposal.html.
