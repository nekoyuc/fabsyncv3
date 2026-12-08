"""Render the measured investigation as a standalone HTML report."""
from html import escape
import json
from pathlib import Path
import statistics

HERE=Path(__file__).resolve().parent
e=json.loads((HERE/'evidence.json').read_text())
c=json.loads((HERE/'catalog-evidence.json').read_text())


def median_case(key):return statistics.median(r['elapsed_seconds'] for r in e['cases'][key])


cases=[('Full enriched snapshot','full_snapshot'),('Snapshot without reference decoration (attribution experiment)','snapshot_without_reference_enrichment_attribution_only'),
       ('No-op mutation','no_op_mutation'),('One timestamp/telemetry update','one_telemetry_update'),
       ('Ten timestamp/telemetry updates','ten_telemetry_updates'),('One background supervisor check','one_supervisor_check'),
       ('Build/export context from already-loaded state','context_export_from_already_loaded_state')]
rows=''.join(f'<tr><td>{escape(label)}</td><td>{median_case(key):.3f} s</td><td>{e["cases"][key][0]["counts"].get("full_state_decodes",0)}</td><td>{e["cases"][key][0]["counts"].get("full_state_encodes",0)}</td><td>{e["cases"][key][0]["counts"].get("full_state_sql_writes",0)}</td></tr>' for label,key in cases)
catalog_rows=''.join(f'<tr><td>{escape(r["name"].replace("_"," "))}</td><td>{r["catalog_seconds"]:.2f} s</td><td>{r["files"]:,}</td><td>{r["json_bytes"]/1e6:.2f} MB</td></tr>' for r in c['cases'])
profile=e['snapshot_profile_by_cumulative'];reference=next(r for r in profile if ':enrich' in r['function'] and r['function'].startswith('file_keys'))
root=next(r for r in profile if r['function'].startswith('workspace.py') and r['function'].endswith(':snapshot'))
reference_share=100*reference['cumulative_seconds']/root['cumulative_seconds']
http_ms=statistics.median(r['seconds'] for r in e['live_get_samples'])*1000
api_bytes=e['live_get_samples'][-1]['bytes']
parse_ms=statistics.median(r['milliseconds'] for r in e['v8_proxy']['parse_samples'])
meta_us=statistics.median(e['version_check_microbenchmark']['small_metadata_table'])*1e6

