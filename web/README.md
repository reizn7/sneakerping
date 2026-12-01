# sneakerping web

Server-rendered FastAPI site over the scraper database (`../scrapers/data/sneakerping.db`,
override with `SNEAKERPING_DB`).

```bash
uv run uvicorn app.main:app --reload --port 8000   # or the "web" entry in .claude/launch.json
uv run pytest
```

Pages: `/` (pick a shoe) · `/s/<model>` (pick UK size) · `/s/<model>?size=9` (every store's price
in that size, seller type, lowest seen, alert signup) · `/go/<listing>` (logs click, redirects to the store).

Delivery: a pincode box on the size page (remembered in a `pin` cookie). The page then calls
`/delivery/<model>?size=&pin=`, which runs the stores' own pincode checks for the 12 cheapest
in-stock offers (plus the best trusted one) and caches answers for 6 h in `delivery_cache`.

Tables it adds: `web_clicks`, `alert_requests` (shoe, size, target price, WhatsApp/email, opt-in, trusted-only).

Not done yet: sending alerts (WhatsApp Cloud API / email), affiliate deep links in `/go`,
product images, grouping the same colourway across stores.

## Pincode list

`app/pincodes.csv.gz` holds 19,586 pincodes as `pincode,district,state` (59 KB). It comes from India Post's
"All India Pincode Directory till last month" on data.gov.in, downloaded 1 Dec 2026: 165,627 post-office
rows, one row kept per pincode. The site only accepts pincodes in this list, because Myntra and Superkicks
answer "deliverable" even for made-up pincodes such as 999999. It also shows the district next to the pincode.
To refresh it, download the resource CSV in pages (`&offset=N&limit=20000`; the server drops one long
download) and run `python3 scripts/build_pincodes.py page_*.csv app/pincodes.csv.gz`.
