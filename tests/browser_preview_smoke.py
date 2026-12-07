"""Real-browser smoke test for the PlantUML preview page.

The Rust MockHost tests exercise the SDK side only; they cannot catch a blank
preview caused by HTML/CSS/bridge behaviour. This test loads the real
``src/page.html`` in headless Chrome, injects a minimal OpenIDEA bridge, sends
a known 100x40 SVG through the ``rendered`` message and asserts that the image
element actually decodes at that size and that the status becomes success.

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
  postMessage: function () {},
  onMessage: function (fn) { this._handler = fn; }
};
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


def build_harness(destination: Path) -> None:
    page = PAGE.read_text(encoding="utf-8")
    if "<script>" not in page or "</body>" not in page:
        raise RuntimeError("unexpected page.html structure")
    page = page.replace("<script>", BRIDGE + "\n<script>", 1)
    driver = DRIVER_TEMPLATE.replace("__SVG__", json.dumps(SVG))
    page = page.replace("</body>", driver + "\n</body>", 1)
    destination.write_text(page, encoding="utf-8")


def main() -> int:
    if not PAGE.is_file():
        print(f"FAIL: page not found: {PAGE}")
        return 1
    chrome = find_chrome()
    if not chrome:
        print("FAIL: no Chrome/Edge binary found")
        return 1

    with tempfile.TemporaryDirectory(prefix="puml-browser-test-") as tmp:
        harness = Path(tmp) / "harness.html"
        build_harness(harness)
        profile = Path(tmp) / "profile"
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
        try:
            completed = subprocess.run(
                cmd, capture_output=True, text=True, timeout=90, encoding="utf-8", errors="replace"
            )
        except subprocess.TimeoutExpired:
            print("FAIL: headless browser timed out")
            return 1

        dom = completed.stdout or ""
        match = re.search(
            r'<div id="preview-test-result">(.*?)</div>', dom, flags=re.S
        )
        if not match:
            print("FAIL: test result marker not found; browser stderr:")
            print((completed.stderr or "")[-1500:])
            return 1
        try:
            result = json.loads(html.unescape(match.group(1)))
        except json.JSONDecodeError as exc:
            print(f"FAIL: cannot parse result: {exc}")
            return 1

        print(json.dumps(result, ensure_ascii=False, indent=2))
        if result.get("ok"):
            print("PASS: real browser decoded the 100x40 SVG preview")
            return 0
        print("FAIL: preview did not render as expected")
        return 1


if __name__ == "__main__":
    sys.exit(main())
