# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Purpose
Scrapes Google Maps for local businesses with **no website** using a visible Playwright browser. Outputs a CSV of business name, address, phone number, and Maps URL for cold outreach campaigns.

## Running

```bash
source venv/bin/activate
python lead_gen.py
```

Install dependencies:
```bash
pip install playwright gspread google-auth python-dotenv
playwright install chromium
```

## How It Works

### Two-phase flow
1. **Collect URLs** — searches Google Maps, scrolls the result feed, harvests all `/maps/place/` links
2. **Extract leads** — visits each place URL, skips any business that has a website link, keeps only those with a phone number

### Core filter (do not change)
```python
# On the place detail page:
if no website link present:
    if phone number present:
        → lead
```

No-website detection checks for `a[data-item-id="authority"]` and `a[aria-label*="website" i]`. If either selector matches, the business is discarded.

### Selectors used
| Field | Selector |
|---|---|
| Website (disqualifier) | `a[data-item-id="authority"]`, `a[aria-label*="website" i]` |
| Phone | `[data-item-id*="phone:tel:"]`, `button[aria-label*="Phone" i]` |
| Name | `h1` (first) |
| Address | `[data-item-id="address"]`, `button[aria-label*="Address" i]` |

Google Maps obfuscates class names — always prefer `data-item-id` and `aria-label` selectors over class-based ones.

## Configuration

Edit these variables at the top of `lead_gen.py`:

```python
QUERY        = "electricians in Mumbai"
MAX_SCROLLS  = 20     # how many times to scroll the result list
SCROLL_PAUSE = 1500   # ms between scrolls
DETAIL_WAIT  = 2000   # ms to wait after navigating to a place page
```

## Output

Leads are appended to a Google Sheet tab named `Leads`.
Columns: `Business_Name, Address, Phone, Maps_URL, Scraped_Date`
- Deduplicated against existing `Maps_URL` values in the sheet before appending
- Tab is created automatically on first run if it doesn't exist

### Google Sheets setup
1. Create a Google Cloud project → enable **Google Sheets API** and **Google Drive API**
2. Create a **Service Account** → download the JSON key → save as `service_account.json` in the project root
3. Share your Google Sheet with the service account email (`...@....iam.gserviceaccount.com`) as **Editor**
4. Add to `.env`:
   ```
   GOOGLE_SHEET_ID=your_spreadsheet_id_here
   SERVICE_ACCOUNT_FILE=service_account.json   # optional, this is the default
   ```

## Common Pitfalls

1. **Selector drift** — Google Maps obfuscates class names; they break on deploys. Stick to `data-item-id` and `aria-label` attributes.
2. **Cookie dialog** — handled automatically; if a new dialog variant appears, add its button label to the loop in `collect_place_urls`.
3. **Result count** — Google Maps caps visible results (~20–120 depending on query density). For more coverage, split the query by neighbourhood and run multiple times.
4. **`slow_mo=50`** — keeps actions human-paced; do not set to 0 or Google may block the session.
