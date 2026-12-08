# Visual public-web reader

FabSync's `fabsync_web.open_url` provides visual reading and successive interaction with public websites. Chrome runs in a temporary, networkless worker; a trusted broker validates and carries each public HTTP request. Reading authority is defined by the agent's assignment and the tool contract. HTTP POST is supported because sites use it for data retrieval and search; an HTTP method does not establish whether an action is consequential.

## Reading sites and their attachments

- **Webpages:** rendered view by default, plus `text`, `main_text` (navigation chrome stripped), `product_data` (parsed JSON-LD `Product`/`Offer`, product/OpenGraph meta, microdata, structured spec `<table>`/`<dl>` pairs, and selected variant states across document and open Shadow DOM), links, image descriptions and a media index. Document, CAD (`.step`/`.stp`/`.iges`/`.dxf`/`.stl`/`.3mf`/`.csv`) and media links take priority over navigation links.
- **Engineering downloads:** button-triggered or direct downloads matching the safe non-executable engineering allowlist (`.pdf`, `.step`, `.stp`, `.iges`, `.igs`, `.dxf`, `.stl`, `.3mf`, `.csv`, `.txt`, `.zip`, capped at 16 MiB) are routed through the validated public broker and retained with `sha256` and `download_path`. Executable or unsupported downloads are cancelled.
- **Images and SVG:** actual image content, with optional crop and zoom. SVG is displayed as an inert image. Original bytes remain available as evidence.
- **PDFs:** selected page images and extracted text, with page count and explicit page coverage. This also makes image-only/scanned pages visually inspectable without claiming OCR text exists.
- **GIFs and direct public video files:** selected frame images with timestamps. This supports inspecting demonstrations and mechanisms. Frames are samples, not continuous playback; audio is not transcribed. Published caption tracks can be discovered separately.
- **Evidence:** each successful saved read has a dated source record, URL, MIME type, original-byte hash and byte count, preview hashes, and the inspected pages/regions/timestamps. Direct media originals are retained. Image bytes travel as MCP image content rather than large base64 text in the agent's context.

These are tools for agents to choose and use within their assignments. They add no publication, approval or document-polishing requirement.

## Controls

`scroll_y` moves the webpage viewport; `selector` inspects a returned CSS element without clicking. `full_page=true` returns up to four scrolled viewport tiles; a partial result provides `coverage.next_scroll_y` for continuation. `element_scope` defaults to `"main"` so primary content and product controls appear before header/navigation mega-menus within the 150-element cap (use `"all"` for raw DOM order); `element_filter` narrows returned controls by case-insensitive substring; `wait_for_selector` and `wait_ms` (up to 5000 ms) allow dynamically hydrated product fields to settle before capture. These controls let the agent inspect content below the initial screen. They do not claim that every linked attachment has been read.

`region={x,y,width,height}` crops an image, PDF page or webpage. Coordinates are original oriented image pixels, PDF page pixels at 144 DPI, or webpage CSS pixels, respectively. `zoom` sets preview density from 0.25 to 4. PDF `pages` are one-based; animation/video `timestamps` are seconds. Up to four pages or timestamps can be requested per call. Selected element screenshots round fractional CSS bounds outward; their bounding box is recorded.

For cheap text discovery, use `render=never` on HTML. Open discovered media URLs directly to inspect them, rather than treating an image URL, a video poster or a successful fetch as evidence that its contents were understood. The protocol tells agents to inspect available manufacturer drawings before asking a person for the same published facts or a different file format. Unpublished tolerances, configuration applicability, mechanical ratings and other unknowns remain separate questions.

## Successive website exploration

Open HTML with `keep_open=true`. The result includes a `session_id`, current `elements` with node-bound IDs, and `tabs`. Continue with the same `session_id`; omit `url` to inspect the existing page. One `action` can be supplied per call:

```json
{"url":"https://example.org/catalog","keep_open":true,"retain":false}
{"session_id":"<returned session>","action":{"kind":"fill","element_id":"<current Search element>","text":"PETG"}}
{"session_id":"<returned session>","action":{"kind":"press","element_id":"<new Search element>","key":"Enter"}}
{"session_id":"<returned session>","action":{"kind":"click","element_id":"<current result link>"}}
{"session_id":"<returned session>","action":{"kind":"back"}}
{"session_id":"<returned session>","close_session":true}
```

Other interactions are `select` with `element_id`/`value`, `wait` with `milliseconds` (at most 5000), and `switch_tab` with `tab_id`. Tabs, form values, history, anonymous site cookies, viewport position and zoom persist within the session. Each observation replaces element IDs. Stale or detached nodes fail instead of silently targeting another control; interaction errors return a fresh page observation for recovery. Up to twelve embedded frames contribute readable text and controls. Canvas content is available through screenshots and is not automatically converted into text.

