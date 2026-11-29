"""Automated screenshot capture pipeline for PropMatch AI Stage 5 using CDP.

Captures all 8 required responsive screenshots:
1. stage5_1_homepage_light.png (1440x900)
2. stage5_2_discover_rent.png (1440x900)
3. stage5_3_buy_recommendations.png (1440x900)
4. stage5_4_rent_recommendations.png (1440x900)
5. stage5_5_property_detail.png (1440x900)
6. stage5_6_ai_assistant.png (1440x900)
7. stage5_7_dark_theme.png (1440x900)
8. stage5_8_mobile_layout.png (390x844)
"""

from __future__ import annotations

import asyncio
import base64
import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path
import websockets

ARTIFACT_DIR = Path(r"C:\Users\Gowtham\.gemini\antigravity\brain\eb6a2647-7792-4901-aedd-e88d8e4715bc")
LOCAL_DIR = Path("docs/screenshots")
EDGE_EXE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
CDP_PORT = 9222


async def send_cdp(ws, method: str, params: dict | None = None) -> dict:
    msg_id = int(time.time() * 1000) % 10000000
    payload = {"id": msg_id, "method": method, "params": params or {}}
    await ws.send(json.dumps(payload))
    while True:
        raw = await ws.recv()
        resp = json.loads(raw)
        if resp.get("id") == msg_id:
            return resp.get("result", {})


