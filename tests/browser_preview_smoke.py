"""Real-browser smoke test for the PlantUML preview page.

The Rust MockHost tests exercise the SDK side only; they cannot catch a blank
preview caused by HTML/CSS/bridge behaviour. This test loads the real
``src/page.html`` in headless Chrome, injects a minimal OpenIDEA bridge, sends
a known 100x40 SVG through the ``rendered`` message and asserts that the image
element actually decodes at that size and that the status becomes success.

It also simulates the restricted permissions policy that blocks the Clipboard
API: ``navigator.clipboard.writeText`` is replaced with a throwing stub, and
the test asserts both copy buttons route through the bridge ``copy`` operation
instead of touching the blocked Web API. Two more scenarios cover the v0.2.0
page features (templates, link import, Copy source, zoom) and the debounced
auto-render toggle.

Usage:
    python tests/browser_preview_smoke.py

Requires an installed Chrome/Edge on Windows, or chromium/google-chrome on
Linux/macOS. Prints ``PASS`` or ``FAIL`` with details and exits non-zero on
failure so it can be wired into CI.
"""

from __future__ import annotations

import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "src" / "page.html"
SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="100" height="40">'
    '<rect width="100" height="40" fill="#4b8bff"/></svg>'
)

BRIDGE = """<script>
window.openidea = {
  _handler: null,
  _sent: [],
  postMessage: function (raw) { this._sent.push(raw); },
  onMessage: function (fn) { this._handler = fn; }
};
// Reproduce the host permissions policy that rejects navigator.clipboard.
Object.defineProperty(navigator, 'clipboard', {
  configurable: true,
  value: {
    writeText: function () {
      window.__clipboardUsed = true;
      return Promise.reject(new Error('Clipboard API blocked by permissions policy'));
    }
  }
});
</script>"""

# Injected immediately before </body>, after the page's own script has run.
DRIVER_TEMPLATE = """<script>
(function () {
  var result = { ok: false, reason: 'not finished' };
  function finish(r) {
    result = r;
    var out = document.createElement('div');
    out.id = 'preview-test-result';
    out.textContent = JSON.stringify(r);
    document.body.appendChild(out);
  }
  try {
    var svg = __SVG__;
    window.openidea._handler(JSON.stringify({ op: 'rendered', svg: svg, shareUrl: 'https://example.test/x' }));
    var img = document.querySelector('#preview img');
    if (!img) { finish({ ok: false, reason: 'no img element in preview' }); return; }
    var verify = function () {
      var status = document.getElementById('status');
      finish({
        ok: img.naturalWidth === 100 && img.naturalHeight === 40
            && status.textContent === 'Diagram rendered.'
            && status.getAttribute('data-error') !== 'true',
        naturalWidth: img.naturalWidth,
        naturalHeight: img.naturalHeight,
        srcPrefix: (img.getAttribute('src') || '').slice(0, 31),
        status: status.textContent,
        statusError: status.getAttribute('data-error')
      });
    };
    if (img.complete && img.naturalWidth > 0) { verify(); }
    else {
      img.addEventListener('load', verify);
      img.addEventListener('error', function () { finish({ ok: false, reason: 'img onerror' }); });
      setTimeout(function () { finish({ ok: false, reason: 'img load timeout' }); }, 4000);
    }
  } catch (e) {
    finish({ ok: false, reason: 'exception', message: String(e) });
  }
})();
</script>"""

