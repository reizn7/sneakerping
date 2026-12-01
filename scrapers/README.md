# sneakerping scrapers

Per-size price, stock and seller data for the sneakers we track, from six Indian stores.
Everything runs unattended: discovery finds listings, snapshots refresh them, and
changes become `events` (price drop, restock, sold out) for the alert engine.

```bash
uv sync
uv run sneakerping discover            # find listings for every model on every store
uv run sneakerping snapshot --sizes 8,9,10   # refresh price/stock (sizes = what people track)
uv run sneakerping show asics-gel-1130 --size 9
uv run sneakerping events
uv run sneakerping health
uv run sneakerping loop --every 600    # snapshot every 10 min, rediscover daily
uv run pytest                          # offline parser tests (saved pages in tests/fixtures)
```

Data lives in `data/sneakerping.db` (SQLite, git-ignored). Override with `SNEAKERPING_DB`.

## What each store gives us (checked 29 Nov 2026)

| Store | Source | Per-size stock | Price | Seller | Style code |
|---|---|---|---|---|---|
| Myntra | product page `__myx` | yes, with units left | per seller per size | name, label | no |
| Nykaa Fashion | appapi V3 JSON | yes, "N left" | per size | vendor id (ASIPL = ASICS India) | from image name (ASICS) |
| Flipkart | product page `__INITIAL_STATE__` | yes (disabled button = sold out) | exact only for the page's size; tracked sizes fetched separately | "Fulfilled by …" + rating | sometimes |
| Ajio | search API + size filter | yes, via one search per size | list + coupon price | not exposed | no |
| Superkicks | Shopify `/products/<h>.js` | yes | per size | Superkicks | yes (SKU) |
| VegNonVeg | product page HTML | yes | sale + MRP | VegNonVeg | yes |
| Amazon India | search HTML + `/dp/<ASIN>` (one ASIN per size) | landing size exact; tracked sizes fetched (≤6) | per size (fetched) | buy-box seller | from title |
| Tata CLiQ | search JSON + productDetails JSON | yes | per size (fetched) | seller name, units left | ASICS only |
| ASICS India | site's public GraphQL | yes (in/out) | per size | ASICS India (brand) | yes |
| Nike (nike.in, run by Nykaa) | Nykaa-style appapi JSON | yes (in/out) | per size | Nike India (brand) | yes |
| Onitsuka Tiger India | site's public GraphQL | yes (in/out) | per size | brand | yes; UK = men's US − 1 per its size guide |
| Converse India | Shopify | yes | per size | brand | yes |
| Limited Edt | Shopify | yes | per size | store | yes |
| Crepdog Crew | Shopify | yes | per size | reseller | from description; IMPORT/NOTINSTANT tag → "SOURCED" |
| Hustle Culture | Shopify | yes | per size | reseller | from description; "ships in 21–28 days" → "SOURCED" |
| Mainstreet | Shopify | yes | per size | reseller | SKU; "Ships in 28 days" → "SOURCED" |
| Culture Circle | page payload (Next.js) | yes, instant vs sourced | per size, no MRP | reseller (partner sellers not exposed) | weak |

**Not added:** adidas.co.in (403 on search), Puma (sizes need a guest auth token), Tata CLiQ Luxury
(reCAPTCHA + computed auth header), Hypefly (search runs on a private search server that refused us),
New Balance (no official Indian store; sold via retailers). Amazon's terms forbid automated
collection; at scale switch to the Product Advertising API (needs an Associates account).

`delivery_text` starting with `SOURCED:` means the seller sources the pair after you pay.

## Rules
- Light, per-host rate limit with jitter. One thread per store.
- A refusal (401/403/429, "Access Denied", challenge page) raises `Blocked`: that store
  stops for the cycle and `health` shows BLOCKED. **We never work around blocks.**
  Ajio's product pages and Myntra's gateway search refuse us, so those adapters use
  the routes that are open (search with size filter, public search page).
- Listings that 404 are deactivated; discovery re-adds them if they come back.
- `MAX_PER_MODEL = 8` listings per model per store keeps a full cycle near 5 minutes
  (~500 requests). Raise it when we know which colourways people ask for.

## Known gaps
- Onitsuka's UK sizes come from its size-guide rule (UK = men's US − 1); spot-check against a real order.
- Amazon's size buttons can say "available" when the size's own page says unavailable; only fetched sizes are exact.
- Nike listings on Nykaa Fashion show a numeric vendor id (10105039), labelled third-party for now; confirm whether it's Nike India.
- Ajio's size filter is assumed to mean "in stock in that size" (it shrinks results 61 → 34 for UK 9). Validate against real purchases.
- Cross-store matching of the same colourway uses style codes where available; Myntra and Ajio need colour-name matching (not built yet).

## Pincode delivery checks (`adapter.check_pincode(ref, pincode, variant_id)`)

Each check is the same anonymous request the store's own product page makes when a
shopper types a pincode. `serviceable=None` means "the store gives us no real check".

| Store | Check | Per size? | Notes |
|---|---|---|---|
| Myntra | serviceability POST | yes | Does **not** validate pincodes (999999 = "deliverable") |
| Nykaa Fashion | product API `&pincode=` | no | Validates pincodes; city/state returned |
| Nike (nike.in) | EDD POST | yes | Validates pincodes |
| Tata CLiQ | checkPincode POST | yes | Earliest date across sellers; COD flag |
| ASICS India | GraphQL `getPincodeDetails` | no | "5–7 days", COD |
| Superkicks | Zippy widget (risingsigma.com) | no | Does **not** validate pincodes |
| Culture Circle | GraphQL flash availability | yes | True only for "Now" quick delivery; else timing note |
| Flipkart, Ajio | — | — | Flipkart needs app-only headers; Ajio needs a code from its blocked product API |
| Amazon | — | — | Needs CSRF/session to set location; not attempted |
| Onitsuka, Converse, Limited Edt, VegNonVeg, Crepdog, Hustle Culture, Mainstreet | — | — | No real checker; shipping-policy text returned as a note |
