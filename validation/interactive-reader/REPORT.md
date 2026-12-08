# Interactive public reader revision

Implemented and deployed on 2026-11-04 in the isolated FabSync v3 service.

- Page-generated POST data loads, bounded request bodies, public search forms and dedicated web workers work through the validating broker. Anonymous site cookies are temporary; personal browser state and authentication/proxy headers are not inherited.
- Successive calls can preserve tabs, page state, form values, history, zoom and viewport. Controls are click, fill, navigation keys, select, back, bounded wait and tab selection. Observed node IDs are refreshed each time; stale targets fail with a fresh observation.
- Up to twelve embedded frames contribute text and controls. Redirects stay broker-validated, consume the exact final response bytes, and replace the intermediate browser-history entry so Back returns correctly.
- Two sessions per MCP server, four tabs per session, five-minute idle expiry and thirty-minute lifetime bound resource retention. Background networking is paused between calls. Existing filesystem/network namespace isolation and time/byte limits remain in force.
- `retain=false` avoids evidence/original file writes, and stays in effect for the rest of that session. Ordinary calling-agent transcripts are unaffected. Work, Guide and Discussion instructions agree on reading-only authority.

## Validation

- Full regression suite: 550 tests, 54 skipped, successful.
- Real isolated reader/worker and transport checks: 36 tests, successful.
- Native Codex/MCP check: one disposable project task opens Example Domain, clicks its observed link through the IANA redirect, goes Back and closes the same session. Successful; no client questions.
- Live canonical Google spreadsheet: `streamrows`, font metadata and binding POST requests returned HTTP 200. No inventory rows, screenshots or exports were saved. The grid is canvas-based: DOM text alone does not establish visual cell contents, and this check does not certify a completed inventory evaluation.
- The service reload was guarded by checks that no execution or Discussion agent was active, and followed by an HTTP 200 health check. Deployment hashes are in deployment.json. Booth 8 remains paused.

## Remaining limits

Reading/exploration is the tool contract. Transport methods and button labels do not prove that every website interaction is free of side effects; the MCP tool advertises readOnlyHint=false. The contract does not authorize login, messages, purchases, uploads or remote record changes. Private destinations and arbitrary agent code are unavailable.

Service workers and WebSockets remain unsupported. Public sites can still reject automated browsers, require authentication or fail DNS/network retrieval. Canvas text needs visual inspection. Loading diagnostics and text-only/discovered-frame alternatives help avoid treating these limitations as a permissions failure.
