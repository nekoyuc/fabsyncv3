# Visual public-web reader

FabSync's `fabsync_web.open_url` now delivers visual evidence directly to the agent. It retains the credential-free, public, read-only broker and the disposable networkless browser/decoder worker. The old HTML/text-only rejection was an inherited implementation limit, not a requirement for v3.

## Reading sites and their attachments

- **Webpages:** rendered view by default, plus text, links, image descriptions and a media index. The index includes images, video sources/posters, caption tracks, embedded documents and frames. Document and media links take priority over navigation links.
- **Images and SVG:** actual image content, with optional crop and zoom. SVG is displayed as an inert image. Original bytes remain available as evidence.
- **PDFs:** selected page images and extracted text, with page count and explicit page coverage. This also makes image-only/scanned pages visually inspectable without claiming OCR text exists.
- **GIFs and direct public video files:** selected frame images with timestamps. This supports inspecting demonstrations and mechanisms. Frames are samples, not continuous playback; audio is not transcribed. Published caption tracks can be discovered separately.
- **Evidence:** each successful saved read has a dated source record, URL, MIME type, original-byte hash and byte count, preview hashes, and the inspected pages/regions/timestamps. Direct media originals are retained. Image bytes travel as MCP image content rather than large base64 text in the agent's context.

These are tools for agents to choose and use within their assignments. They add no publication, approval or document-polishing requirement.

## Controls

`scroll_y` moves the webpage viewport; `selector` inspects a returned CSS element without clicking. `full_page=true` returns up to four scrolled viewport tiles; a partial result provides `coverage.next_scroll_y` for continuation. These controls let the agent inspect content below the initial screen. They do not claim that every linked attachment has been read.

`region={x,y,width,height}` crops an image, PDF page or webpage. Coordinates are original oriented image pixels, PDF page pixels at 144 DPI, or webpage CSS pixels, respectively. `zoom` sets preview density from 0.25 to 4. PDF `pages` are one-based; animation/video `timestamps` are seconds. Up to four pages or timestamps can be requested per call. Selected element screenshots round fractional CSS bounds outward; their bounding box is recorded.

For cheap text discovery, use `render=never` on HTML. Open discovered media URLs directly to inspect them, rather than treating an image URL, a video poster or a successful fetch as evidence that its contents were understood. The protocol tells agents to inspect available manufacturer drawings before asking a person for the same published facts or a different file format. Unpublished tolerances, configuration applicability, mechanical ratings and other unknowns remain separate questions.

## Limits and retained boundaries

The trusted worker runtime needs `/usr/bin/python3` with Pillow, Poppler's `pdfinfo`, `pdftotext` and `pdftoppm`, and FFmpeg's `ffmpeg`/`ffprobe`, alongside the existing pinned Playwright and Chrome installation. On this Linux host those packages are installed; the actual worker checks exercise them. The app does not install packages or use a personal browser session while reading a site.

Public files are bounded to 32 MiB each, 96 MiB fetched in total and 96 network requests per read. Outputs contain at most four previews, each bounded in size; PDF rasterization and image decoding have pixel bounds. The decoder runs with memory/process time limits and the whole worker has a watchdog. Large documents can be read a few pages at a time; oversized source files report a limit rather than silently pretending to have read them.

There is no signed-in session, private-address access, arbitrary agent JavaScript, form submission, upload, purchase or website messaging. DNS validation, pinned public connections, redirect checks and broker-only GET/HEAD requests still apply. Common direct video files work; streaming manifests, DRM and authenticated players are not implemented. Interactive controls such as cookie dialogs and carousel clicks are not exposed yet. Sites may still require additional capabilities; this is broader visual reading, not complete browser parity.

## Verification

`tests/test_visual_reader.py` checks actual isolated decoding of a drawing crop, PDF page selection/cropping, distinct GIF/video frames, inert SVG, a drawing below the initial screen, tiled page coverage and invalid operation handling. Existing capability-worker tests check filesystem/network isolation, blocked private destinations, JavaScript rendering and blocked writes. Saved GIF/WebM delivery is covered alongside existing MP4 seek checks.

`scripts/native_visual_reader_smoke.py` runs one native task in a disposable project. It opens the public Waveshare OV5693 camera drawing through the actual MCP tool, reads nominal board and hole dimensions from returned pixels and checks the source hash. It never starts another turn in an existing project session. Results and logs are under `validation/visual-reader/`.