head='''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>FabSync sessions, storage and UI investigation</title>
<style>body{margin:0;background:#f2f5f7;color:#18242e;font:17px/1.6 system-ui,sans-serif}main{max-width:1060px;background:white;margin:30px auto;padding:36px}h1{line-height:1.15;font-size:35px}h2{font-size:24px;margin-top:36px}table{border-collapse:collapse;width:100%;font-size:14px;margin:18px 0}th,td{padding:10px;border-bottom:1px solid #dae1e6;text-align:left;vertical-align:top}th{background:#edf3f6}code{font-size:.88em;overflow-wrap:anywhere}.note{color:#52616d;font-size:14px}.callout{padding:14px 20px;background:#edf7fa;border-left:4px solid #287b98}a{color:#086887}@media(max-width:700px){main{margin:0;padding:20px}h1{font-size:28px}td,th{padding:6px}table{font-size:12px}}</style><main>'''
body=f'''
<p class="note">November 11, 2026. Storage capture: {escape(e['captured_at'])}, state version {e['state_version']:,}. Catalog capture: {escape(c['captured_at'])}. Measurements use decimal MB. No application behavior or session policy was changed.</p>
<h1>Separate model memory, project storage and the UI</h1>
<p class="callout">The project is parsed repeatedly by the server, far beyond once per agent task. The most concrete UI bottleneck is a catalog containing tens of thousands of extracted Bambu Studio application assets. Background supervision and telemetry updates also impose repeated whole-project work.</p>

<h2>Fresh orchestrator sessions: tradeoffs</h2>
<table><tr><th>Aspect</th><th>Fresh session for each orchestration job</th><th>Repeatedly resumed session</th></tr>
<tr><td>Starting history</td><td>Bounded current assignment and canonical state; avoids carrying the accumulated conversation.</td><td>Retains useful exchanges and tool results, plus obsolete or repeated material until compaction.</td></tr>
<tr><td>Continuity</td><td>Requires a reliable brief: decisions, rationale, evidence, unresolved questions, commitments, pending messages and exact versions.</td><td>More immediate conversational continuity; reasoning may still be lost or altered by compaction.</td></tr>
<tr><td>Work efficiency</td><td>Can reduce stale assumptions and repeated-history processing. Can also repeat investigations if the brief omits why an option was rejected.</td><td>Can reuse prior investigation directly, while long history can encourage repetition or conflict with updated state.</td></tr>
<tr><td>Latency and cost</td><td>Smaller context is promising; speed and cost must be measured. Re-reading evidence and regenerating reasoning can offset gains.</td><td>Many requests have substantial cached input. Cache reuse saves input processing; output generation remains new work.</td></tr>
<tr><td>Audit and recovery</td><td>Can remain fully auditable by persisting the new thread ID on the same canonical job. Starting fresh does not require an ephemeral or deleted thread.</td><td>Provides a single long conversation, but thread custody and recovery stay coupled to it.</td></tr></table>
<p>Recommended experiment: a fresh persisted orchestrator thread for each new causal coordination job, with the same thread retained for that job's report correction. Preserve stable owners, assignments, budgets, receipts, scopes, evidence and waits in FabSync. Keep owner implementation sessions longer when useful. Compare matched completed checkpoint snapshots at the same model and reasoning effort; evaluate decision correctness and repeated work alongside latency and token usage.</p>
<p>Fresh sessions do not fix database costs by themselves. Both policies still need a current task snapshot. A good transition requires canonical decisions/rationale and pending instructions to be reliably available. Do not simply erase the thread ID and rely on a generic project summary.</p>
<p>FabSync already launches a new isolated App Server process for each provider invocation and resumes the stored thread inside it. Reusing the conversation is therefore not keeping that execution process warm between jobs. Fresh threads would still incur the existing sandbox, configuration and capability-discovery checks.</p>
<p>The official <a href="https://learn.chatgpt.com/docs/app-server">App Server documentation</a> distinguishes starting, resuming and reading threads. <a href="https://developers.openai.com/api/docs/guides/prompt-caching">Prompt caching documentation</a> explains prefix reuse: stable instructions/tools can be reused across requests; preserving a session is not a cache-hit guarantee. Cached input also does not eliminate fresh output generation. No model A/B experiment was run in this investigation.</p>

<h2>Who deserializes the project?</h2>
<p>Deserialization converts saved JSON text into Python dictionaries/lists, or into JavaScript objects in the browser. The AI model does not routinely open the SQLite database and deserialize the whole project. FabSync's Python server does that work, then sends a selected context bundle to the model. An agent can separately read specific exported JSON evidence with tools.</p>
<ol><li><code>Workspace.snapshot</code> reads and parses the whole workspace row, then builds numerous views and file-reference decorations.</li>
<li><code>Workspace.mutate</code> opens a write transaction, reads/parses the whole row, serializes it for comparison, runs the operation, serializes again for comparison, then serializes/writes again if changed.</li>
<li>Each ordinary runtime phase/activity/usage/heartbeat callback invokes this mutation path and updates <code>last_activity</code>.</li>
<li>The UI requests and parses the full enriched snapshot before it can check the project version.</li>
<li>The background supervisor performs three snapshots through local recovery, Knowledge delivery and communications checks. The communications check additionally deep-copies the full enriched state.</li></ol>
<p>Current implementation therefore reloads state at task startup, at validation/commit/completion stages, during intermediate events, while monitoring, and while serving the UI. Starting a new model session neither requires nor removes all these repeated loads. A task needs relevant current state; most of these full-project operations are implementation choices.</p>

<h2>Measured storage paths</h2>
<p>The copied project contains {e['state_bytes']/1e6:.2f} MB of canonical JSON and {e['job_count']} execution jobs. Counts in the following table are exact for one measured invocation, while times are local sample medians. The experiments used a disposable SQLite backup, actual application functions and no model execution.</p>
<table><tr><th>Operation</th><th>Median time</th><th>Full-state decodes</th><th>Full-state encodes</th><th>Full-row writes</th></tr>{rows}</table>
<p>Even a no-op mutation holds a write transaction while parsing the full document and serializing it twice. Runtime event processing holds the scheduler's lock around mutations, so concurrent owners serialize their metadata updates. Ten small timestamp updates perform ten decodes, thirty encodes and ten full-row rewrites. Historical performance varied with state size; today's timings must not be multiplied by all past events to claim an exact cumulative time cost.</p>
<p>In a separate cProfile run, file-reference enrichment accounted for about {reference_share:.0f}% of snapshot cumulative time. That run visited approximately 285,000 values while collecting referenced paths and 266,000 while decorating references. It also performed hundreds of path checks and loaded the existing file-ID tables. Profiling instrumentation slows execution, so its absolute time is separate from the unprofiled median.</p>
<p>Temporarily skipping reference enrichment in the copied experiment reduced snapshot time from {median_case('full_snapshot'):.3f} to {median_case('snapshot_without_reference_enrichment_attribution_only'):.3f} seconds. This attributes the cost; dropping readable references from the application is not the proposed fix. Cache the registry and enrich only the records needed by the requested view. Execution contexts should not pay for decorating the entire UI history.</p>

<h2>How many deserializations have happened?</h2>
<p><strong>The exact historical count is unknown: the application has no full-state read/decode counter.</strong> The captured project version is {e['state_version']:,}. The normal writer starts at zero and increments once per committed state change, so it implies {e['state_version']:,} version-changing writes and at least <strong>{e['historical_write_parse_lower_bound']:,} prior-state decodes</strong> on that path. The first write creates state without decoding an earlier row. This is a counter-derived lower bound, assuming no external version edits/resets, rather than an independently logged historical total.</p>
<p>Additional uncounted decodes include every snapshot read, no-op mutation, rejected transaction and browser response parse. At the nominal timer rates, a visible UI tab can request 1,200 full snapshots/hour, while the three-read supervisor path can add up to 1,080/hour per enrolled project. Actual rates are lower when checks or requests take time, browser timers are throttled, or the project is not enrolled. Service restarts and periods without an open tab prevent reliable retrospective extrapolation.</p>
<p>A precise future answer requires separate counters by caller: task startup, report handling, telemetry, supervisor, API snapshot and catalog. Count canonical full-state decodes separately from parsing small metadata files and model responses. The existing 1,000-entry activity ring is not a complete request log.</p>

<h2>The largest newly confirmed UI issue: runtime assets in the artifact catalog</h2>
<p>The index has {c['indexed_paths']:,} paths. <strong>{c['appimage_runtime_indexed_paths']:,} ({100*c['appimage_runtime_indexed_paths']/c['indexed_paths']:.1f}%)</strong> are inside extracted Bambu Studio application directories. These include vendor icons, calibration models and other application resources from several separate tool installations, rather than booth deliverables.</p>
<p><code>design.catalog</code> recursively walks all visible artifact directories, stats eligible files, allocates/reads file IDs and dates, annotates every result and returns the entire list. Its title cache avoids some repeated heading reads but does not avoid most of the walk or per-file work.</p>
<table><tr><th>Copied experiment</th><th>Catalog build</th><th>Files returned</th><th>JSON body</th></tr>{catalog_rows}</table>
<p>The last case prunes only extracted application directories during the copied filesystem walk. It leaves all original files, IDs and live project records intact. The catalog can change slightly while agents create files. A production solution should classify runtime/cache directories explicitly and preserve direct access to cited evidence, rather than blindly deleting files or unregistering old IDs.</p>
<p>Initial project loading requests both the state and catalog. During a changed poll, the UI also <em>awaits the entire artifact catalog before assigning the new state and rendering it</em> whenever its broad evidence comparison changes. A roughly 12-second catalog therefore delays visible status updates as well as the Files page. Those refreshes can transfer about 57 MB of combined state and catalog response data locally.</p>

<h2>Polling and browser work</h2>
<p>The enriched state GET returned {api_bytes/1e6:.2f} MB without content encoding, with a median round trip of {http_ms:.0f} ms in three samples. The frontend polls every three seconds and only then checks <code>next.version</code>. At that nominal cadence this is about {api_bytes*1200/1e9:.1f} GB/hour of local response bodies per continuously polling tab. This is a scale estimate, not measured historical network traffic.</p>
<p>A Node/V8 proxy parsed the response in a median {parse_ms:.1f} ms and performed the selected comparison expressions in roughly 1–2 ms. This excludes browser DOM construction, layout, painting and scheduling. Browser rendering was not profiled, so these figures should not be presented as total UI cost. The clearly measured costs are server snapshot construction, file catalog construction and large response bodies.</p>
<p>Intermediate telemetry changes the same version that drives full UI refreshes. A version-only endpoint helps idle projects, but active projects also need separate content/catalog/telemetry revisions to avoid downloading histories after every heartbeat.</p>
<p>In a copied microbenchmark, checking the version by loading/parsing the full row took about 64 ms; SQLite <code>json_extract</code> still took about 25 ms. A separate tiny metadata table took a median {meta_us:.1f} microseconds for the query alone. A scalar column placed after the large body was slower than a separate metadata row. These are local database query times, not HTTP endpoint latency guarantees.</p>
<p>Offline gzip reduced response bytes by roughly 73–80%, but cost roughly 0.09–0.23 seconds per compression in the first sampling run. Compression can help transport and should use caching/precomputation where appropriate. It does not avoid building, decompressing or parsing the large response. Fixing payload selection is more useful than compression alone.</p>

<h2>What telemetry means here</h2>
<p>Telemetry is operational measurement: timestamps, elapsed time, token/cached-token counts, running status, tool activity, errors, and observed child-agent state. It helps show progress, diagnose failures and account for resources. It does not mean the design itself or a new approval requirement.</p>
<p>These measurements currently share the same large project row as decisions, goals and history. Intermediate counters and liveness updates can be coalesced or stored separately. Durable task start/finish, custody/process-exit evidence, client instructions and causal delivery receipts must still be persisted promptly. Performance counters should be cheap enough that measuring work does not cause repeated whole-project processing.</p>

<h2>Prioritized improvements</h2>
<ol><li><strong>Keep application runtimes and caches out of the normal artifact listing.</strong> Preserve files and direct evidence references. This has the strongest measured catalog improvement: about 12 seconds/39 MB to 2.9 seconds/5 MB in the attribution experiment.</li>
<li><strong>Show new status before awaiting a catalog rebuild.</strong> Refresh files asynchronously with the existing stale-response protections. Add pagination/search and a catalog revision so the whole catalog is not rebuilt for ordinary job-status changes.</li>
<li><strong>Add a small revision/status endpoint and lazy section reads.</strong> Store revision metadata outside the large JSON row; keep scheduler status and elapsed progress live. Separate semantic/content revisions from telemetry revisions.</li>
<li><strong>Load once per supervisor pass and use a lean execution snapshot.</strong> Share its immutable captured state between checks; preserve final transactional validation. Avoid whole-history file decoration and a full deep copy when nothing can change.</li>
<li><strong>Separate or batch intermediate telemetry updates.</strong> Small job/event rows or a bounded flush cadence can replace the current repeated full-row rewrite. Keep authoritative lifecycle and receipt transitions immediate.</li>
<li><strong>Cache file identities and decorate the requested view only.</strong> Query needed IDs rather than reading the complete 43,000-entry registry for every snapshot. Keep invalidation tied to file/document/reference changes, not every timestamp change.</li>
<li><strong>Add cheap counters before a larger persistence refactor.</strong> Measure read/parse/encode counts, lock time, rows/bytes returned and cache hits by caller. Longer term, separate jobs, events, current state and immutable histories into appropriate tables/files, with migration and recovery checks.</li></ol>
<p>Vacuuming or simply increasing SQLite timeouts would not address the measured recursive walks and whole-document update policy. Switching orchestrator sessions is an independent experiment and would leave these storage/UI paths in place.</p>

<h2>Evidence and scope</h2>
<p><a href="evidence.json">Storage and UI measurements</a> · <a href="catalog-evidence.json">Catalog/index measurements</a> · <a href="profile_storage.py">Storage profiling script</a> · <a href="profile_catalog.py">Catalog profiling script</a>. No live model turns, application changes, session resets, purchases or project instructions were introduced. Live reads and copied-database experiments can run while real work continues, so timings are local samples under the observed machine load.</p>
<p class="note">Primary paths: <code>workspace.py:242,295</code>; <code>agents.py:470,1215</code>; <code>outcome_runtime.py:38,71</code>; <code>v3_runtime.py:24,196</code>; <code>knowledge_actions.py:20</code>; <code>file_keys.py:51,126</code>; <code>design.py:46</code>; <code>static/app.js:332,405,434,1368</code>, under <code>src/fab_sync/web/</code>.</p>
</main></html>'''
(HERE/'REPORT.html').write_text(head+body)
print('Wrote',HERE/'REPORT.html')