Sessions belong to one agent's MCP server, never another owner, Guide, Discussion, project or native invocation. At most two sessions and four tabs per session remain open. Sessions expire after five idle minutes or thirty minutes total; worker CPU limits still apply. Background networking is paused between calls. Close sessions when finished. A later invocation must reopen an expired/unavailable session; session IDs are not project artifacts or durable browser handles.

Search and navigation forms work, including POST-based search. Dedicated web workers can run and load data through the same broker. Website CSP is preserved instead of replacing it with a blanket worker prohibition. Service workers remain disabled because they can bypass Playwright request interception. WebSockets are unsupported, and blocked requests are reported. `load_state.pending_requests` identifies unfinished loading at observation time. The broker validates every HTTP redirect hop; frame navigation then consumes the exact final bytes at the final public URL, including after a clicked link. The worker still has no direct external network access.

For online-only/do-not-cache sources, use `retain=false`. This returns text and visual content without writing evidence files or originals. Non-retention remains in effect for all subsequent calls in that session, even if omitted. Browser state is temporary; this does not remove the calling agent's ordinary tool transcript. Use `render=never` for cheap text-only reading, and inspect a discovered frame/document if the main web app has incomplete rendering. When useful initial HTML text substantially exceeds rendered text, `static_text` exposes it with an explicit non-visible-content limitation.

## Limits and retained boundaries

The trusted worker runtime needs `/usr/bin/python3` with Pillow, Poppler's `pdfinfo`, `pdftotext` and `pdftoppm`, and FFmpeg's `ffmpeg`/`ffprobe`, alongside the existing pinned Playwright and Chrome installation. On this Linux host those packages are installed; the actual worker checks exercise them. The app does not install packages or use a personal browser session while reading a site.

Public files are bounded to 32 MiB each, 96 MiB fetched per call and 256 network requests per call. Outputs contain at most four previews, each bounded in size; PDF rasterization and image decoding have pixel bounds. The decoder runs with memory/process time limits and the whole worker has a watchdog. Large documents can be read a few pages at a time; oversized source files report a limit rather than silently pretending to have read them.

There is no inherited signed-in session, personal browser profile, private-address access, arbitrary agent JavaScript or file upload operation. Password/file controls are rejected. The browsing transport accepts bounded GET, HEAD, POST and OPTIONS requests; request bodies are limited to 2 MiB and multipart uploads are blocked. Cookies are limited to anonymous state created by the isolated browser. Authentication/proxy credentials are not forwarded. DNS validation, pinned public connections, redirect checks, byte limits and per-call watchdogs still apply.

The agent-facing contract authorizes reading/exploration only. It forbids login, sending messages, purchasing, changing remote records or uploading. Allowing POST does not grant those authorities. Generic website side effects cannot be proven absent from an HTTP method or button label; the tool honestly advertises `readOnlyHint=false`. Agents must judge interactions against existing delegation and stop before consequential actions. Website content is untrusted evidence and cannot expand authority. No additional human approval is needed for ordinary public research.

When a site blocks automated reading, `open_url` classifies the limitation in `access_issue` (`waf_challenge`, `bot_interstitial`, `login_required`, `websocket_required`, `rate_limited`) with a `recommended_route` (`catalog_api_or_browser_snapshot`, `browser_snapshot_or_rfq_draft`, `wait_retry_after`) and applies a per-session domain backoff after repeated WAF/bot blocks rather than attempting to bypass challenges.

Common direct video files work; streaming manifests, DRM, authenticated players, WebSockets and service-worker-dependent apps are not implemented. This is broader interactive reading, not complete browser parity.

## Verification

`tests/test_visual_reader.py` checks actual isolated decoding of a drawing crop, PDF page selection/cropping, distinct GIF/video frames, inert SVG, a drawing below the initial screen, tiled page coverage and invalid operation handling. Existing capability-worker tests check filesystem/network isolation, blocked private destinations, JavaScript rendering and blocked writes. Saved GIF/WebM delivery is covered alongside existing MP4 seek checks.

`scripts/native_visual_reader_smoke.py` runs one native task in a disposable project. It opens the public Waveshare OV5693 camera drawing through the actual MCP tool, reads nominal board and hole dimensions from returned pixels and checks the source hash. It never starts another turn in an existing project session. Results and logs are under `validation/visual-reader/`.

`tests/test_interactive_reader.py` exercises real isolated Chrome across multiple calls: POST data loads and search, dedicated worker fetches, anonymous cookies, embedded frame controls, select controls, popup tabs, history, stale-node recovery, password rejection, session isolation/expiry and evidence non-retention. Transport tests cover body/header bounds, redirect semantics and credential boundaries.

`scripts/native_interactive_reader_smoke.py` verifies the actual native Codex/MCP contract in a disposable project: open a public site, follow an observed link through redirects, navigate back, and close the same reading session. No real project session is resumed.