async def capture_all_screenshots():
    LOCAL_DIR.mkdir(parents=True, exist_ok=True)
    ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)

    print("Checking backend on port 8000 and frontend on port 5173...")
    with urllib.request.urlopen("http://localhost:8000/api/health") as resp:
        print("Backend status:", resp.read().decode())
    with urllib.request.urlopen("http://localhost:5173/") as resp:
        print("Frontend status:", resp.status)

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
        # Wait for CDP version
        for _ in range(25):
            try:
                with urllib.request.urlopen(f"http://localhost:{CDP_PORT}/json/version") as resp:
                    data = json.loads(resp.read().decode())
                    if data.get("Browser"):
                        break
            except Exception:
                time.sleep(0.3)

        # Get existing page target
        with urllib.request.urlopen(f"http://localhost:{CDP_PORT}/json/list") as resp:
            targets = json.loads(resp.read().decode())
            page_target = next(t for t in targets if t.get("type") == "page")
            page_ws_url = page_target["webSocketDebuggerUrl"]

        print("Connected to Page CDP:", page_ws_url)

        async with websockets.connect(page_ws_url, max_size=20 * 1024 * 1024) as ws:
            await send_cdp(ws, "Page.enable")
            await send_cdp(ws, "DOM.enable")
            await send_cdp(ws, "Runtime.enable")

            async def capture_target(
                name: str,
                url: str,
                width: int = 1440,
                height: int = 900,
                dark: bool = False,
                scale: float = 1.0,
                is_mobile: bool = False,
                js_hook: str | None = None,
                wait_sec: float = 2.0,
            ):
                print(f"Capturing {name} ({width}x{height}, dark={dark})...")
                # Set viewport metrics
                await send_cdp(
                    ws,
                    "Emulation.setDeviceMetricsOverride",
                    {
                        "width": width,
                        "height": height,
                        "deviceScaleFactor": scale,
                        "mobile": is_mobile,
                    },
                )

                # Navigate
                await send_cdp(ws, "Page.navigate", {"url": url})
                await asyncio.sleep(wait_sec)

                # Set theme
                if dark:
                    await send_cdp(
                        ws,
                        "Runtime.evaluate",
                        {
                            "expression": """
                            document.documentElement.classList.add('dark');
                            document.documentElement.classList.remove('light');
                            localStorage.setItem('propmatch_theme', 'dark');
                            """
                        },
                    )
                else:
                    await send_cdp(
                        ws,
                        "Runtime.evaluate",
                        {
                            "expression": """
                            document.documentElement.classList.remove('dark');
                            document.documentElement.classList.add('light');
                            localStorage.setItem('propmatch_theme', 'light');
                            """
                        },
                    )

                if js_hook:
                    await send_cdp(ws, "Runtime.evaluate", {"expression": js_hook})
                    await asyncio.sleep(1.5)

                # Extra settle time for images/fonts
                await asyncio.sleep(1.2)

                # Capture screenshot
                res = await send_cdp(
                    ws,
                    "Page.captureScreenshot",
                    {"format": "png", "captureBeyondViewport": False},
                )
                img_data = base64.b64decode(res["data"])

                local_path = LOCAL_DIR / name
                artifact_path = ARTIFACT_DIR / name

                local_path.write_bytes(img_data)
                artifact_path.write_bytes(img_data)
                print(f"Saved: {local_path} ({len(img_data)} bytes)")

            # 1. Homepage / Discover Light (Buy Mode)
            await capture_target(
                "stage5_1_homepage_light.png",
                "http://localhost:5173/",
                width=1440,
                height=900,
                dark=False,
                js_hook="""
                const buyTabs = Array.from(document.querySelectorAll('button[role="tab"]')).filter(b => b.textContent.includes('Buy Property'));
                if (buyTabs[0]) buyTabs[0].click();
                """,
            )

            # 2. Discover Rent Mode (Rental Cards & Filters)
            await capture_target(
                "stage5_2_discover_rent.png",
                "http://localhost:5173/",
                width=1440,
                height=900,
                dark=False,
                js_hook="""
                const rentTabs = Array.from(document.querySelectorAll('button[role="tab"]')).filter(b => b.textContent.includes('Rent a Home'));
                if (rentTabs[0]) rentTabs[0].click();
                """,
            )

            # 3. Buy Recommendations
            await capture_target(
                "stage5_3_buy_recommendations.png",
                "http://localhost:5173/recommendations",
                width=1440,
                height=900,
                dark=False,
                js_hook="""
                const buyBtn = Array.from(document.querySelectorAll('button')).filter(b => b.textContent.includes('For Sale'));
                if (buyBtn[0]) buyBtn[0].click();
                """,
            )

            # 4. Rent Recommendations
            await capture_target(
                "stage5_4_rent_recommendations.png",
                "http://localhost:5173/recommendations",
                width=1440,
                height=900,
                dark=False,
                js_hook="""
                const rentBtn = Array.from(document.querySelectorAll('button')).filter(b => b.textContent.includes('For Rent'));
                if (rentBtn[0]) rentBtn[0].click();
                """,
            )

            # 5. Property Detail (Rental Showcase Residence with Verified Photo)
            await capture_target(
                "stage5_5_property_detail.png",
                "http://localhost:5173/properties/pm-rent-010",
                width=1440,
                height=900,
                dark=False,
            )

            # 6. AI Assistant (Grounded RAG Chat with Scope Indicator)
            await capture_target(
                "stage5_6_ai_assistant.png",
                "http://localhost:5173/assistant?propertyId=pm-rent-010",
                width=1440,
                height=900,
                dark=False,
            )

            # 7. Dark Theme Mode
            await capture_target(
                "stage5_7_dark_theme.png",
                "http://localhost:5173/",
                width=1440,
                height=900,
                dark=True,
            )

            # 8. Mobile Layout
            await capture_target(
                "stage5_8_mobile_layout.png",
                "http://localhost:5173/",
                width=390,
                height=844,
                dark=False,
                is_mobile=True,
                scale=2.0,
            )

        print("\nAll 8 responsive screenshots captured successfully!")

    finally:
        browser_proc.terminate()
        try:
            browser_proc.wait(timeout=3)
        except Exception:
            browser_proc.kill()
        print("Closed headless Edge.")


if __name__ == "__main__":
    asyncio.run(capture_all_screenshots())
