"""Screenshot the Streamlit app for the report (input screen + stage table after a run on the bundled sample).

Start the app first:  streamlit run streamlit_app.py --server.headless true --server.port 8599
Then:                 python scripts/report/capture_ui.py [url] [assets_dir]

Needs Google Chrome and the `websockets` package. Screenshots are cropped to page elements (the input
cards and the pipeline-steps table), so they leave out the page header and survive layout changes.
"""

import asyncio
import base64
import json
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

import websockets
from PIL import Image, ImageChops

ROOT = Path(__file__).resolve().parents[2]
URL = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8599"
OUT = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "docs" / "report" / "assets"
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
PORT = 9333
WIDTH, HEIGHT = 1440, 1000


class Page:
    def __init__(self, ws):
        self.ws, self.n = ws, 0

    async def cmd(self, method, **params):
        self.n += 1
        await self.ws.send(json.dumps({"id": self.n, "method": method, "params": params}))
        while True:
            msg = json.loads(await self.ws.recv())
            if msg.get("id") == self.n:
                return msg.get("result", {})

    async def js(self, expr):
        r = await self.cmd("Runtime.evaluate", expression=expr, returnByValue=True, awaitPromise=True)
        return r.get("result", {}).get("value")

    async def shot(self, full=False) -> Image.Image:
        if full:
            h = await self.js("Math.max(...[...document.querySelectorAll('[data-testid=stMain], [data-testid=stAppViewContainer]')]"
                              ".map(e => e.scrollHeight), document.body.scrollHeight)")
            await self.cmd("Emulation.setDeviceMetricsOverride", width=WIDTH, height=int(h), deviceScaleFactor=1, mobile=False)
            await asyncio.sleep(2)
        r = await self.cmd("Page.captureScreenshot", format="png")
        await self.cmd("Emulation.setDeviceMetricsOverride", width=WIDTH, height=HEIGHT, deviceScaleFactor=1, mobile=False)
        tmp = Path(tempfile.gettempdir()) / "capture_ui.png"
        tmp.write_bytes(base64.b64decode(r["data"]))
        return Image.open(tmp).convert("RGB")


def trim_bottom(im: Image.Image) -> Image.Image:
    bbox = ImageChops.difference(im, Image.new("RGB", im.size, (255, 255, 255))).getbbox()
    return im.crop((0, 0, im.width, min(im.height, bbox[3] + 20))) if bbox else im


async def element_shot(p: Page, selector: str, pad: int = 8) -> Image.Image:
    """Screenshot one element by its bounding box (layout-independent, unlike fixed crops)."""
    box = await p.js(f"(() => {{ const e = document.querySelector({json.dumps(selector)}); if (!e) return null;"
                     " e.scrollIntoView({block: 'start'}); const r = e.getBoundingClientRect();"
                     " return [r.x, r.y + window.scrollY, r.width, r.height]; })()")
    if not box:
        raise SystemExit(f"Element not found for screenshot: {selector}")
    x, y, w, h = box
    r = await p.cmd("Page.captureScreenshot", format="png", captureBeyondViewport=True,
                    clip={"x": max(0, x - pad), "y": max(0, y - pad), "width": w + 2 * pad, "height": h + 2 * pad, "scale": 1})
    tmp = Path(tempfile.gettempdir()) / "capture_ui_element.png"
    tmp.write_bytes(base64.b64decode(r["data"]))
    return Image.open(tmp).convert("RGB")


async def wait_for(p: Page, expr: str, seconds: int) -> None:
    for _ in range(seconds):
        await asyncio.sleep(1)
        if await p.js(expr):
            return
    raise SystemExit(f"Timed out waiting for: {expr}")


async def capture(ws_url: str) -> None:
    async with websockets.connect(ws_url, max_size=2**28) as ws:
        p = Page(ws)
        await p.cmd("Page.enable")
        await p.cmd("Emulation.setDeviceMetricsOverride", width=WIDTH, height=HEIGHT, deviceScaleFactor=1, mobile=False)
        await p.cmd("Page.navigate", url=URL)
        analyse = "[...document.querySelectorAll('button')].find(b => b.innerText.includes('Analyse video'))"
        await wait_for(p, f"!!{analyse}", 60)
        await asyncio.sleep(3)
        # Input step: the source cards and the selected video's metadata.
        (await element_shot(p, ".st-key-tn_source")).save(OUT / "c_input.png")
        await p.js(f"{analyse}.click()")
        # The run is finished once the page offers its results (shown after the loader film completes).
        view = "[...document.querySelectorAll('a')].find(a => a.innerText.includes('View results'))"
        await wait_for(p, f"!!{view} && !document.documentElement.classList.contains('tn-film-playing')", 240)
        await asyncio.sleep(3)
        await p.js(f"{view}.click()")
        await wait_for(p, "[...document.querySelectorAll('[role=tab]')].some(t => t.innerText.includes('Technical details'))", 60)
        await p.js("[...document.querySelectorAll('[role=tab]')].find(t => t.innerText.includes('Technical details')).click()")
        await asyncio.sleep(3)
        # Pipeline stage table (first dataframe in the Technical details tab).
        trim_bottom(await element_shot(p, "[role=tabpanel]:not([hidden]) [data-testid=stDataFrame]")).save(OUT / "c_stages.png")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    profile = Path(tempfile.mkdtemp(prefix="capture_ui_"))
    chrome = subprocess.Popen([CHROME, "--headless=new", f"--remote-debugging-port={PORT}", f"--user-data-dir={profile}",
                               f"--window-size={WIDTH},{HEIGHT}", "--hide-scrollbars", "--no-first-run", "about:blank"])
    try:
        for _ in range(50):
            try:
                tabs = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json").read())
                page = next(t for t in tabs if t["type"] == "page")
                break
            except Exception:  # noqa: BLE001 — Chrome is still starting
                time.sleep(0.3)
        else:
            raise SystemExit("Chrome DevTools did not start")
        asyncio.run(capture(page["webSocketDebuggerUrl"]))
        print(f"screenshots written to {OUT}")
    finally:
        chrome.terminate()


if __name__ == "__main__":
    main()
