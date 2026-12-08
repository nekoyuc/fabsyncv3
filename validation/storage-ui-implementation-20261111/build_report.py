from datetime import datetime, timezone
from html import escape
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
bench = json.loads((HERE/'benchmark.json').read_text())
deployment = json.loads((HERE/'deployment.json').read_text())
backend = json.loads((ROOT/'validation/backend-tests.json').read_text())
frontend = json.loads((HERE/'frontend-tests.json').read_text())
browser = json.loads((HERE/'browser-checks.json').read_text())
live = json.loads((HERE/'live-poll.json').read_text())
before, after = bench['before'], bench['after']
def timing(side, name):
    return f"{side['cases'][name]['median_seconds']*1000:,.1f} ms"
rows = [
    ('First catalog build', timing(before,'catalog_cold'), timing(after,'catalog_cold')),
    ('Repeated catalog read (server computation)', timing(before,'catalog_warm'), timing(after,'catalog_warm')),
    ('Normal heartbeat commit', timing(before,'heartbeat'), timing(after,'heartbeat')),
    ('Critical canonical mutation', timing(before,'critical_mutation'), timing(after,'critical_mutation')),
    ('Normal UI poll payload', f"{before['full_response_bytes']/1e6:.2f} MB full snapshot",f"{after['unchanged_update_bytes']/1000:.1f} KB updates"),
    ('Catalog entries', f"{before['catalog_files']:,}",f"{after['catalog_files']:,}"),
    ('Catalog payload', f"{before['catalog_response_bytes']/1e6:.2f} MB",f"{after['catalog_response_bytes']/1e6:.2f} MB"),
]
table = ''.join('<tr>'+''.join('<td>'+escape(cell)+'</td>' for cell in row)+'</tr>' for row in rows)
checks = ''.join('<li>'+escape(check)+'</li>' for check in frontend['checks'])
preservation = ''.join(f"<tr><td>{escape(slug)}</td><td>{escape(row['status'])}</td><td>{len(row['changed_keys'])}</td><td>{row['existing_file_ids_preserved']:,}</td></tr>"
    for slug,row in deployment['project_preservation'].items())
