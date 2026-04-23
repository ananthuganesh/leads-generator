import asyncio
import logging
import os
from datetime import datetime

import gspread
from dotenv import load_dotenv
from google.oauth2.service_account import Credentials
from playwright.async_api import async_playwright

load_dotenv()

# ── Configuration ─────────────────────────────────────────────────────────────
QUERY        = input("Search keyword (e.g. 'electricians in kochi'): ").strip()
MAX_SCROLLS  = 20
SCROLL_PAUSE = 2000   # ms between scrolls
DETAIL_WAIT  = 2500   # ms after navigating to a place

SHEET_ID             = os.environ["GOOGLE_SHEET_ID"]
SERVICE_ACCOUNT_FILE = os.getenv("SERVICE_ACCOUNT_FILE", "service_account.json")
SHEET_TAB            = QUERY
# ─────────────────────────────────────────────────────────────────────────────

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    handlers=[logging.FileHandler("lead_gen.log"), logging.StreamHandler()],
)
log = logging.getLogger(__name__)

HEADER = ["Business_Name", "Address", "Phone", "Maps_URL", "Scraped_Date"]

WEBSITE_SELECTORS = [
    'a[data-item-id="authority"]',
    'a[aria-label*="website" i]',
    'button[aria-label*="website" i]',
]
PHONE_SELECTORS = [
    '[data-item-id^="phone:tel:"]',
    '[data-item-id*="phone:tel:"]',
    'button[aria-label*="phone" i]',
    'span[aria-label*="phone" i]',
]
ADDRESS_SELECTORS = [
    '[data-item-id="address"]',
    'button[aria-label*="address" i]',
]


# ── Google Sheets ─────────────────────────────────────────────────────────────

def open_sheet() -> gspread.Worksheet:
    creds = Credentials.from_service_account_file(
        SERVICE_ACCOUNT_FILE,
        scopes=[
            "https://www.googleapis.com/auth/spreadsheets",
            "https://www.googleapis.com/auth/drive",
        ],
    )
    client = gspread.authorize(creds)
    spreadsheet = client.open_by_key(SHEET_ID)
    try:
        return spreadsheet.worksheet(SHEET_TAB)
    except gspread.WorksheetNotFound:
        ws = spreadsheet.add_worksheet(title=SHEET_TAB, rows=1000, cols=len(HEADER))
        ws.append_row(HEADER)
        return ws


def append_to_sheet(leads: list[dict]) -> None:
    if not leads:
        log.info("No leads to append.")
        return

    sheet = open_sheet()

    # Ensure header exists
    first_row = sheet.row_values(1)
    if first_row != HEADER:
        sheet.insert_row(HEADER, index=1)

    # Deduplicate against existing Maps_URLs (column 4)
    existing_urls = set(sheet.col_values(4)[1:])  # skip header
    new_leads = [l for l in leads if l["Maps_URL"] not in existing_urls]

    if not new_leads:
        log.info("All leads already in sheet — nothing to append.")
        return

    rows = [
        [l["Business_Name"], l["Address"], l["Phone"], l["Maps_URL"], l["Scraped_Date"]]
        for l in new_leads
    ]
    sheet.append_rows(rows, value_input_option="RAW")
    log.info("Appended %d new leads to '%s'.", len(new_leads), SHEET_TAB)


# ── Scraping ──────────────────────────────────────────────────────────────────

async def collect_place_urls(page) -> list[str]:
    await page.goto(f"https://www.google.com/maps/search/{QUERY.replace(' ', '+')}")
    await page.wait_for_timeout(3000)

    for label in ("Accept all", "Accept", "Reject all"):
        try:
            btn = page.locator(f'button:has-text("{label}")')
            if await btn.count() > 0:
                await btn.first.click()
                await page.wait_for_timeout(1000)
                break
        except Exception:
            pass

    try:
        await page.wait_for_selector('div[role="feed"]', timeout=8000)
    except Exception:
        log.warning("Result feed not found — page may not have loaded correctly.")
        return []

    urls: set[str] = set()
    feed = page.locator('div[role="feed"]')

    for n in range(MAX_SCROLLS):
        hrefs = await page.eval_on_selector_all(
            'a[href*="/maps/place/"]',
            "els => els.map(e => e.href)",
        )
        before = len(urls)
        urls.update(hrefs)
        log.info("Scroll %d — %d places found", n + 1, len(urls))

        if await page.locator("text=You've reached the end").count() > 0:
            log.info("End of results list.")
            break

        await feed.evaluate("el => el.scrollBy(0, 1200)")
        await page.wait_for_timeout(SCROLL_PAUSE)
        try:
            await page.wait_for_load_state("networkidle", timeout=3000)
        except Exception:
            pass

        if len(urls) == before and n > 2:
            log.info("No new results after scroll — stopping.")
            break

    return list(urls)


async def extract_lead(page, url: str) -> dict | None:
    await page.goto(url)
    try:
        await page.wait_for_selector("h1", timeout=8000)
    except Exception:
        log.warning("  ! page didn't load: %s", url)
        return None

    await page.wait_for_timeout(DETAIL_WAIT)

    for sel in WEBSITE_SELECTORS:
        if await page.locator(sel).count() > 0:
            log.info("  – has website (%s)", sel)
            return None

    phone = ""
    for sel in PHONE_SELECTORS:
        el = page.locator(sel).first
        if await el.count() == 0:
            continue
        item_id = await el.get_attribute("data-item-id") or ""
        if "phone:tel:" in item_id:
            phone = item_id.split("phone:tel:")[-1].strip()
        else:
            phone = (await el.inner_text()).strip()
        if phone:
            break

    if not phone:
        log.info("  – no phone found")
        return None

    name = ""
    try:
        name = (await page.locator("h1").first.inner_text()).strip()
    except Exception:
        pass

    address = ""
    for sel in ADDRESS_SELECTORS:
        el = page.locator(sel).first
        if await el.count() > 0:
            address = (await el.inner_text()).strip()
            break

    return {
        "Business_Name": name,
        "Address":       address,
        "Phone":         phone,
        "Maps_URL":      url,
        "Scraped_Date":  datetime.utcnow().date().isoformat(),
    }


async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False, slow_mo=80)
        page = await (await browser.new_context(
            viewport={"width": 1280, "height": 900},
            locale="en-US",
        )).new_page()

        place_urls = await collect_place_urls(page)
        log.info("Checking %d places for no-website leads…", len(place_urls))

        leads: list[dict] = []
        for i, url in enumerate(place_urls, 1):
            log.info("[%d/%d] %s", i, len(place_urls), url.split("/place/")[1][:60])
            try:
                lead = await extract_lead(page, url)
                if lead:
                    leads.append(lead)
                    log.info("  ✓  %s | %s", lead["Business_Name"], lead["Phone"])
            except Exception as e:
                log.warning("  !  error: %s", e)

        await browser.close()

    append_to_sheet(leads)


if __name__ == "__main__":
    asyncio.run(main())