# Simulates the permissions-policy failure the reviewer reported: both copy
# buttons must go through the bridge "copy" op, never navigator.clipboard.
COPY_DRIVER_TEMPLATE = """<script>
(function () {
  var result = { ok: false, reason: 'not finished' };
  function finish(r) {
    result = r;
    var out = document.createElement('div');
    out.id = 'copy-test-result';
    out.textContent = JSON.stringify(r);
    document.body.appendChild(out);
  }
  try {
    var svg = __SVG__;
    window.openidea._handler(JSON.stringify({ op: 'rendered', svg: svg, shareUrl: 'https://example.test/x' }));
    window.openidea._sent.length = 0;
    document.getElementById('copySvg').click();
    document.getElementById('copyLink').click();
    var sent = window.openidea._sent.map(function (raw) { try { return JSON.parse(raw); } catch (e) { return {}; } });
    var copyOps = sent.filter(function (m) { return m.op === 'copy'; });
    var svgCopy = copyOps.filter(function (m) { return m.text === svg; });
    var linkCopy = copyOps.filter(function (m) { return m.text === 'https://example.test/x'; });
    var clipUsed = window.__clipboardUsed === true;
    window.openidea._handler(JSON.stringify({ op: 'copied' }));
    var status = document.getElementById('status');
    finish({
      ok: svgCopy.length === 1 && linkCopy.length === 1 && !clipUsed
          && status.textContent === 'Copied to clipboard.'
          && status.getAttribute('data-error') !== 'true',
      copyOpCount: copyOps.length,
      svgCopied: svgCopy.length === 1,
      linkCopied: linkCopy.length === 1,
      clipboardApiUsed: clipUsed,
      status: status.textContent,
      statusError: status.getAttribute('data-error')
    });
  } catch (e) {
    finish({ ok: false, reason: 'exception', message: String(e) });
  }
})();
</script>"""


# Exercises the v0.2.0 UI additions in the real page: template insertion,
# link-import round trip, Copy source via the bridge, and zoom/reset.
FEATURES_DRIVER_TEMPLATE = """<script>
(function () {
  function finish(r) {
    var out = document.createElement('div');
    out.id = 'features-test-result';
    out.textContent = JSON.stringify(r);
    document.body.appendChild(out);
  }
  function sentOps() {
    return window.openidea._sent.map(function (raw) { try { return JSON.parse(raw); } catch (e) { return {}; } });
  }
  try {
    var src = document.getElementById('source');
    document.getElementById('templates').value = 'sequence';
    document.getElementById('insertTemplate').click();
    var templateOk = src.value.indexOf('@startuml') === 0 && src.value.indexOf('User -> API') > 0;

    document.getElementById('importUrl').value = 'https://www.plantuml.com/plantuml/uml/~h414243';
    window.openidea._sent.length = 0;
    document.getElementById('importLink').click();
    var importOps = sentOps().filter(function (m) { return m.op === 'import' && m.url.indexOf('~h414243') > 0; });

    var importedSource = '@startuml\\nImported -> OK\\n@enduml';
    window.openidea._handler(JSON.stringify({ op: 'imported', source: importedSource }));
    var importedOk = src.value === importedSource;

    window.openidea._sent.length = 0;
    document.getElementById('copySource').click();
    var sourceCopied = sentOps().some(function (m) { return m.op === 'copy' && m.text === importedSource; });

    window.openidea._handler(JSON.stringify({ op: 'rendered', svg: __SVG__, shareUrl: 'https://example.test/x' }));
    document.getElementById('zoomIn').click();
    var img = document.querySelector('#preview img');
    var zoomOk = !!img && img.style.width === '125%' && document.getElementById('zoomLabel').textContent === '125%';
    document.getElementById('zoomReset').click();
    var resetOk = document.getElementById('zoomLabel').textContent === '100%' && img.style.width === '';

    finish({
      ok: templateOk && importOps.length === 1 && importedOk && sourceCopied && zoomOk && resetOk,
      templateInserted: templateOk,
      importOpCount: importOps.length,
      sourceRestored: importedOk,
      sourceCopied: sourceCopied,
      zoomApplied: zoomOk,
      zoomReset: resetOk
    });
  } catch (e) {
    finish({ ok: false, reason: 'exception', message: String(e) });
  }
})();
</script>"""

