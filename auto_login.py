import asyncio
import os
from datetime import datetime, timezone, timedelta
from playwright.async_api import async_playwright

URL = "https://conference.fanotech.ir/mspde?lang=fa"

IRAN_TZ = timezone(timedelta(hours=3, minutes=30))
FULL_NAME = "محمد حیدری"

# ساعت هدف از env خوانده می‌شود: "08:00" یا "08:30"
TARGET_TIME_STR = os.getenv("TARGET_TIME", "08:00")
TARGET_HOUR, TARGET_MINUTE = map(int, TARGET_TIME_STR.split(":"))

NAME_SELECTORS = [
    'input[placeholder*="نام"]',
    'input[name="name"]',
    'input[name="fullName"]',
    'input[type="text"]',
    'input:not([type="hidden"])',
]

LOGIN_BUTTON_SELECTORS = [
    'button:has-text("ورود به کلاس")',
    'button:has-text("ورود")',
    'a:has-text("ورود به کلاس")',
    'a:has-text("ورود")',
    'text=ورود به کلاس',
    'text=ورود',
    'button[type="submit"]',
    'input[type="submit"]',
]


def compute_target():
    now = datetime.now(IRAN_TZ)
    target = now.replace(hour=TARGET_HOUR, minute=TARGET_MINUTE, second=0, microsecond=0)
    delta = (now - target).total_seconds()

    # اگر حداکثر ۳۰ دقیقه بعد از ساعت هدف هستیم، همان الان اقدام کن (جبران تأخیر cron)
    if 0 <= delta < 1800:
        return now
    if target <= now:
        target += timedelta(days=1)
    return target


async def main():
    skip_wait = os.getenv("SKIP_WAIT") == "1"
    target = datetime.now(IRAN_TZ) if skip_wait else compute_target()
    preload_at = target - timedelta(seconds=20)

    print(f"🎯 Target time (Iran): {target.strftime('%Y-%m-%d %H:%M:%S')}", flush=True)
    print(f"🕐 Now (Iran): {datetime.now(IRAN_TZ).strftime('%Y-%m-%d %H:%M:%S')}", flush=True)

    # ۱) تا ۲۰ ثانیه قبل از ساعت هدف صبر کن
    while True:
        now = datetime.now(IRAN_TZ)
        wait = (preload_at - now).total_seconds()
        if wait <= 0:
            break
        print(f"[{now.strftime('%H:%M:%S')}] waiting {wait:.0f}s until preload...", flush=True)
        await asyncio.sleep(min(wait, 60))

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=False,
            args=[
                "--no-sandbox",
                "--disable-dev-shm-usage",
                "--disable-blink-features=AutomationControlled",
            ],
        )
        context = await browser.new_context(
            user_agent=("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                        "AppleWebKit/537.36 (KHTML, like Gecko) "
                        "Chrome/122.0.0.0 Safari/537.36"),
            viewport={"width": 1366, "height": 768},
            locale="fa-IR",
            timezone_id="Asia/Tehran",
        )
        page = await context.new_page()

        print(f"Opening {URL} ...", flush=True)
        await page.goto(URL, wait_until="domcontentloaded", timeout=60000)
        await page.wait_for_timeout(4000)
        await page.screenshot(path=f"before_fill_{TARGET_TIME_STR.replace(':','')}.png", full_page=True)

        # ۲) پر کردن فیلد نام
        name_filled = False
        for sel in NAME_SELECTORS:
            try:
                loc = page.locator(sel).first
                await loc.wait_for(state="visible", timeout=4000)
                await loc.fill(FULL_NAME)
                print(f"✅ Name filled using: {sel}", flush=True)
                name_filled = True
                break
            except Exception as e:
                print(f"❌ Name selector {sel} -> {type(e).__name__}", flush=True)

        if not name_filled:
            await page.screenshot(path="name_not_found.png", full_page=True)
            with open("page.html", "w", encoding="utf-8") as f:
                f.write(await page.content())
            await browser.close()
            raise SystemExit("NAME INPUT NOT FOUND — see artifacts")

        await page.wait_for_timeout(500)

        # ۳) تا رأس ساعت هدف صبر کن
        while True:
            now = datetime.now(IRAN_TZ)
            wait = (target - now).total_seconds()
            if wait <= 0:
                break
            await asyncio.sleep(min(wait, 5))

        print(f"[{datetime.now(IRAN_TZ).strftime('%H:%M:%S')}] Clicking login...", flush=True)

        # ۴) کلیک روی دکمه ورود
        clicked_selector = None
        for sel in LOGIN_BUTTON_SELECTORS:
            try:
                loc = page.locator(sel).first
                await loc.wait_for(state="visible", timeout=3000)
                await loc.click()
                clicked_selector = sel
                print(f"✅ Clicked login using: {sel}", flush=True)
                break
            except Exception as e:
                print(f"❌ Login selector {sel} -> {type(e).__name__}", flush=True)

        await page.wait_for_timeout(8000)
        await page.screenshot(path=f"after_click_{TARGET_TIME_STR.replace(':','')}.png", full_page=True)

        with open(f"final_page_{TARGET_TIME_STR.replace(':','')}.html", "w", encoding="utf-8") as f:
            f.write(await page.content())

        if not clicked_selector:
            await browser.close()
            raise SystemExit("LOGIN BUTTON NOT FOUND — see artifacts")

        print(f"Final URL: {page.url}", flush=True)
        print(f"Page title: {await page.title()}", flush=True)
        await browser.close()


asyncio.run(main())
