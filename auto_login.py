import asyncio
import os
from datetime import datetime, timezone, timedelta
from playwright.async_api import async_playwright

URL = "https://conference.fanotech.ir/mspde?lang=fa"

IRAN_TZ = timezone(timedelta(hours=3, minutes=30))
FULL_NAME = "پریا مدبر راد"

# لیست ساعت‌هایی که قراره تلاش کنه
ATTEMPT_TIMES = ["08:00", "08:30", "08:45"]

# ساعتی که باید از کلاس خارج بشه (کمی بعد از ۹:۴۰ برای اطمینان)
LEAVE_TIME_STR = "09:45"

NAME_SELECTORS = [
    'input[placeholder="نام و نام خانوادگی"]',
    'input[type="text"]'
]

LOGIN_BUTTON_SELECTORS = [
    'button:has-text("ورود مهمان")',
    'button:has-text("ورود")'
]

def get_targets():
    now = datetime.now(IRAN_TZ)
    targets = []
    for t_str in ATTEMPT_TIMES:
        h, m = map(int, t_str.split(":"))
        t = now.replace(hour=h, minute=m, second=0, microsecond=0)
        if t < now - timedelta(minutes=30):
            t += timedelta(days=1)
        targets.append(t)
    return sorted(targets)

async def try_click_login(page):
    """تلاش برای پیدا کردن و کلیک روی دکمه ورود"""
    for sel in LOGIN_BUTTON_SELECTORS:
        try:
            loc = page.locator(sel).first
            await loc.wait_for(state="visible", timeout=3000)
            if await loc.is_enabled():
                await loc.click()
                print(f"✅ Clicked login using: {sel}", flush=True)
                return True
        except Exception:
            pass
    return False

async def main():
    skip_wait = os.getenv("SKIP_WAIT") == "1"
    
    if skip_wait:
        targets = [datetime.now(IRAN_TZ)]
        print("🚀 Manual run: executing immediately.", flush=True)
    else:
        targets = get_targets()
        print(f"🎯 Targets (Iran): {[t.strftime('%H:%M') for t in targets]}", flush=True)

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=False,
            args=["--no-sandbox", "--disable-dev-shm-usage", "--disable-blink-features=AutomationControlled"],
        )
        context = await browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
            viewport={"width": 1366, "height": 768},
            locale="fa-IR",
            timezone_id="Asia/Tehran",
        )
        page = await context.new_page()

        clicked_successfully = False

        for target in targets:
            preload_at = target - timedelta(seconds=20)
            while datetime.now(IRAN_TZ) < preload_at:
                wait = (preload_at - datetime.now(IRAN_TZ)).total_seconds()
                await asyncio.sleep(min(wait, 30))

            print(f"\n[{datetime.now(IRAN_TZ).strftime('%H:%M:%S')}] Preparing for target {target.strftime('%H:%M')}...", flush=True)
            await page.goto(URL, wait_until="domcontentloaded", timeout=60000)
            await page.wait_for_timeout(3000)

            for sel in NAME_SELECTORS:
                try:
                    loc = page.locator(sel).first
                    await loc.wait_for(state="visible", timeout=3000)
                    await loc.fill(FULL_NAME)
                    break
                except Exception:
                    pass

            while datetime.now(IRAN_TZ) < target:
                await asyncio.sleep(1)

            print(f"[{datetime.now(IRAN_TZ).strftime('%H:%M:%S')}] Trying to login for {target.strftime('%H:%M')}...", flush=True)

            for _ in range(8):
                if await try_click_login(page):
                    clicked_successfully = True
                    break
                await asyncio.sleep(15)

            if clicked_successfully:
                print(f"🎉 Successfully entered class at {datetime.now(IRAN_TZ).strftime('%H:%M:%S')}!", flush=True)
                break
            else:
                print(f"⚠️ Could not enter at {target.strftime('%H:%M')}. Moving to next time...", flush=True)

        if not clicked_successfully:
            await page.screenshot(path="failed_all.png", full_page=True)
            with open("failed_all.html", "w", encoding="utf-8") as f:
                f.write(await page.content())
            await browser.close()
            raise SystemExit("❌ Could not click login button in any of the given times.")

        # === بخش موندن در کلاس تا ساعت ۹:۴۵ ===
        await page.wait_for_timeout(5000)
        await page.screenshot(path="entered_class.png", full_page=True)
        
        # محاسبه ساعت خروج
        leave_h, leave_m = map(int, LEAVE_TIME_STR.split(":"))
        leave_time = datetime.now(IRAN_TZ).replace(hour=leave_h, minute=leave_m, second=0, microsecond=0)
        
        print(f"🚪 Entered. Staying until {LEAVE_TIME_STR}...", flush=True)

        while datetime.now(IRAN_TZ) < leave_time:
            remaining = (leave_time - datetime.now(IRAN_TZ)).total_seconds()
            print(f"⏱️ Still in class... ({(int(remaining//60))} minutes remaining)", flush=True)
            # هر ۱۰ دقیقه یه بار چک میکنیم (که مرورگر کرش نکنه)
            await asyncio.sleep(min(600, remaining))

        print(f"✅ Reached {LEAVE_TIME_STR}. Closing browser.", flush=True)
        await page.screenshot(path="leaving_class.png", full_page=True)
        await browser.close()

asyncio.run(main())
