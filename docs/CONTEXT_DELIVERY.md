# Bounded context and file-based evidence

The v3 starting-context limit remains 200,000 characters by default. Input preparation now selects an inline view rather than copying every pending instruction and failing after assembly. The current task is excluded from pending work. Peers contribute custody metadata and exact task IDs, with their full instructions available in the immutable jobs source.

Ancillary sections are moved to exact, manifest-listed `details.json` sections to target a 64,000-character starting view where possible. Authority, framework, requirements, owner boundaries and selected client inputs remain intact. An oversized assignment becomes an exact required read of its own task prompt in `jobs.json`; it is never truncated. The assignment source retains its original instruction authority. Other task prompts, files and attachments remain evidence and do not grant delegation. Every published bundle includes its sources and fingerprints atomically; failed builds publish no partial bundle.

Intake checks the non-optional execution context before admitting a task. Later native preparation repeats the budget check with actual model and skill catalogs. Irreducible overflow returns the measured total, cap and section sizes through HTTP `context_diagnostics`, or records them as the job's `context_failure`. Successful `context_stats` records the selected size and sections moved to sources. No new client execution-plan or funding approval is involved.

Related context failures share one pending or unstarted recovery assessment at the same owner/framework scope. Its exact `context_failure_ids` are retained in the task and source bundle. New failures never change an already-started task's inputs; they get a subsequent assessment if needed. A successful owned disposition resolves only the named context notices. A failed recovery retains the existing bounded application-attention path instead of retrying indefinitely.

## Sending images or large evidence

Upload the bytes once through the existing authenticated `POST /api/projects/{slug}/documents/upload` route, using `Content-Type: application/octet-stream` and `X-FabSync-Upload` JSON metadata containing `operation`, `request_id`, `filename`, `title` and optional `summary`. Use the returned `reference.target` in intake:

```json
{
  "submission_id": "operator-image-result-1",
  "message": "Assess the attached image as evidence; operating authority is unchanged.",
  "attachments": ["0123456789abcdef@1"]
}
```

Attachments require exact document versions in this project. The task receives the reference, path, hash, size and filename, without embedding the bytes in its prompt. A reused submission ID binds both the message and ordered attachments; conflicting reuse fails. A later document version does not change an existing attachment. Missing, foreign, unpinned or duplicate references fail before admission. Base64 blobs in new intake messages are rejected with the upload route rather than becoming separate execution tasks.

File upload only saves evidence. Intake retains existing pause, stop and recovery holds. Neither operation grants hardware, remote-machine, purchase, security or execution authority beyond existing delegation. The scoped v3 intake connector exposes the optional attachment references and targets port 8767; it gains no native-session or maintenance operations.

Verification uses synthetic workspaces, a binary-upload/intake HTTP path, grouped-recovery fixtures and one disposable native model task. Evidence and logs are in `validation/context-delivery-repair/`. Historical Booth 9 failures and snapshots are retained; the repair does not replay them or change its project disposition.
