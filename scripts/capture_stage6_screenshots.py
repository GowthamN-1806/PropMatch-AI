"""Automated CDP screenshot capture for PropMatch AI Stage 6.

Captures:
1. stage6_1_compare_buy.png (1440x900)
2. stage6_2_compare_rent.png (1440x900)
3. stage6_3_saved_favourites.png (1440x900)
4. stage6_4_personalized_recommendations.png (1440x900)
"""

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
CDP_PORT = 9223


async def send_cdp(ws, method: str, params: dict | None = None) -> dict:
    msg_id = int(time.time() * 1000) % 10000000
    payload = {"id": msg_id, "method": method, "params": params or {}}
    await ws.send(json.dumps(payload))
    while True:
        raw = await ws.recv()
        resp = json.loads(raw)
        if resp.get("id") == msg_id:
            return resp.get("result", {})


async def capture_stage6():
    LOCAL_DIR.mkdir(parents=True, exist_ok=True)
    ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)

    # Create a real anonymous user on the live backend and submit sample feedback so recommendations are warm!
    req = urllib.request.Request(
        "http://localhost:8000/api/users/anonymous",
        method="POST",
        data=b"",
    )
    with urllib.request.urlopen(req) as resp:
        user_data = json.loads(resp.read().decode())
        user_id = user_data["user_id"]
    print("Created live anonymous user:", user_id)

    for pid, sig in [("pm-rent-010", "like"), ("pm-dxb-008", "save"), ("pm-rent-004", "save")]:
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

            await send_cdp(
                ws,
                "Emulation.setDeviceMetricsOverride",
                {"width": 1440, "height": 900, "deviceScaleFactor": 1.0, "mobile": False},
            )

            # Seed base origin first so localStorage can be populated cleanly
            await send_cdp(ws, "Page.navigate", {"url": "http://localhost:5173/"})
            await asyncio.sleep(1.5)

            async def snap(
                name: str,
                url: str,
                setup_js: str | None = None,
                post_js: str | None = None,
                wait_selector: str | None = None,
            ):
                if setup_js:
                    await send_cdp(ws, "Page.navigate", {"url": "http://localhost:5173/"})
                    await asyncio.sleep(0.8)
                    await send_cdp(ws, "Runtime.evaluate", {"expression": setup_js})
                await send_cdp(ws, "Page.navigate", {"url": url})
                await asyncio.sleep(1.5)
                if post_js:
                    await send_cdp(ws, "Runtime.evaluate", {"expression": post_js})
                    await asyncio.sleep(1.0)
                if wait_selector:
                    for _ in range(20):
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

            # 1. Buy Comparison
            await snap(
                "stage6_1_compare_buy.png",
                "http://localhost:5173/compare",
                setup_js=f"""
                localStorage.setItem('propmatch_theme', 'light');
                localStorage.setItem('propmatch_anonymous_user_id', '{user_id}');
                localStorage.setItem('propmatch_compare_ids', JSON.stringify(['pm-dxb-001', 'pm-dxb-006', 'pm-dxb-008']));
                localStorage.setItem('propmatch_compare_purpose', 'buy');
                """,
                wait_selector="table",
            )

            # 2. Rent Comparison
            await snap(
                "stage6_2_compare_rent.png",
                "http://localhost:5173/compare",
                setup_js="""
                localStorage.setItem('propmatch_compare_ids', JSON.stringify(['pm-rent-001', 'pm-rent-004', 'pm-rent-010']));
                localStorage.setItem('propmatch_compare_purpose', 'rent');
                """,
                wait_selector="table",
            )

            # 3. Saved Properties & Favourites
            await snap(
                "stage6_3_saved_favourites.png",
                "http://localhost:5173/saved",
                setup_js="""
                localStorage.setItem('propmatch_feedback_map', JSON.stringify({
                  'pm-dxb-008': { reaction: null, bookmark: 'save' },
                  'pm-rent-004': { reaction: null, bookmark: 'save' },
                  'pm-rent-010': { reaction: 'like', bookmark: 'save' }
                }));
                """,
            )

            # 4. Personalized Recommendations (Rent Mode)
            await snap(
                "stage6_4_personalized_recommendations.png",
                "http://localhost:5173/recommendations",
                setup_js="""
                const sampleSearch = {
                  search_id: 's6-preview',
                  query: 'Furnished 1BR apartment in Dubai Marina under 15,000/mo',
                  listing_purpose: 'rent',
                  preferences: {
                    listing_purpose: 'rent',
                    budget_min: null,
                    budget_max: null,
                    monthly_budget_max: 15000,
                    bedrooms: 1,
                    property_type: 'Apartment',
                    communities: ['Dubai Marina'],
                    max_metro_distance_m: 500,
                    preferred_noise_level: null,
                    lifestyle_tags: [],
                    preferred_yield: null,
                    must_have: [],
                    nice_to_have: [],
                    high_priority: [],
                    soft_preference_text: null,
                    residual_intent: null
                  },
                  extraction_source: 'gemini',
                  applied_filters: {},
                  relaxed_filters: [],
                  active_weights: {},
                  threshold_metadata: { threshold_enabled: false, min_score: null, filtered_out_count: 0, filtered_out_ids: [] },
                  results: [],
                  total_results: 0,
                  latency_ms: 42,
                  warnings: [],
                  repairs: [],
                  token_usage: null
                };
                sessionStorage.setItem('propmatch_latest_search', JSON.stringify(sampleSearch));
                """,
                post_js="""
                const rentBtn = Array.from(document.querySelectorAll('button')).find(b => b.textContent.includes('For Rent'));
                if (rentBtn) rentBtn.click();
                """,
            )

        print("All 4 Stage 6 screenshots captured!")
    finally:
        browser_proc.terminate()
        try:
            browser_proc.wait(timeout=3)
        except Exception:
            browser_proc.kill()


if __name__ == "__main__":
    asyncio.run(capture_stage6())
