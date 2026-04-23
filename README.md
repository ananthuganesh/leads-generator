# LeadMapper

> Find local businesses with no website — and reach them first.

[![Python](https://img.shields.io/badge/Python-3.10%2B-3776ab?style=flat-square&logo=python&logoColor=white)](https://python.org)
[![Playwright](https://img.shields.io/badge/Playwright-async-2ead33?style=flat-square&logo=playwright&logoColor=white)](https://playwright.dev/python)
[![Google Sheets](https://img.shields.io/badge/Google%20Sheets-export-0f9d58?style=flat-square&logo=googlesheets&logoColor=white)](https://sheets.google.com)
[![License](https://img.shields.io/badge/license-MIT-c8a84b?style=flat-square)](LICENSE)

LeadMapper scrapes Google Maps for any business category and city, filters to listings that have a **phone number but no website**, and exports results directly to a Google Sheet — deduplicated and ready for cold outreach.

---

## What It Does

1. Searches Google Maps for your query (e.g. `"plumbers in Bangalore"`)
2. Scrolls the result feed to collect every listing URL
3. Visits each listing and checks for a website link
4. Keeps only businesses with a **phone number and no website**
5. Appends new leads to a Google Sheet — skips duplicates automatically

---

## Features

- **Visible browser** — runs Chromium in headed mode so Google doesn't flag it
- **Stable selectors** — uses `data-item-id` and `aria-label` attributes, not fragile class names
- **Auto-deduplication** — checks existing `Maps_URL` values before writing
- **Dynamic sheet tab** — creates a worksheet named after your query on first run
- **Cookie dialogs handled** — dismisses consent popups automatically
- **Structured logging** — writes to both console and `lead_gen.log`

---

## Prerequisites

- Python 3.10+
- A Google Cloud project with **Google Sheets API** and **Google Drive API** enabled
- A Service Account JSON key with Editor access to your spreadsheet

---

## Installation

```bash
# 1. Clone the repo
git clone https://github.com/Amithtraj/leads-generator.git
cd leads-generator

# 2. Create and activate a virtual environment
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate

# 3. Install dependencies
pip install playwright gspread google-auth python-dotenv

# 4. Install the Chromium browser
playwright install chromium
```

---

## Google Sheets Setup

1. Go to [Google Cloud Console](https://console.cloud.google.com) → create a project
2. Enable **Google Sheets API** and **Google Drive API**
3. Create a **Service Account** → download the JSON key → save as `service_account.json` in the project root
4. Share your Google Sheet with the service account email (`...@....iam.gserviceaccount.com`) as **Editor**
5. Copy `.env.example` to `.env` and fill in your values:

```bash
cp .env.example .env
```

```env
GOOGLE_SHEET_ID=your_spreadsheet_id_here
SERVICE_ACCOUNT_FILE=service_account.json
```

The spreadsheet ID is the long string in your Sheet's URL:
`https://docs.google.com/spreadsheets/d/`**`THIS_PART`**`/edit`

---

## Usage

```bash
source venv/bin/activate
python lead_gen.py
```

You'll be prompted for a search query:

```
Search keyword (e.g. 'electricians in kochi'):  plumbers in Hyderabad
```

The browser opens, scrapes the results, and appends leads to your Sheet under a tab named after the query.

---

## Configuration

Edit these constants at the top of `lead_gen.py`:

| Variable | Default | Description |
|----------|---------|-------------|
| `MAX_SCROLLS` | `20` | How many times to scroll the result list |
| `SCROLL_PAUSE` | `2000` | Milliseconds between scrolls |
| `DETAIL_WAIT` | `2500` | Milliseconds to wait after opening a place page |

---

## Output

Leads land in your Google Sheet with these columns:

| Column | Example |
|--------|---------|
| `Business_Name` | Sharma Electricals |
| `Address` | Shop 12, Dharavi, Mumbai 400017 |
| `Phone` | +91 98765 43210 |
| `Maps_URL` | https://maps.google.com/?cid=... |
| `Scraped_Date` | 2026-04-23 |

Each run creates (or reuses) a worksheet tab named after your query. Duplicates are skipped based on `Maps_URL`.

---

## How It Works

```
lead_gen.py
│
├── collect_place_urls(page)
│   ├── Navigates to maps.google.com/search/<query>
│   ├── Dismisses cookie dialogs
│   ├── Scrolls div[role="feed"] up to MAX_SCROLLS times
│   └── Returns all unique /maps/place/ hrefs
│
└── extract_lead(page, url)
    ├── Opens the place detail page
    ├── If website link found → SKIP
    ├── Extracts phone from data-item-id
    ├── If no phone found → SKIP
    └── Returns {Business_Name, Address, Phone, Maps_URL, Scraped_Date}
```

---

## Common Pitfalls

| Problem | Fix |
|---------|-----|
| Selector breaks after Google update | Stick to `data-item-id` / `aria-label`; avoid class-based selectors |
| New cookie dialog variant | Add its button label to the loop in `collect_place_urls` |
| Google blocks the session | Don't lower `slow_mo` below `50`; keep `DETAIL_WAIT` ≥ 2000ms |
| Fewer results than expected | Google caps visible results (~20–120); split by neighbourhood and run again |
| Sheet not found error | Make sure the service account email has **Editor** access on the spreadsheet |

---

## File Structure

```
leads-generator/
├── lead_gen.py          # Main script
├── index.html           # Interactive demo dashboard
├── .env                 # Your credentials (git-ignored)
├── .env.example         # Template
├── service_account.json # GCP key (git-ignored)
└── README.md
```

---

## License

MIT — use freely, build on it, don't blame me if Google changes their DOM.