html = f'''<!doctype html><html lang="en"><meta charset="utf-8"><title>Storage and UI improvements — implementation and validation</title>
<style>body{{max-width:1080px;margin:40px auto;padding:0 24px;font:16px/1.6 system-ui;color:#213237;background:#fafaf7}}h1,h2{{line-height:1.2}}h2{{margin-top:2em}}table{{width:100%;border-collapse:collapse;background:white}}td,th{{text-align:left;padding:10px;border-bottom:1px solid #d8dfda}}code{{background:#e9efea;padding:2px 5px}}.note{{color:#52635c}}img{{max-width:100%;border:1px solid #ccd8d0}}a{{color:#126c5c}}</style>
<h1>First and Second: implemented and live</h1>
<p>Deployed {escape(deployment['deployed_at'])}. Booth 8 and Booth 9 remain paused. The canonical saved project rows, jobs, accepted scope and controls were unchanged by deployment.</p>
<h2>What changed</h2>
<p><strong>First:</strong> project state renders as soon as it arrives. The file catalog loads separately, shares one build per project, rejects responses from earlier navigation, preserves drafts/forms, and reports/retries file errors independently. File-ID and registration-date reads select requested paths. Recognized extracted application bundles are omitted from ordinary discovery; explicit descriptions, cited evidence and all document versions remain visible. Existing identities and direct safe downloads continue to resolve.</p>
<p><strong>Second:</strong> the browser uses a small change endpoint with separate content and progress clocks, a restart epoch, incremental activity, elapsed resource use and current pool status. Full history downloads occur when authoritative content changes. Referenced source and preserved evidence are still checked independently of database version. Periodic catalog reconciliation runs in the background at a five-second scan interval while the UI polls; manual Refresh files forces a scan.</p>
<p>Heartbeats, usage, quiet/long-running markers and runtime activity now commit immediately into small tables in the same SQLite database. Each record is fenced to the live job, runtime attempt and native turn. Canonical mutations read these records and merge/clear them atomically. All snapshot/agent readers receive the merged state. Session/turn/process identity, process release, owner acceptance, lifecycle changes and workflow receipts retain the critical canonical path. There is no timed telemetry buffer and no shutdown window for uncommitted progress.</p>
<h2>Measured on independent Booth 9 database backups</h2>
<table><thead><tr><th>Operation</th><th>Before</th><th>After</th></tr></thead><tbody>{table}</tbody></table>
<p>Thirty heartbeat writes and thirty usage/activity writes caused <strong>zero full project-row reads or writes</strong> in the instrumented steady-state path; the large row stayed byte-for-byte identical. Repeated unchanged update reads also avoided the full project row. All {after['existing_file_id_count']:,} existing file identities were preserved. Explicit catalog candidates remained present.</p>
<p class="note">These are local samples, with source artifact files read only. The filesystem cache, concurrent tests and background supervisor/scans affect timings. SQL trace counts deduplicate trigger callbacks. This measures application overhead, not native model inference speed. A legacy database builds its compact projection once; subsequent updates use it. The projection itself is currently about {after['projection_bytes']/1e6:.2f} MB and is not a full normalization of the database.</p>
<p>Live post-deployment HTTP polling: {live['samples']} samples, median {live['median_seconds']*1000:.1f} ms, {live['bytes']:,} bytes per unchanged response. The first live Booth 9 catalog response took {deployment['project_preservation']['auto-photo-booth-9']['catalog_http']['seconds']:.2f} s; its cached HTTP response took {deployment['project_preservation']['auto-photo-booth-9']['cached_catalog_http']['seconds']*1000:.0f} ms, including JSON encoding/transfer.</p>
<h2>Validation</h2>
<p>{backend['tests']} backend tests: {backend['tests']-len(backend['skipped'])} passed, {len(backend['skipped'])} skipped, zero failures/errors. The new tests cover crash/restart durability, rollback, atomic finalization, attempt/turn rejection, progress/resource parity, incremental activity, legacy projection invalidation, unchanged-version file edits, archived evidence removal, stable IDs, document aliases/external evidence, supersession, shared builds and nonblocking filesystem reconciliation.</p>
<p>JavaScript syntax checks and these delayed/reordered-response checks passed:</p><ul>{checks}</ul>
<p>Browser tests used disposable Alpha/Beta projects and blocked/failing catalog responses. Project navigation remained usable; only Beta’s files appeared after switching; chat and note title/body survived; catalog failure left lifecycle status connected; manual refresh recovered. The live Booth 9 UI was connected and paused, with no application console errors. Its current-review view shows 6,291 files; the full catalog contains 6,292.</p>
<h2>Deployment preservation</h2><table><tr><th>Project</th><th>Status</th><th>Changed canonical fields</th><th>Existing IDs retained</th></tr>{preservation}</table>
<p>Execution, Guide and discussion pools were checked idle before restart. Complete SQLite backups were saved before the additive schema was loaded. Post-restart database integrity, status parity, epoch, catalog responses, controls, jobs and identity preservation were checked.</p>
<h2>Practical limits and maintenance</h2>
<p>Critical workflow mutations still parse and save the full workspace row (about half a second in this run). Supervisor reads and execution-context construction retain their existing paths, and existing persistent agent-session behavior is retained. These changes remove frequent telemetry rewrites and UI/history reloads; they do not implement the later supervisor/context optimization or fully split outcomes, decisions and histories into separate entities.</p>
<p>Filesystem discovery is eventually reconciled while polling; manual refresh is immediate. Result publication and client feedback continue to verify authoritative bytes rather than trusting the display cache. Only recognized extracted application installations are hidden automatically; arbitrary folders named tmp/cache/runtime remain discoverable.</p>
<p>Use SQLite’s backup facility for the <em>whole database</em>: pending progress/activity records are authoritative observations even before a lifecycle transaction folds them into the large row. Before downgrading to code that ignores the new tables, fold pending overlays using the current canonical writer while idle. The pre-deployment backups are suitable for restoring this deployment’s exact starting state, not for discarding later project work.</p>
<h2>Evidence</h2><p><a href="benchmark.json">Benchmark</a> · <a href="deployment.json">Deployment</a> · <a href="frontend-tests.json">Frontend tests</a> · <a href="browser-checks.json">Browser checks</a> · <a href="live-poll.json">Live poll samples</a> · <a href="../../docs/STAGE_1.md">Implementation contract</a></p>
<img src="live-ui.png" alt="Live Booth 9 workspace after deployment, connected and paused">
</html>'''
(HERE/'REPORT.html').write_text(html)
print(HERE/'REPORT.html')
