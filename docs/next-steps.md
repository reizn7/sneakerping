# Next steps: demand test (29 Nov → 16 Dec 2026)

Built from: Reddit research (`research/voice-of-customer.md`), the ChatGPT report (`india_sneaker_mvp_comprehensive_research_nov_2026.docx`) and `early-actions.md`.

## What we're testing (one sentence)

**"Tell us the shoe, your UK size and your target price. We'll message you on Telegram the moment it's buyable in your size at or below that price, and we'll show who the seller is."**

Changes from the original brief, based on the research:
- **Price band:** the people actually hunting are on **₹2–8k sale prices** for ₹6–12k models, not ₹8–20k premium pairs.
- **Stores:** **Myntra, Ajio, Flipkart, Nykaa Fashion (Nike)**. Flipkart is mentioned as often as Myntra. Superkicks and VegNonVeg barely appear in deal talk, so they're optional.
- **Seller shown on every alert:** "Sold by brand/official" vs "third-party seller". Fakes on the marketplaces are the second-biggest pain.
- **Pricing:** free first. Offer a refundable **₹49–99 one-month priority pass** only to people who've had a useful alert. Drop the ₹699/year founding plan for now.
- **Distribution:** r/SneakersIndia removes promo, so post real size-specific deals in **r/SneakerDeals_India** (deal posts are allowed there) and answer "where/link?" questions. Plus WhatsApp groups of friends and Instagram.

## Launch SKUs (15, ranked by Reddit mentions)

ASICS Gel-1130 · Gel-NYC · Gel-Kayano 14 · adidas Samba OG · Spezial · SL 72 · Puma Palermo · Speedcat · NB 530 · NB 1906R · NB 9060 · Nike P-6000 · AF1 '07 · Vomero 5 · Onitsuka Mexico 66

## Who does what

### Today / tomorrow (29–30 Nov), both
- [ ] Agree this page, especially the decision gates at the bottom.
- [ ] Start everything that waits on someone else's approval (`early-actions.md`): EarnKaro (instant), INRDeals (Nykaa Fashion), Razorpay **and** Instamojo KYC.
- [ ] Skip Nykaa direct (needs 5k followers) and Cuelinks for Myntra (bans Telegram).
- [ ] Message the r/SneakerDeals_India and r/SneakersIndia mods. Ask whether size-specific deal posts that link a free bot are OK.
- [ ] Reserve the bot name in @BotFather. Create the public channel and the admin group.

### Piyush (tech): everything automated

Full spec and day-by-day schedule: [`product-plan.md`](product-plan.md). In short:
- [ ] **30 Nov:** store spike (per-size price, stock and seller from Myntra, Ajio, Flipkart, Nykaa). Decide Telegram Stars vs Razorpay link. Set up VPS and bot token.
- [ ] **1 Dec:** 40 products seeded, auto-discovery of listings, snapshot worker running unattended.
- [ ] **2 Dec:** bot setup flow + instant answer in your size.
- [ ] **3 Dec:** automatic alerts (price + restock), click-counting redirect, affiliate links, channel auto-poster, payments.
- [ ] **4 Dec:** day-7 check-ins, daily metrics digest, error alerts, 24 h unattended dry run.

No human in the loop: no hand-approved alerts, no manual paid-user marking, no hand-collected URLs. If a store blocks normal requests, use its official affiliate feed or drop it.

### Friend (non-tech)
- [ ] 1–2 Dec: spot-check the bot's auto-discovered listings and seller labels (does the link really match the shoe?). Report mismatches; don't fix them by hand.
- [ ] Buy a Snatchfy pass and benchmark 10 exact shoe-and-size pairs against our results for 7 days.
- [ ] Landing page (one line, "Start on Telegram" button, affiliate disclosure, privacy/refund pages).
- [ ] From 3 Dec: post 1–2 real deals a day in r/SneakerDeals_India with size and seller noted. Answer "where/link?" comments. Same in WhatsApp and Instagram.
- [ ] Reply to every bot DM. Log each "do you have UK__?" request.
- [ ] 10 short chats with users (the interview prompts are in the ChatGPT report, Appendix B).

## Decision on 16 Dec

Count only **qualified requests**: a real person who submitted shoe + UK size + target price.

| Outcome | Evidence |
|---|---|
| **Build v1** | ≥100 qualified requests · ≥30% add a second pair or come back · ≥10 confirmed purchases via our links · ≥10 paid passes |
| **Iterate** | People sign up and engage, but stock accuracy, coverage or clicks are weak. Fix the weak step and run again over Christmas/New Year sales. |
| **Pivot** | Requests come in but nobody pays or buys. Show a size-demand report to boutiques at the Indian Sneaker Festival (19–20 Dec). |
| **Stop** | <30 qualified requests after real distribution effort. |

## Still unconfirmed
- Exact Myntra winter sale dates.
- Whether EarnKaro and INRDeals allow links in Telegram (ask in writing).
- Whether each store's per-size data can be read reliably. That's the 30 Nov spike.
