"""Records the live demo of the engine through the local demo server.

The browser is real: each scene button triggers POST /api/run, the server runs the offline
engine, and the page renders the tool calls and decision that came back. Nothing is typed in
advance. Output: demo/raw/<timestamp>.webm (Playwright records the context).
"""

from __future__ import annotations

import asyncio
import shutil
import sys
from pathlib import Path

from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "demo" / "raw"
BASE = "http://127.0.0.1:8765"

SCENES = [
    ("새 공고 · 맞는 공고", 11.0),
    ("중복 · 다른 사이트", 9.0),
    ("승인 거절", 9.0),
    ("자격 미달", 8.0),
]


async def main() -> int:
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)

    async with async_playwright() as p:
        browser = await p.chromium.launch(args=["--force-device-scale-factor=1"])
        context = await browser.new_context(
            viewport={"width": 1920, "height": 1080},
            record_video_dir=str(OUT),
            record_video_size={"width": 1920, "height": 1080},
        )
        page = await context.new_page()
        await page.goto(BASE, wait_until="networkidle")
        # first scene auto-runs on load
        await page.wait_for_selector(".verdict", timeout=20000)
        await page.wait_for_timeout(int(SCENES[0][1] * 1000))

        scenes = page.locator(".scene")
        for index, (label, hold) in enumerate(SCENES[1:], start=1):
            await scenes.nth(index).click()
            await page.wait_for_selector(".verdict", timeout=20000)
            await page.wait_for_timeout(int(hold * 1000))

        await page.wait_for_timeout(1200)
        video = page.video
        await context.close()
        path = await video.path()
        await browser.close()
        target = ROOT / "demo" / "demo-recording.webm"
        shutil.copyfile(path, target)
        print("saved", target)
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
