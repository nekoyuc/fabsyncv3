Vendored browser libraries from the npm registry; no runtime network requests.
Tarball integrity verified against registry SHA512.
Markdown-it: MIT. Highlight.js: BSD-3-Clause. See adjacent licenses.
Model viewer: Three.js and its bundled fflate dependency, both MIT.

markdown-it.min.js: markdown-it@15.0.2, SHA256 635972b985228e8af9f0143647c68616b7a3bb09f6946e7e4a52e43dcf5e7be5
markdown-it.LICENSE: markdown-it@15.0.2, SHA256 792c48c5a849a15fdf9e37e8bcf9e6d1dd13b32b46c642a748a0a46a9919d473
highlight.min.js: @highlightjs/cdn-assets@11.12.0, SHA256 8ab71eb09c51f501e5e25157d9cff100e46cc29bcbfc744d0b746d451fca7f53
highlight.LICENSE: @highlightjs/cdn-assets@11.12.0, SHA256 6c081431591d9df696c82dc598fe1423765b8a299b200ed00b281afd0f64c490

model-viewer.min.js: tree-shaken Three.js@0.186.1, including OrbitControls,
STLLoader, OBJLoader, GLTFLoader and ThreeMFLoader (bundled fflate@0.8.2).
SHA256 a16b18246c367c7b1147a48f4b947593223bdcd666660fdb141d881e3b47c505
three.LICENSE: SHA256 8b378ebe60e2fe500158cb0ac71cb5e8b7d92953c2abcc63a0eb90499653b5bc
fflate.LICENSE: SHA256 805f6cb28bb8b6d3a0badd83c93bccd9671fa01a3b4b92b7042b0743325ac243
Three.js tarball integrity: sha512-blFeqb49wRCSGUGj7gtpfnSGHy2lwDk94RhUmS1c/hTby70kvChbWpkJ4Pm1390LqzzvTmzgXKHPEafJwCb8jA==
fflate tarball integrity: sha512-cPJU47OaAoCbg0pBvzsgpTPhmhqI5eJjh/JIu8tPj5q+T7iLvW/JAYUqmE7KOB4R1ZyEhzBaIQpQpardBF5z8A==

To rebuild (optional; Node is not required by the web server):
  npm install --prefix /tmp/fabsync-model-viewer-build --ignore-scripts --save-exact three@0.186.1 esbuild@0.25.12 fflate@0.8.2
  node scripts/build-model-viewer.mjs /tmp/fabsync-model-viewer-build/node_modules
Run from the repository root. The script checks dependency versions and prints bundle hashes.

Anton (Google Fonts), SIL Open Font License 1.1.
Source: https://github.com/google/fonts/tree/main/ofl/anton
Anton-Regular.ttf subset to Latin and punctuation, converted to WOFF2 with fontTools,
and embedded in app.js for buffer-backed FontFace loading. License in anton.OFL.txt.
