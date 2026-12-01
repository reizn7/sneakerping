# Product and build plan (fully automated MVP)

Goal: a Telegram bot live by **4 Dec 2026** that runs without anyone in the loop. It watches prices and per-size stock, sends alerts, counts clicks, takes payments and asks how orders went, so we can measure demand during the December sales.

## 1. What the user gets

One Telegram chat. No app, no website beyond a landing page.

1. **Setup (~20 s):** pick a shoe (buttons or search), colourway, UK size, target price (suggested buttons plus a custom amount).
2. **Instant answer:** right away, today's price for *that size* at each store, the seller on each, and the lowest price we've seen. This is the hook: it's useful before any alert fires.
3. **Alert:** sent when the size is in stock at or below the target, or when an out-of-stock size comes back. Shows price, was-price, seller, sizes left, delivery and returns, and buttons: **Buy / New target / Stop**.
4. **Day-7 check-in:** "Did you order? Did it arrive?" The answers feed our seller-trust data.
5. **Public channel:** auto-posts the day's biggest in-stock drops on our SKUs, with the sizes available. It's also our shareable acquisition surface.

Plans:
- **Free:** 3 pairs, alerts 15 minutes late.
- **Pro:** instant alerts and unlimited pairs. Offered as a ₹49–99 one-month pass only after a user has had a useful alert. Fully automated payment.

## 2. Scope for the December test

- **Products:** 15 models × their 2–3 most popular colourways ≈ **40 products**. Models: Gel-1130, Gel-NYC, Kayano 14, Samba OG, Spezial, SL 72, Palermo, Speedcat, NB 530, 1906R, 9060, P-6000, AF1 '07, Vomero 5, Mexico 66.
- **Stores:** Myntra, Ajio, Flipkart, Nykaa Fashion (which also sells Nike).
- **Listings:** ≈ 160 product pages, 40 products × 4 stores. One page gives every size, so each check is one request per listing.

## 3. Architecture

```
                 ┌──────────────── one small server (VPS) ────────────────┐
 stores ◄─────── │ Scraper workers (per-store adapter, curl_cffi)         │
 (Myntra, Ajio,  │   every 10 min; every 3–5 min for listings someone    │
  Flipkart,      │   tracks during a sale                                 │
  Nykaa)         │        │ snapshots                                     │
                 │        ▼                                               │
                 │ SQLite (→ Postgres later)                              │
                 │        │ change events                                 │
                 │        ▼                                               │
                 │ Alert engine ──► Telegram bot (aiogram) ◄──► users     │
                 │        │             │                                 │
                 │        ▼             ▼                                 │
                 │ Channel auto-poster  FastAPI: /r/<id> click redirect   │
                 │                      + payment webhook + health        │
                 │ Scheduler: discovery, day-7 check-ins, daily digest    │
                 └────────────────────────────────────────────────────────┘
```

**Stack:**
- Python 3.12, `aiogram` 3 (bot), `curl_cffi` (fetching), FastAPI (redirect and webhooks), APScheduler (jobs), SQLite in WAL mode.
- One VPS, about ₹500–800/month. Serverless (e.g. Vercel) is a poor fit for a scraper that runs all the time.
- If v2 already uses a stack, swap it in. I haven't looked at the code.

### 3.1 Store adapters (the risky part, so it's spiked first)

Each store gets one adapter with two functions:
- `discover(style_code) → listing URLs` searches the store for the style code (e.g. `1201A256-121`) and keeps exact matches only.
- `fetch(listing) → [{size_uk, price, mrp, in_stock, seller, delivery_text, offer_text}]` reads the product page's embedded data or the JSON the page itself loads.

Rules:
- Light rate: about 160 requests per cycle spread over 4 stores, randomised timing, caching.
- Normalise every size to UK. Nykaa sometimes lists US sizes, and Reddit users get burned by that.
- **No working around bot protection.** If a store blocks a light, normal request, the fallback is that store's **official affiliate product feed or API** where one exists (e.g. the Flipkart affiliate API). Otherwise the store is dropped from the test.
- An adapter health check runs every cycle. If a store returns no sizes or an unusual error rate, the bot hides that store from answers ("Ajio data is temporarily unavailable") instead of showing stale data, and the admin group gets pinged.

### 3.2 Seller label (automatic)

| Seller field on page | Label |
|---|---|
| On our brand allowlist (ASICS India, Nike India, Puma Sports India, adidas India, New Balance India, Onitsuka/ASICS…) | **Sold by brand** |
| Store's own retail (Myntra/Ajio/Nykaa first-party) | **Sold by store** |
| Anything else | **Third-party seller**, with the marketplace seller rating if the page has it |

Day-7 answers are stored per seller. Once a seller has enough answers, show "x of y buyers got it on time".

### 3.3 Alert engine