# Auto-render is opt-in and debounced at 800 ms; advance virtual time past it.
AUTO_DRIVER_TEMPLATE = """<script>
(function () {
  function finish(r) {
    var out = document.createElement('div');
    out.id = 'auto-test-result';
    out.textContent = JSON.stringify(r);
    document.body.appendChild(out);
  }
  try {
    var src = document.getElementById('source');
    document.getElementById('autoRender').checked = true;
    src.value = '@startuml\\nA -> B: auto\\n@enduml';
    window.openidea._sent.length = 0;
    src.dispatchEvent(new Event('input', { bubbles: true }));
    setTimeout(function () {
      var renderOps = window.openidea._sent.map(function (raw) {
        try { return JSON.parse(raw); } catch (e) { return {}; }
      }).filter(function (m) { return m.op === 'render'; });
      finish({
        ok: renderOps.length === 1 && renderOps[0].source === src.value,
        renderOpCount: renderOps.length
      });
    }, 1100);
  } catch (e) {
    finish({ ok: false, reason: 'exception', message: String(e) });
  }
})();
</script>"""


def find_chrome() -> str | None:
    candidates = [
        os.environ.get("CHROME_PATH", ""),
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        shutil.which("google-chrome") or "",
        shutil.which("chromium") or "",
        shutil.which("chromium-browser") or "",
    ]
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return candidate
    return None


def build_harness(destination: Path, driver_template: str) -> None:
    page = PAGE.read_text(encoding="utf-8")
    if "<script>" not in page or "</body>" not in page:
        raise RuntimeError("unexpected page.html structure")
    page = page.replace("<script>", BRIDGE + "\n<script>", 1)
    driver = driver_template.replace("__SVG__", json.dumps(SVG))
    page = page.replace("</body>", driver + "\n</body>", 1)
    destination.write_text(page, encoding="utf-8")


def run_browser(chrome: str, harness: Path, profile: Path) -> str:
    cmd = [
        chrome,
        "--headless=new",
        "--disable-gpu",
        "--no-sandbox",
        "--disable-dev-shm-usage",
        "--no-first-run",
        "--no-default-browser-check",
        f"--user-data-dir={profile}",
        "--virtual-time-budget=8000",
        "--dump-dom",
        harness.as_uri(),
    ]
    completed = subprocess.run(
        cmd, capture_output=True, text=True, timeout=90, encoding="utf-8", errors="replace"
    )
    return completed.stdout or ""


SCENARIOS = [
    ("preview-test-result", DRIVER_TEMPLATE, "real browser decoded the 100x40 SVG preview"),
    (
        "copy-test-result",
        COPY_DRIVER_TEMPLATE,
        "copy buttons use the host bridge, not the blocked Clipboard API",
    ),
    (
        "features-test-result",
        FEATURES_DRIVER_TEMPLATE,
        "templates, share-link import, Copy source and zoom work in the real page",
    ),
    (
        "auto-test-result",
        AUTO_DRIVER_TEMPLATE,
        "auto-render fires once after the 800ms debounce",
    ),
]


def main() -> int:
    if not PAGE.is_file():
        print(f"FAIL: page not found: {PAGE}")
        return 1
    chrome = find_chrome()
    if not chrome:
        print("FAIL: no Chrome/Edge binary found")
        return 1

    failed = False
    with tempfile.TemporaryDirectory(prefix="puml-browser-test-") as tmp:
        for index, (marker, driver, label) in enumerate(SCENARIOS):
            harness = Path(tmp) / f"harness-{index}.html"
            build_harness(harness, driver)
            try:
                dom = run_browser(chrome, harness, Path(tmp) / f"profile-{index}")
            except subprocess.TimeoutExpired:
                print(f"FAIL: headless browser timed out ({marker})")
                return 1

            match = re.search(rf'<div id="{marker}">(.*?)</div>', dom, flags=re.S)
            if not match:
                print(f"FAIL: {marker} marker not found")
                return 1
            try:
                result = json.loads(html.unescape(match.group(1)))
            except json.JSONDecodeError as exc:
                print(f"FAIL: cannot parse {marker}: {exc}")
                return 1

            print(f"[{marker}] {json.dumps(result, ensure_ascii=False)}")
            if result.get("ok"):
                print(f"PASS: {label}")
            else:
                print(f"FAIL: {label}")
                failed = True
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
