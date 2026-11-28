#!/usr/bin/env python3
"""Screenshot a chosen PhoneBox panel page through Chrome DevTools Protocol.

The panel always opens on the page the phone last used, so a plain headless
screenshot cannot select a page. This launches headless Chrome with its own
debug port, boots /panel/, clicks the page dot for the wanted page, waits for
the widgets to paint and writes a PNG. Nothing on the live panel is changed.

Usage: panelshot.py <page-id-or-index> [out.png] [WIDTHxHEIGHT]
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request

import websocket

PORT = 9391
URL = "http://127.0.0.1:8765/panel/"


def http(path):
    with urllib.request.urlopen(f"http://127.0.0.1:{PORT}{path}", timeout=10) as r:
        return json.load(r)


class CDP:
    def __init__(self, ws_url):
        self.ws = websocket.create_connection(ws_url, timeout=30)
        self.id = 0

    def call(self, method, **params):
        self.id += 1
        self.ws.send(json.dumps({"id": self.id, "method": method, "params": params}))
        while True:
            msg = json.loads(self.ws.recv())
            if msg.get("id") == self.id:
                if "error" in msg:
                    raise RuntimeError(f"{method}: {msg['error']}")
                return msg.get("result", {})

    def js(self, expr):
        r = self.call("Runtime.evaluate", expression=expr, returnByValue=True, awaitPromise=True)
        return r.get("result", {}).get("value")


def main():
    target = sys.argv[1] if len(sys.argv) > 1 else "0"
    out = sys.argv[2] if len(sys.argv) > 2 else f"panel-p{target}.png"
    size = sys.argv[3] if len(sys.argv) > 3 else "2400x1080"
    w, h = (int(x) for x in size.split("x"))

    profile = tempfile.mkdtemp(prefix="chrome-cdp-")
    proc = subprocess.Popen(
        ["google-chrome", "--headless=new", "--no-sandbox", "--disable-gpu",
         "--hide-scrollbars", f"--user-data-dir={profile}",
         f"--remote-debugging-port={PORT}", "--remote-allow-origins=*",
         f"--window-size={w},{h}", "about:blank"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(60):
            try:
                http("/json/version")
                break
            except Exception:
                time.sleep(0.5)
        tabs = [t for t in http("/json/list") if t["type"] == "page"]
        cdp = CDP(tabs[0]["webSocketDebuggerUrl"])
        cdp.call("Page.enable")
        cdp.call("Emulation.setDeviceMetricsOverride", width=w, height=h,
                 deviceScaleFactor=1, mobile=False)
        cdp.call("Page.navigate", url=URL)
        time.sleep(4)

        # the page dots are the panel's own navigation
        dots = cdp.js("document.querySelectorAll('.dot').length") or 0
        titles = cdp.js("Array.from(document.querySelectorAll('.dot')).map(d => d.getAttribute('title') || d.textContent.trim())")
        print(f"dots={dots} titles={titles}")
        if target.isdigit():
            idx = int(target)
            if idx >= dots:
                raise SystemExit(f"page index {idx} out of range (0..{dots-1})")
            cdp.js(f"document.querySelectorAll('.dot')[{idx}].click()")
        else:
            idx = cdp.js(
                "(() => { const d = Array.from(document.querySelectorAll('.dot'));"
                f" const i = d.findIndex(x => ((x.getAttribute('title')||x.textContent)||'').toLowerCase().includes('{target.lower()}'));"
                " if (i >= 0) { d[i].click(); return i; } return -1; })()")
            if idx is None or idx < 0:
                raise SystemExit(f"no page matching {target!r}; titles={titles}")
            print(f"clicked page index {idx}")
        time.sleep(3)
        png = cdp.call("Page.captureScreenshot", format="png")["data"]
        import base64
        with open(out, "wb") as f:
            f.write(base64.b64decode(png))
        print(f"{out} ({os.path.getsize(out)//1024} KB)")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
        shutil.rmtree(profile, ignore_errors=True)


if __name__ == "__main__":
    main()