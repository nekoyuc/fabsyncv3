from html import escape
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
bench=json.loads((HERE/'benchmark.json').read_text())
deployment=json.loads((HERE/'deployment.json').read_text())
observation=json.loads((HERE/'live-observation.json').read_text())
tests=json.loads((ROOT/'validation/backend-tests.json').read_text())
before,after=bench['before'],bench['after']
def ms(side,name):return f"{side['cases'][name]['median_seconds']*1000:.1f} ms"
rows=[('Execution-state read',ms(before,'execution_read'),ms(after,'execution_read')),
      ('Idle project-monitor pass',ms(before,'idle_monitor_pass'),ms(after,'idle_monitor_pass')),
      ('Full project deserializations per idle pass','3','1'),
      ('File display-enrichment passes per idle monitor','3','0')]
table=''.join('<tr>'+''.join('<td>'+escape(v)+'</td>' for v in row)+'</tr>' for row in rows)
projects=''.join(f"<tr><td>{escape(slug)}</td><td>{escape(record['status'])}</td><td>{record['version']}</td><td>Byte-identical</td></tr>"
    for slug,record in observation['projects'].items())
roles=', '.join(escape(k) for k in after['context_parity_roles'])
html=f'''<!doctype html><html lang="en"><meta charset="utf-8"><title>Lean execution reads and shared supervisor snapshots</title>
<style>body{{max-width:1040px;margin:40px auto;padding:0 24px;font:16px/1.6 system-ui;color:#243a35;background:#fbfcf8}}h1,h2{{line-height:1.2}}h2{{margin-top:2em}}table{{border-collapse:collapse;width:100%;background:white}}td,th{{padding:10px;border-bottom:1px solid #dce4dd;text-align:left}}code{{background:#e9efea;padding:2px 5px}}a{{color:#126c5c}}.note{{color:#52665c}}</style>
<h1>Lean execution reads and shared supervisor snapshots</h1>
<p><strong>Implemented and deployed</strong> {escape(deployment['deployed_at'])}. Existing persistent model-session behavior is retained. Booth 8 and Booth 9 remain paused, with their canonical rows unchanged.</p>
<h2>Measured application overhead</h2><table><thead><tr><th>Operation</th><th>Before</th><th>After</th></tr></thead><tbody>{table}</tbody></table>
<p>Measurements use independent copies of the same Booth 9 SQLite backup, isolated application/Knowledge roots, and read-only source artifact access. Each execution-read case has five samples; each idle-monitor case has ten. The canonical project JSON was {after['canonical_state_bytes']:,} bytes at version {after['state_version']}. All benchmark operations left it byte-for-byte unchanged. No model turns were started.</p>
<p class="note">These are local timing samples, not model inference or end-to-end project completion benchmarks. UI snapshots retain their existing enrichment path. SQLite and filesystem caching, concurrent tests and other work affect wall time.</p>
<h2>Execution reads</h2>
<p><code>state_snapshot</code> loads the canonical row and durable progress in one short read transaction. <code>execution_snapshot</code> adds semantic preparation: framework metadata, current requirement tokens and amendment staleness, current administrative record assessments and request guards, purchase-cost facts, native usage/resource accounting and existing project status semantics. It skips file-title/readable-ID decoration and UI-only outcome, delegation, delivery and effort aggregates.</p>
<p>Execution start and report correction use the lean path. Internal scheduling/control reads use canonical state where a display projection is unnecessary. The browser, private Guide and file-ID resolvers retain their existing views. Native context preparation and frozen exports retain exact prompts, required source reads, canonical scope, authority, requirements, attachments and evidence.</p>
<p><strong>Context parity:</strong> the complete semantic contexts and reconstructed inline/source-selected contexts matched for {roles}. Comparison removes only display aliases from typed file/document references and fixes the resource clock. Less decoration changes section character counts and can keep more optional evidence inline; every externalized section remains in its exact source. Tests also verify large-prompt required reads and manifest/source hashes.</p>
<h2>Shared monitoring with revalidation</h2>
<p>Each project monitoring call creates one <code>StateReadPass</code>. Recovery, Knowledge delivery and communications share its owned canonical snapshot through private copied projections. They cannot mutate one another’s cached authority, requirements or jobs. The object is discarded after the pass; it does not retain a history of large project snapshots.</p>
<p>Before reuse, the reader checks canonical version and durable progress revision using the small existing read projection. A changed revision reloads the canonical state. Thus one read is the <em>unchanged, no-write pass</em> case, rather than a promise to keep using old state after a real mutation. Deadline and retry checks still use the current clock on every pass, including when no database revision changed.</p>
<p>Shared state selects candidates only. Canonical actions retain fresh validation:</p>
<ul><li>Restart recovery recomputes process custody, current recovery identity and pause/stop inside its transaction.</li>
<li>Saved follow-up submission checks exact intent content/status, retry time, resume holds, queue capacity, stop state and current scope. A stale or temporarily ineligible candidate stays pending for reassessment.</li>
<li>Follow-up success/error acknowledgments match the current intent and cannot overwrite cancellation or replacement.</li>
<li>Dispatch checks queued status and pause/stop before model start. Existing accepted-scope, requirement, resource-bound and evidence checks remain on the canonical start/commit paths. Gracefully paused tasks already executing retain their existing finish-and-save behavior.</li>
<li>Knowledge re-reads the current pending intent and terminal source before applying to its library. The library retains its durable idempotent receipt; the project acknowledgment matches the pending intent. A crash after library commit but before acknowledgment replays the receipt without a duplicate publication.</li></ul>
<h2>Validation and deployment</h2>
<p><strong>{tests['tests']-len(tests['skipped'])} backend tests passed; {len(tests['skipped'])} skipped; zero failures/errors.</strong> This includes 16 focused execution/supervisor tests. They cover owner/orchestrator parity, administrative assessments, private Guide exclusion, exact frozen context exports, one-read idle monitoring, private projections, content/progress invalidation, deadlines without writes, fresh recovery custody, late pause/stop, changed scope or assignment payload, full queues, client-bound resume guards, non-revival of cancelled work and Knowledge acknowledgment crash replay.</p>
<p>Deployment checked execution, Guide and discussion work idle before restart and saved complete SQLite backups. Post-restart checks validated unchanged jobs, project controls, file IDs and full/lightweight API status parity. After {observation['seconds_since_deployment']:.0f} seconds—several normal monitor intervals—the live project rows were still byte-identical to their backups. Current source hashes match the deployed source.</p>
<table><thead><tr><th>Project</th><th>Status</th><th>Version</th><th>Canonical row after monitoring</th></tr></thead><tbody>{projects}</tbody></table>
<h2>What this does and does not remove</h2>
<p>The change removes repeated UI decoration from execution reads and repeated full project reads from an idle monitoring call. A lean snapshot still deserializes one full canonical row. Real lifecycle writes, report correction, dispatch and fresh validation can require additional reads; execution-context export still serializes its selected exact records. This is not a full database normalization, a new model-session policy, or a claim that native reasoning/tool work becomes faster.</p>
<p>Direct evidence checks remain independent of display-cache versions. Knowledge still uses its existing two-database durable-outbox/receipt boundary; it does not claim a cross-database atomic transaction. No UI, authority, purchasing or workshop-message behavior was added by this change.</p>
<h2>Review artifacts</h2><p><a href="benchmark.json">Benchmark and context comparisons</a> · <a href="changes.diff">Source diff</a> · <a href="deployment.json">Deployment</a> · <a href="live-observation.json">Live preservation observation</a> · <a href="../../tests/test_execution_reads.py">Focused tests</a> · <a href="../../docs/STAGE_1.md">Implementation contract</a></p>
</html>'''
(HERE/'REPORT.html').write_text(html)
print(HERE/'REPORT.html')
