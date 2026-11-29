"""Automated CDP screenshot capture for PropMatch AI Stage 7 AI Assistant experience."""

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
CDP_PORT = 9224


async def send_cdp(ws, method: str, params: dict | None = None) -> dict:
    msg_id = int(time.time() * 1000) % 10000000
    payload = {"id": msg_id, "method": method, "params": params or {}}
    await ws.send(json.dumps(payload))
    while True:
        raw = await ws.recv()
        resp = json.loads(raw)
        if resp.get("id") == msg_id:
            return resp.get("result", {})


async def capture_stage7():
    LOCAL_DIR.mkdir(parents=True, exist_ok=True)
    ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)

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
            await send_cdp(
                ws,
                "Emulation.setDeviceMetricsOverride",
                {"width": 1440, "height": 900, "deviceScaleFactor": 1.0, "mobile": False},
            )

            # Set light theme & rent scope on origin
            await send_cdp(ws, "Page.navigate", {"url": "http://localhost:5173/"})
            await asyncio.sleep(1.0)
            await send_cdp(
                ws,
                "Runtime.evaluate",
                {
                    "expression": """
                    localStorage.setItem('propmatch_theme', 'light');
                    localStorage.setItem('propmatch_active_purpose', 'rent');
                    sessionStorage.removeItem('propmatch_assistant_turns');
                    """
                },
            )

            await send_cdp(
                ws,
                "Page.navigate",
                {"url": "http://localhost:5173/assistant?propertyId=pm-rent-010"},
            )
            await asyncio.sleep(1.5)

            # Click starter question or submit a live question
            await send_cdp(
                ws,
                "Runtime.evaluate",
                {
                    "expression": """
                    const btn = Array.from(document.querySelectorAll('button')).find(b => b.textContent.includes('What are the lease terms'));
                    if (btn) btn.click();
                    """
                },
            )

            # Wait for assistant response with citation pill or grounding badge
            for _ in range(90):
                check = await send_cdp(
                    ws,
                    "Runtime.evaluate",
                    {
                        "expression": """
                        document.body.innerText.includes('Verified Grounded Response') ||
                        document.body.innerText.includes('Deterministic Grounded Fallback') ||
                        document.body.innerText.includes('Abstained')
                        """
                    },
                )
                if check.get("result", {}).get("value") is True:
                    break
                await asyncio.sleep(0.5)

            await asyncio.sleep(1.0)
            res1 = await send_cdp(
                ws,
                "Page.captureScreenshot",
                {"format": "png", "captureBeyondViewport": False},
            )
            img1 = base64.b64decode(res1["data"])
            (LOCAL_DIR / "stage7_1_assistant_multiturn.png").write_bytes(img1)
            (ARTIFACT_DIR / "stage7_1_assistant_multiturn.png").write_bytes(img1)
            print(f"Saved stage7_1_assistant_multiturn.png ({len(img1)} bytes)")

            # Open Source Drawer by clicking [S1]
            await send_cdp(
                ws,
                "Runtime.evaluate",
                {
                    "expression": """
                    const citeBtn = Array.from(document.querySelectorAll('button')).find(b => b.textContent.includes('[S1]'));
                    if (citeBtn) citeBtn.click();
                    """
                },
            )
            await asyncio.sleep(1.5)
            res2 = await send_cdp(
                ws,
                "Page.captureScreenshot",
                {"format": "png", "captureBeyondViewport": False},
            )
            img2 = base64.b64decode(res2["data"])
            (LOCAL_DIR / "stage7_2_assistant_source_drawer.png").write_bytes(img2)
            (ARTIFACT_DIR / "stage7_2_assistant_source_drawer.png").write_bytes(img2)
            print(f"Saved stage7_2_assistant_source_drawer.png ({len(img2)} bytes)")

    finally:
        browser_proc.terminate()
        try:
            browser_proc.wait(timeout=3)
        except Exception:
            browser_proc.kill()


if __name__ == "__main__":
    asyncio.run(capture_stage7())
