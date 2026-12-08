"""Phase 1 product-reading upgrade verification against past failed cases."""
import base64
import brotli
import hashlib
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from fab_sync.capability_mcp import WEB_SCHEMA
from fab_sync.public_web import (
    BROWSER_USER_AGENT, MAX_BODY, PublicReader, WebAccessError, decode_content,
)
from fab_sync.url_extract import extract
from fab_sync.url_reader import (
    ReaderSessions, classify_access_issue, options, save_evidence,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
BROWSER_MJS = REPO_ROOT / 'src/fab_sync/url_browser.mjs'


def _run_node_browser_harness(script_body):
    """Execute a real headless Chrome verification using ReadingBrowser directly."""
    script = f"""
import {{ ReadingBrowser }} from {json.dumps(BROWSER_MJS.as_uri())};
{script_body}
"""
    proc = subprocess.run(
        ['node', '--input-type=module', '-e', script],
        capture_output=True, text=True, timeout=45,
    )
    if proc.returncode != 0:
        raise AssertionError(f"Node Chrome harness failed (rc={proc.returncode}):\nSTDOUT: {proc.stdout}\nSTDERR: {proc.stderr}")
    return json.loads(proc.stdout.strip().splitlines()[-1])


class Phase1TransportAndOptionsTests(unittest.TestCase):
    def fake_connection(self, status=200, headers=None, body=b'ok'):
        class Fake:
            requests = []
            def __init__(self, *args): self.body = io.BytesIO(body)
            def request(self, *args, **kwargs): self.requests.append((args, kwargs))
            def getresponse(self): return self
            def getheader(self, key, default=None): return (headers or {}).get(key, default)
            def getheaders(self): return list((headers or {}).items())
            def read1(self, size): return self.body.read(size)
            def close(self): pass
        Fake.status = status
        return Fake

    def test_safe_spa_csrf_and_browser_headers_survive_while_credentials_strip(self):
        fake = self.fake_connection(headers={'Content-Type': 'application/json'}, body=b'{"price":19.99}')
        with patch('fab_sync.public_web.resolve_public', return_value=['8.8.8.8']), \
             patch('fab_sync.public_web.PinnedHTTPSConnection', fake):
            resp = PublicReader().fetch(
                'https://shop.example.org/api/price', 'POST', body=b'{"sku":"24125T23"}',
                headers={
                    'content-type': 'application/json',
                    'x-csrf-token': 'tok-123',
                    'x-shopify-storefront-access-token': 'pub-sf-token',
                    'sec-ch-ua': '"Chromium";v="154"',
                    'sec-fetch-mode': 'cors',
                    'user-agent': 'Mozilla/5.0 (X11; Linux x86_64) HeadlessChrome/154.0.0.0 Safari/537.36',
                    'authorization': 'Bearer secret',
                    'proxy-authorization': 'Basic secret',
                },
            )
        self.assertEqual(resp.body, b'{"price":19.99}')
        sent = fake.requests[0][1]['headers']
        self.assertEqual(sent['x-csrf-token'], 'tok-123')
        self.assertEqual(sent['x-shopify-storefront-access-token'], 'pub-sf-token')
        self.assertEqual(sent['sec-fetch-mode'], 'cors')
        self.assertIn('Chrome/154.0.0.0', sent['User-Agent'])
        self.assertNotIn('HeadlessChrome', sent['User-Agent'])
        self.assertNotIn('authorization', sent)
        self.assertNotIn('proxy-authorization', sent)

    def test_cross_origin_redirect_strips_csrf_and_custom_x_headers(self):
        first = self.fake_connection(302, {'Location': 'https://cdn.other.org/item'})
        second = self.fake_connection(body=b'ok')
        with patch('fab_sync.public_web.resolve_public', return_value=['8.8.8.8']), \
             patch('fab_sync.public_web.PinnedHTTPSConnection', side_effect=[first(), second()]):
            PublicReader().fetch(
                'https://shop.example.org/go', 'GET',
                headers={'cookie': 'sid=1', 'x-csrf-token': 'tok-123', 'requestverificationtoken': 'rvt-1'},
            )
        second_headers = second.requests[0][1]['headers']
        self.assertNotIn('cookie', second_headers)
        self.assertNotIn('x-csrf-token', second_headers)
        self.assertNotIn('requestverificationtoken', second_headers)

    def test_brotli_decompression_works_and_bounds_oversized_payload(self):
        payload = b'{"sku":"1600-0722-0008","price":4.99}' * 20
        compressed = brotli.compress(payload)
        self.assertEqual(decode_content(compressed, 'br'), payload)
        with self.assertRaises(WebAccessError):
            decode_content(compressed[:-4], 'br')
        with self.assertRaises(WebAccessError):
            decode_content(brotli.compress(b'A' * (MAX_BODY + 16)), 'br')

    def test_new_phase1_options_and_schema_validation(self):
        for field in ('element_scope', 'element_filter', 'wait_for_selector', 'wait_ms'):
            self.assertIn(field, WEB_SCHEMA['properties'])
        parsed = options({
            'url': 'https://example.org/item',
            'element_scope': 'main',
            'element_filter': '25 mm',
            'wait_for_selector': '#price',
            'wait_ms': 500,
        })
        self.assertEqual(parsed['element_scope'], 'main')
        self.assertEqual(parsed['element_filter'], '25 mm')
        for bad in (
            {'element_scope': 'sidebar'},
            {'element_filter': '   '},
            {'wait_ms': 6000},
            {'render': 'never', 'screenshot': False, 'wait_ms': 100},
            {'render': 'never', 'screenshot': False, 'wait_for_selector': '#p'},
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                options({'url': 'https://example.org/item', **bad})


class Phase1StaticExtractionTests(unittest.TestCase):
    def test_extracts_json_ld_meta_spec_tables_dl_selected_variants_and_cad_priority(self):
        nav = '<header><nav>' + ''.join(f'<a href="/cat/{i}">Category {i}</a> ' for i in range(180)) + '</nav></header>'
        html = f"""<!doctype html><html><head>
        <title>Pololu - 2267 Stepper Motor</title>
        <meta property="og:title" content="Stepper Motor 2267">
        <meta property="product:price:amount" content="18.95">
        <meta property="product:price:currency" content="USD">
        <script type="application/ld+json">{{
          "@context":"https://schema.org","@type":"Product",
          "name":"Stepper Motor 42x38mm","sku":"2267","mpn":"SY42STH38-1684A",
          "brand":{{"@type":"Brand","name":"SOYO"}},
          "offers":{{"@type":"Offer","price":"18.95","priceCurrency":"USD","availability":"https://schema.org/InStock"}}
        }}</script>
        <script>window.evil = "DO_NOT_LEAK_SCRIPT";</script>
        </head><body>{nav}<main>
          <h1>Stepper Motor 2267</h1>
          <select aria-label="Pack size"><option value="1">1-pack</option><option value="5" selected>5-pack</option></select>
          <table><tr><th>Spec</th><th>Value</th></tr><tr><td>Current/phase</td><td>1.7 A</td></tr><tr><td>Steps/rev</td><td>200</td></tr></table>
          <dl><dt>Shaft diameter</dt><dd>5 mm</dd></dl>
          <a href="/cad/2267.step">Download STEP CAD</a>
        </main></body></html>"""
        res = extract(html, 'https://www.pololu.com/product/2267')
        self.assertNotIn('DO_NOT_LEAK_SCRIPT', res['text'])
        self.assertEqual(res['links'][0]['url'], 'https://www.pololu.com/cad/2267.step')
        self.assertIn('main_text', res)
        self.assertNotIn('Category 0', res['main_text'])
        self.assertIn('Stepper Motor 2267', res['main_text'])
        pd = res['product_data']
        self.assertEqual(pd['json_ld'][0]['sku'], '2267')
        self.assertEqual(pd['json_ld'][0]['offers'][0]['price'], '18.95')
        self.assertEqual(pd['meta']['product:price:amount'], '18.95')
        self.assertEqual(pd['spec_tables'][0]['headers'], ['Spec', 'Value'])
        self.assertIn(['Current/phase', '1.7 A'], pd['spec_tables'][0]['rows'])
        self.assertEqual(pd['spec_lists'][0]['Shaft diameter'], '5 mm')
        self.assertEqual(pd['selected_variants'][0]['value'], '5-pack')


class Phase1PastBlockedCasesTests(unittest.TestCase):
    def test_classifies_all_real_past_blocked_failure_modes(self):
        cases = [
            # Real controller-rack 8020.net / onlinemetals.com / digikey.com Cloudflare 403
            ({'http_status': 403, 'title': 'Just a moment...', 'text': 'Performing security verification', 'url': 'https://8020.net/11-8535.html'},
             'waf_challenge', 'catalog_api_or_browser_snapshot'),
            # Real auto-photo-booth-9 Amazon B0F9WWJTGB 146-byte interstitial
            ({'http_status': 200, 'title': 'Amazon.com', 'text': 'Click the button below to continue shopping\nContinue shopping', 'url': 'https://www.amazon.com/dp/B0F9WWJTGB'},
             'bot_interstitial', 'catalog_api_or_browser_snapshot'),
            # Real auto-photo-booth-9 Walmart Robot or human?
            ({'http_status': 200, 'title': 'Robot or human?', 'text': 'Press & Hold Human Challenge', 'url': 'https://www.walmart.com/blocked?url=xyz'},
             'bot_interstitial', 'catalog_api_or_browser_snapshot'),
            # Real controller-rack McMaster 24125T23 login shell
            ({'http_status': 200, 'title': 'Leveling Caster | McMaster-Carr', 'text': 'BROWSE CATALOG\nTo continue browsing, please log in', 'url': 'https://www.mcmaster.com/24125T23/'},
             'login_required', 'browser_snapshot_or_rfq_draft'),
            # Real controller-rack McMaster WebSocket-only sparse shell
            ({'http_status': 200, 'title': 'McMaster-Carr', 'text': 'BROWSE CATALOG', 'url': 'https://www.mcmaster.com/24125T23/',
              'blocked_requests': [{'reason': 'WebSocket transport is not supported by the public broker.'}]},
             'websocket_required', 'browser_snapshot_or_rfq_draft'),
            # Real auto-photo-booth-9 Hemptique / PrintedSolid 429
            ({'http_status': 429, 'title': '', 'text': 'Too many requests', 'url': 'https://www.printedsolid.com/collections/bf26'},
             'rate_limited', 'wait_retry_after'),
        ]
        for payload, expected_issue, expected_route in cases:
            with self.subTest(url=payload['url']):
                issue, route, detail = classify_access_issue(payload)
                self.assertEqual(issue, expected_issue)
                self.assertEqual(route, expected_route)
                self.assertTrue(detail)

    def test_domain_backoff_stops_hammering_blocked_host_after_limit(self):
        sessions = ReaderSessions(block_limit=3)
        try:
            for i in range(1, 4):
                res = {'http_status': 403, 'title': 'Just a moment...', 'text': 'Just a moment...', 'url': f'https://8020.net/part-{i}.html'}
                sessions._record_access_issue(res)
                self.assertEqual(res['access_issue'], 'waf_challenge')
                self.assertEqual(res['domain_block_history']['count'], i)
            with self.assertRaisesRegex(WebAccessError, 'repeatedly returned waf_challenge'):
                sessions._check_domain_backoff('https://8020.net/part-4.html')
            # Different host is unaffected
            sessions._check_domain_backoff('https://www.pololu.com/product/2267')
        finally:
            sessions.close()

    def test_save_evidence_persists_engineering_downloads_and_strips_base64(self):
        step_bytes = b'ISO-10303-21;\nHEADER;\nENDSEC;\nDATA;\nENDSEC;\nEND-ISO-10303-21;\n'
        sha = hashlib.sha256(step_bytes).hexdigest()
        result = {
            'url': 'https://www.servocity.com/1600-0722-0008/',
            'kind': 'html',
            'text': 'Bearing page',
            'downloads': [{
                'filename': '1600-0722-0008.step',
                'suggested_filename': '1600-0722-0008.step',
                'url': 'https://www.servocity.com/cad/1600-0722-0008.step',
                'bytes': len(step_bytes),
                'sha256': sha,
                'content_base64': base64.b64encode(step_bytes).decode(),
            }],
        }
        with tempfile.TemporaryDirectory() as tmp:
            save_evidence(tmp, result)
            dl = result['downloads'][0]
            self.assertNotIn('content_base64', dl)
            self.assertTrue(Path(dl['download_path']).is_file())
            self.assertEqual(Path(dl['download_path']).read_bytes(), step_bytes)
            saved_json = json.loads(Path(result['evidence_path']).read_text())
            self.assertNotIn('content_base64', saved_json['downloads'][0])


class Phase1RealChromePastFailureTests(unittest.TestCase):
    """Run real Playwright Chrome via url_browser.mjs against past failure reproductions."""

    def test_amazon_mega_menu_variant_selection_and_shadow_dom_in_real_chrome(self):
        out = _run_node_browser_harness(r"""
const nav = '<header id="navbar"><nav>' + Array.from({length: 175}, (_, i) => `<a href="/dept/${i}">Department ${i}</a>`).join(' ') + '</nav></header>';
const html = `<!doctype html><html><head>
<title>Amazon.com: Uxcell 304 Stainless Dowel Pins</title>
<script type="application/ld+json">{"@context":"https://schema.org","@type":"Product","name":"Uxcell Stainless Dowel Pins 20-Pack","sku":"B0F3JQCP7P","offers":{"@type":"Offer","price":"9.99","priceCurrency":"USD","availability":"https://schema.org/InStock"}}</script>
</head><body>${nav}
<div id="dp">
  <h1>Uxcell 304 Stainless Dowel Pins</h1>
  <div id="variation_size_name" role="radiogroup" aria-label="Size">
    <span class="a-form-label">Size:</span><span class="selection">M8 x 25 mm (20-Pack)</span>
    <button role="radio" aria-checked="false">M8 x 22 mm</button>
    <button role="radio" aria-checked="true" class="swatchSelect">M8 x 25 mm (20-Pack)</button>
    <button role="radio" aria-checked="false">M8 x 30 mm</button>
  </div>
  <select aria-label="Quantity"><option value="1" selected>1</option><option value="2">2</option></select>
  <table><tr><th>Material</th><th>304 Stainless Steel</th></tr><tr><th>Diameter</th><th>8 mm</th></tr><tr><th>Length</th><th>25 mm</th></tr></table>
  <div id="shadow-host"></div>
  <div id="live-price">Loading...</div>
</div>
<script>
const host = document.getElementById('shadow-host');
const sr = host.attachShadow({mode: 'open'});
sr.innerHTML = '<p>Shadow Spec: Tolerance +0.00/-0.02 mm</p><button id="shadow-btn" aria-pressed="true">Metric Spec Sheet</button>';
setTimeout(() => {
  fetch('https://www.amazon.com/api/live-price', {method:'POST', headers:{'content-type':'application/json','x-csrf-token':'abc'}, body:'{"asin":"B0F3JQCP7P"}'})
    .then(r => r.text())
    .then(t => { document.getElementById('live-price').innerHTML = '<span id="hydrated-price">' + t + '</span>'; });
}, 200);
</script></body></html>`;

const seenHeaders = [];
const fetchPublic = async (url, method, extra) => {
  if (url.endsWith('/api/live-price')) {
    seenHeaders.push(extra?.headers || {});
    return { url, status: 200, headers: {'content-type':'text/plain'}, body: Buffer.from('$9.99 Prime Arrives Dec 9 to 94110').toString('base64') };
  }
  return { url, status: 200, headers: {'content-type':'text/html'}, body: Buffer.from(html).toString('base64') };
};
const b = new ReadingBrowser(fetchPublic);
await b.start(1);
b.active = true;
await b.page.goto('https://www.amazon.com/dp/B0F3JQCP7P', {waitUntil: 'domcontentloaded'});
const rMain = await b.inspect({screenshot: false, element_scope: 'main', wait_for_selector: '#hydrated-price'});
const rFilt = await b.inspect({screenshot: false, element_scope: 'main', element_filter: '25 mm'});
await b.close();
console.log(JSON.stringify({
  first5: rMain.elements.slice(0, 6).map(e => ({tag: e.tag, name: e.name, in_main: e.in_main, aria_checked: e.aria_checked, aria_pressed: e.aria_pressed, selected_label: e.selected_label})),
  filtered: rFilt.elements.map(e => ({name: e.name, aria_checked: e.aria_checked})),
  product_data: rMain.product_data,
  has_shadow_text: rMain.text.includes('Tolerance +0.00/-0.02 mm'),
  has_hydrated: rMain.text.includes('$9.99 Prime Arrives Dec 9 to 94110'),
  wait_found: rMain.load_state.wait_for_selector_found,
  main_text_strips_nav: !rMain.main_text.includes('Department 0') && rMain.main_text.includes('Uxcell 304 Stainless'),
  csrf_seen: seenHeaders[0]?.['x-csrf-token'] === 'abc',
}));
""")
        self.assertTrue(out['has_hydrated'])
        self.assertTrue(out['wait_found'])
        self.assertTrue(out['csrf_seen'])
        self.assertTrue(out['has_shadow_text'])
        self.assertTrue(out['main_text_strips_nav'])
        # Product controls & Shadow DOM button appear in first elements ahead of 175 nav links!
        names = [e['name'] for e in out['first5']]
        self.assertTrue(any('M8 x 25 mm' in n for n in names), names)
        self.assertTrue(any('Metric Spec Sheet' in n for n in names), names)
        # Selected variant state is explicitly exposed
        self.assertEqual(out['filtered'][0]['aria_checked'], 'true')
        variants = out['product_data']['selected_variants']
        self.assertTrue(any('M8 x 25 mm' in v['value'] for v in variants), variants)
        self.assertEqual(out['product_data']['json_ld'][0]['sku'], 'B0F3JQCP7P')
        self.assertIn(['Length', '25 mm'], out['product_data']['spec_tables'][0]['rows'])

    def test_servocity_cad_step_download_allowed_and_exe_blocked_in_real_chrome(self):
        out = _run_node_browser_harness(r"""
const stepData = 'ISO-10303-21;\n/* 1600-0722-0008 bearing */\nEND-ISO-10303-21;\n';
const html = `<!doctype html><html><head><title>ServoCity 1600-0722-0008 Bearing</title></head><body><main>
  <h1>608 Bearing</h1>
  <a id="dl-step" href="/cad/1600-0722-0008.step" download="1600-0722-0008.step">Download STEP CAD</a>
  <a id="dl-exe" href="/bad/installer.exe" download="installer.exe">Unsafe Executable</a>
</main></body></html>`;
const fetchPublic = async (url) => {
  if (url.endsWith('.step')) return { url, status: 200, headers: {'content-type':'application/octet-stream','content-disposition':'attachment; filename="1600-0722-0008.step"'}, body: Buffer.from(stepData).toString('base64') };
  if (url.endsWith('.exe')) return { url, status: 200, headers: {'content-type':'application/octet-stream','content-disposition':'attachment; filename="installer.exe"'}, body: Buffer.from('MZfake').toString('base64') };
  return { url, status: 200, headers: {'content-type':'text/html'}, body: Buffer.from(html).toString('base64') };
};
const b = new ReadingBrowser(fetchPublic);
await b.start(1);
b.active = true;
await b.page.goto('https://www.servocity.com/bearing/', {waitUntil: 'domcontentloaded'});
const r1 = await b.inspect({screenshot: false});
const stepBtn = r1.elements.find(e => e.name.includes('Download STEP'));
await b.interact({kind: 'click', element_id: stepBtn.element_id});
const r2 = await b.inspect({screenshot: false});
const exeBtn = r2.elements.find(e => e.name.includes('Unsafe Executable'));
await b.interact({kind: 'click', element_id: exeBtn.element_id});
const r3 = await b.inspect({screenshot: false});
await b.close();
console.log(JSON.stringify({
  step_downloads: r2.downloads.map(d => ({filename: d.filename, bytes: d.bytes, sha256: d.sha256, decoded: Buffer.from(d.content_base64, 'base64').toString()})),
  exe_downloads: r3.downloads || [],
  blocked: b.blocked,
}));
""")
        self.assertEqual(len(out['step_downloads']), 1)
        self.assertEqual(out['step_downloads'][0]['filename'], '1600-0722-0008.step')
        self.assertIn('1600-0722-0008 bearing', out['step_downloads'][0]['decoded'])
        self.assertEqual(out['exe_downloads'], [])
        self.assertTrue(any('Blocked unsupported' in b.get('reason', '') for b in out['blocked']), out['blocked'])


if __name__ == '__main__':
    unittest.main()