For each tracked pair `(user, product, size, target)`, after every snapshot:
- **Price alert:** in stock in that size, price ≤ target, and either it wasn't true at the last check or the price dropped ≥ ₹100 since the last alert.
- **Restock alert:** for "any price" tracks, the size went from out of stock to in stock.
- **Spam limits:** at most 1 alert per track per 6 h unless the price drops further. Free users' alerts are queued for 15 min, then re-checked so we never send a dead deal.
- **Choosing the store:** cheapest of the in-stock "Sold by brand/store" listings. A cheaper third-party listing is shown as a secondary line with its label. When prices tie, pick the store with the higher affiliate commission.

### 3.4 Clicks and affiliate

- Every Buy button goes to `https://<domain>/r/<alert_id>`. That logs the click (user, product, store, price) and redirects to the affiliate deep link.
- Deep links are generated by code: the network's deep-link format or API (EarnKaro / INRDeals / Cuelinks, per store). Check each network's rules on Telegram. **Cuelinks' Myntra campaign bans Telegram.**
- Conversions are pulled from each network's reporting API or export, where available, into a `conversions` table.

### 3.5 Payments (automatic)

- **Must check first:** Telegram requires digital goods sold inside bots to be paid in **Telegram Stars**. Decide on 30 Nov between:
  - (a) Stars, built into the bot and instant, with awkward payouts; or
  - (b) a Razorpay Payment Link opened outside Telegram, created per user via API with `telegram_id` in its notes. The `payment.captured` webhook sets `pro_until`, and nobody marks users by hand.
- Razorpay or Instamojo KYC still needs to start today, whichever option we pick.

### 3.6 Jobs

| Job | When |
|---|---|
| Discovery (find or refresh listing URLs) | daily, and when a product is added |
| Snapshot fetch | every 10 min, or every 3–5 min for tracked listings during sale windows |
| Alert engine | after each snapshot batch |
| Channel auto-post | 3×/day, and instantly for drops ≥ 40% |
| Day-7 check-in | daily |
| Daily digest to admin group | 23:00 IST |
| Adapter health | every cycle |

### 3.7 Data model

```
products     id, brand, model, colourway, style_code, mrp, image_url
listings     id, product_id, store, url, store_product_id, affiliate_url, commission_pct, active
snapshots    listing_id, ts, size_uk, price, mrp, in_stock, seller, delivery_text, offer_text
sellers      store, name, label(brand|store|third_party), rating, delivered_ok, delivered_late, not_arrived
users        telegram_id, created_at, source(utm), plan(free|pro), pro_until
tracks       id, user_id, product_id, size_uk, target_price|null, active, created_at
alerts       id, track_id, listing_id, price, sent_at, delayed(bool)
clicks       alert_id|null, user_id, listing_id, ts
feedback     click_id, ordered(bool), arrived(on_time|late|not_yet|no), ts
payments     user_id, provider, amount, status, ts
conversions  network, store, order_value, commission, status, ts
events       user_id, name, props_json, ts       ← everything else, for funnel metrics
```

Only snapshot rows that change are stored. That keeps the table small and makes "lowest price seen" a cheap query.

### 3.8 Metrics (automatic daily digest)

Users, **qualified requests** (shoe + size + target), tracks per user, instant-answer views, alerts sent (free/pro), alert → click rate, clicks per store, pro passes bought, day-7 answers, and adapter health per store. These map one-to-one to the decision gates in `next-steps.md`.

## 4. Build schedule (Piyush)

| Day | Build | Done when |
|---|---|---|
| **30 Nov** | Store spike: for each of the 4 stores, `discover` + `fetch` on 3 products. Payments decision (Stars vs Razorpay link). Repo, VPS, bot token. | Per-size price, stock and seller come back for ≥3 stores |
| **1 Dec** | All 40 products seeded; adapters for working stores; snapshot worker + DB; health check | Snapshots updating unattended for 12 h |
| **2 Dec** | Bot setup flow + instant answer + `/mypairs`; free-plan limit; landing page "Start" deep link with UTM | A friend can go from link to instant answer in < 30 s |
| **3 Dec** | Alert engine (price + restock, delays, spam limits); `/r/` redirect + affiliate links; channel auto-poster; payments | An end-to-end alert fires on a real price change |
| **4 Dec** | Day-7 check-in, daily digest, error alerts; dry run with 5 friends; fix | 24 h unattended run with no failures |
| **5–15 Dec** | Live. Only fixes and adapter maintenance. | — |

Cut order if behind: channel auto-poster → day-7 check-in → payments. Payments matter for the go/no-go call, so they can't slip past 8 Dec.

## 5. Risks

| Risk | Mitigation |
|---|---|
| A store blocks normal requests | Official affiliate feed or API; otherwise drop the store. The bot says so honestly. Never bypass. |
| Wrong per-size stock (false "in stock") | Re-check before sending. Free users' alerts are re-checked after the 15-min delay. Track alert accuracy in the digest. |
| Deals gone in minutes | Faster polling for tracked listings during sales. Pro is instant. |
| Telegram payment rules | Decide Stars vs external link on 30 Nov. |
| Affiliate link rules on Telegram | Get written OK from each network. Use a network that allows it for each store. |
| Low reach (r/SneakersIndia removes promo) | Friend posts real deals in r/SneakerDeals_India, plus WhatsApp and Instagram. The public channel is the shareable surface. |
