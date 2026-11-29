"""Automated CDP screenshot capture for PropMatch AI Final UI Correction."""

from __future__ import annotations

import asyncio
import base64
import json
import subprocess
import time
import urllib.request
from pathlib import Path
import websockets

ARTIFACT_DIR = Path(r"C:\Users\Gowtham\.gemini\antigravity\brain\eb6a2647-7792-4901-aedd-e88d8e4715bc")
LOCAL_DIR = Path("docs/screenshots")
EDGE_EXE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
CDP_PORT = 9226


async def send_cdp(ws, method: str, params: dict | None = None) -> dict:
    msg_id = int(time.time() * 1000) % 10000000
    payload = {"id": msg_id, "method": method, "params": params or {}}
    await ws.send(json.dumps(payload))
    while True:
        raw = await ws.recv()
        resp = json.loads(raw)
        if resp.get("id") == msg_id:
            return resp.get("result", {})


async def capture_corrections():
    LOCAL_DIR.mkdir(parents=True, exist_ok=True)
    ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)

    req = urllib.request.Request("http://localhost:8000/api/users/anonymous", method="POST", data=b"")
    with urllib.request.urlopen(req) as resp:
        user_id = json.loads(resp.read().decode())["user_id"]

    for pid, sig in [("pm-dxb-008", "like"), ("pm-dxb-006", "save"), ("pm-rent-010", "save"), ("pm-rent-004", "save")]:
        fb_req = urllib.request.Request(
            "http://localhost:8000/api/feedback",
            method="POST",
            headers={"Content-Type": "application/json"},
            data=json.dumps({"user_id": user_id, "property_id": pid, "signal": sig}).encode(),
        )
        with urllib.request.urlopen(fb_req) as resp:
            resp.read()

    browser_proc = subprocess.Popen(
        [
            EDGE_EXE,
            f"--remote-debugging-port={CDP_PORT}",
            "--headless=new",
            "--disable-gpu",
            "--no-first-run",
            "--no-default-browser-check",
            "about:blank",
        ]
    )

    try:
        for _ in range(25):
            try:
                with urllib.request.urlopen(f"http://localhost:{CDP_PORT}/json/version") as resp:
                    if json.loads(resp.read().decode()).get("Browser"):
                        break
            except Exception:
                time.sleep(0.3)

        with urllib.request.urlopen(f"http://localhost:{CDP_PORT}/json/list") as resp:
            targets = json.loads(resp.read().decode())
            page_target = next(t for t in targets if t.get("type") == "page")
            page_ws_url = page_target["webSocketDebuggerUrl"]

        async with websockets.connect(page_ws_url, max_size=20 * 1024 * 1024) as ws:
            await send_cdp(ws, "Page.enable")
            await send_cdp(ws, "Runtime.enable")

            async def snap(
                name: str,
                url: str,
                width: int = 1680,
                height: int = 950,
                is_mobile: bool = False,
                scale: float = 1.0,
                setup_js: str | None = None,
                post_js: str | None = None,
                wait_selector: str | None = None,
            ):
                await send_cdp(
                    ws,
                    "Emulation.setDeviceMetricsOverride",
                    {"width": width, "height": height, "deviceScaleFactor": scale, "mobile": is_mobile},
                )
                await send_cdp(ws, "Page.navigate", {"url": "http://localhost:5173/"})
                await asyncio.sleep(0.8)
                await send_cdp(
                    ws,
                    "Runtime.evaluate",
                    {
                        "expression": "document.documentElement.classList.remove('dark'); document.documentElement.classList.add('light'); localStorage.setItem('propmatch_theme', 'light');"
                    },
                )
                if setup_js:
                    await send_cdp(ws, "Runtime.evaluate", {"expression": setup_js})

                await send_cdp(ws, "Page.navigate", {"url": url})
                await asyncio.sleep(1.5)
                if post_js:
                    await send_cdp(ws, "Runtime.evaluate", {"expression": post_js})
                    await asyncio.sleep(1.2)

                if wait_selector:
                    for _ in range(25):
                        check = await send_cdp(
                            ws,
                            "Runtime.evaluate",
                            {"expression": f"Boolean(document.querySelector('{wait_selector}'))"},
                        )
                        if check.get("result", {}).get("value") is True:
                            break
                        await asyncio.sleep(0.4)

                await asyncio.sleep(1.2)
                res = await send_cdp(
                    ws,
                    "Page.captureScreenshot",
                    {"format": "png", "captureBeyondViewport": False},
                )
                img_data = base64.b64decode(res["data"])
                (LOCAL_DIR / name).write_bytes(img_data)
                (ARTIFACT_DIR / name).write_bytes(img_data)
                print(f"Saved {name} ({len(img_data)} bytes)")

            # 1. Full-Width Homepage (1680x950)
            await snap("corr_1_homepage.png", "http://localhost:5173/", wait_selector="article")

            # 2. Buy Recommendations (Minimal Cards, Full-Width 4-col)
            await snap(
                "corr_2_buy_recommendations.png",
                "http://localhost:5173/recommendations",
                setup_js=f"localStorage.setItem('propmatch_anonymous_user_id', '{user_id}');",
                post_js="const b = Array.from(document.querySelectorAll('button')).find(x => x.textContent.includes('For Sale')); if (b) b.click();",
                wait_selector="article",
            )

            # 3. Rent Recommendations (Minimal Cards, Full-Width 4-col)
            await snap(
                "corr_3_rent_recommendations.png",
                "http://localhost:5173/recommendations",
                setup_js=f"localStorage.setItem('propmatch_anonymous_user_id', '{user_id}');",
                post_js="const b = Array.from(document.querySelectorAll('button')).find(x => x.textContent.includes('For Rent')); if (b) b.click();",
                wait_selector="article",
            )

            # 4. Saved Properties
            await snap(
                "corr_4_saved_properties.png",
                "http://localhost:5173/saved",
                setup_js="""
                localStorage.setItem('propmatch_feedback_map', JSON.stringify({
                  'pm-dxb-006': { reaction: null, bookmark: 'save' },
                  'pm-rent-010': { reaction: null, bookmark: 'save' },
                  'pm-rent-004': { reaction: null, bookmark: 'save' }
                }));
                """,
                wait_selector="article",
            )

            # 5. Comparison Page
            await snap(
                "corr_5_comparison.png",
                "http://localhost:5173/compare",
                setup_js="""
                localStorage.setItem('propmatch_compare_ids', JSON.stringify(['pm-dxb-001', 'pm-dxb-006', 'pm-dxb-008']));
                localStorage.setItem('propmatch_compare_purpose', 'buy');
                """,
                wait_selector="table",
            )

            # 6. Mobile Property Listings
            await snap(
                "corr_6_mobile_listings.png",
                "http://localhost:5173/search?purpose=rent",
                width=390,
                height=844,
                is_mobile=True,
                scale=2.0,
                wait_selector="article",
            )

        print("All 6 correction screenshots captured!")
    finally:
        browser_proc.terminate()
        try:
            browser_proc.wait(timeout=3)
        except Exception:
            browser_proc.kill()


if __name__ == "__main__":
    asyncio.run(capture_corrections())
