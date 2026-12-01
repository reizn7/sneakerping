# Voice of customer: Indian sneaker buyers (Reddit + forums)

Researched 29 Nov 2026. Raw data in [`raw/`](raw/), scripts in [`scripts/`](scripts/).
Quotes are paraphrased; follow the links for the originals.

## TL;DR

1. **The pain is real and it is about size.** The single most repeated story is "I wanted model X in colour Y, my size was out of stock everywhere, I kept checking for weeks or months." People say they check stock daily, keep wishlists for 1–2 years, and buy the wrong size or a colour they don't love because theirs was gone.
2. **The buyer is a deal hunter, not a premium buyer.** The median price mentioned across ~10k price mentions is **₹4,800**; most fall between ₹2k and ₹6k. The celebrated wins are well-known models at 50–80% off: Palermo at ₹2k, Gel-1130 at ₹3k, Samba at ₹4.4k, P-6000 at ₹4.5k.
3. **"Is this a good price / will it go lower?" is constant.** About 10% of all posts (2,300 of 23k) ask some version of it. People crowd-source price history in the comments ("I got it for 4k three months ago on Flipkart").
4. **Deals disappear in minutes and are often size-specific.** Comment threads under deal posts are full of "where?", "link pls" and "out of stock now". Whoever learns about a deal first wins.
5. **Trust is the second pain, and it hits marketplaces too, not only resellers.** Fakes from third-party sellers on Flipkart, Myntra and Ajio are a hot topic, and people no longer trust the Poizon legit-check app. Resellers (Culture Circle, Hypefly, Dawntown, Mainstreet, Kicksmachine) have a steady stream of non-delivery and refund horror stories. Scarcity pushes people to risky sellers: "I'd been trying to find it for 5 months, so I took a leap of faith."
6. **Free alternatives already exist and are used.** The subreddits themselves, WhatsApp deal channels, a deals subreddit and one-person affiliate deal posters all compete here. Builders who launched trackers on Reddit (Snatchfy, a Telegram deals bot, a "sneaker platform") got **near-zero engagement**, and r/SneakersIndia auto-removes deal and self-promo posts.

**What this means:** demand for "tell me when my size of shoe X drops below ₹Y" is clearly there. The hard parts are **distribution** (the main sub bans promotion) and **speed**, more than the idea itself.

---

## 1. Sources and method

Reddit blocks unauthenticated scripts. JSON endpoints return "blocked by network security" even from a residential IP, and HTML pages return a JavaScript bot-check page. So the posts and comments come from the **[Arctic Shift](https://arctic-shift.photon-reddit.com) archive**, a public mirror of Reddit data that is current to Nov 2026. It was fetched with `curl_cffi`.

| Source | What | Volume | Period |
|---|---|---|---|
| r/SneakersIndia (158k members) | all posts | 14,927 | Mar–Nov 2026 |
| r/SneakerheadsIndia (40k) | all posts | 6,585 | Jun–Nov 2026 |
| r/SneakerDeals_India (21.5k) | all posts | 1,200 | Dec 2025–Nov 2026 |
| r/SneakersOfferIndia (7k) | all posts | 218 | Feb–Nov 2026 |
| Comment threads | 32 hand-picked high-signal threads | 979 comments | — |
| TechEnclave (Discourse forum) | sneaker-related topics | ~10 relevant threads | 2025–2026 |

Method: keyword theme tagging over all posts ([`scripts/themes.py`](scripts/themes.py)), then reading the top threads per theme and their comments.

**Gaps:** big general subs (r/IndianFashionAddicts at 588k, r/IndianStreetWear, city subs) could not be searched because the archive's full-text search timed out. Instagram, YouTube comments and Quora were not covered. Reddit over-represents young, online, male, metro buyers.

## 2. Community map

| Community | Role | Notes |
|---|---|---|
| r/SneakersIndia | Main hub: Help (30%), New Pickup (26%), Discussion (22%), SCAM ALERT | ~2,000 posts/month. **Deal and buy/sell posts are auto-removed** and redirected to the subs below. Order issues go to a megathread. |
| r/SneakerheadsIndia | Mixed: half the posts are **Want To Sell / Want To Buy** | Small resellers post weekly "Saturday steals" with in-hand stock. |
| r/SneakerDeals_India | Deal sharing | Grew from ~13 posts/month (Dec 2025) to **412 in Oct 2026** (festive sales). |
| r/SneakersOfferIndia | Affiliate deal posting | One account wrote 89 of 218 posts, with affiliate short links and a WhatsApp channel. |
| r/BuySellSneakersIndia | P2P resale | Where the main sub sends buy/sell posts. |
| WhatsApp channels | Instant deal pings | Linked repeatedly from the deal subs. Posters say deals are gone before they finish cross-posting. |
| TechEnclave | Older tech-forum crowd | Thin on sneakers. Points newcomers to r/SneakersIndia. |

Note: r/SneakersIndia has **158k** members, not the ~85k in the original brief.

## 3. Findings in detail

### 3.1 The hunt: a specific model, colour and size

Recurring stories (r/SneakersIndia unless noted):
- Hunted one New Balance model **for almost 2 years** across stores in Bangalore and online, then finally found it ([1x0l6wi](https://www.reddit.com/r/SneakersIndia/comments/1x0l6wi/)).
- Checked an Onitsuka colourway **online every day for 3 months** after it went out of stock, including the Delhi stores ([1y3f9q7](https://www.reddit.com/r/SneakersIndia/comments/1y3f9q7/)).
- Chuck 70 black in UK10 out of stock everywhere for weeks. Converse told them there's no restock schedule. Several replies said they were waiting too, for a month or more, in size 8 ([1wyil52](https://www.reddit.com/r/SneakersIndia/comments/1wyil52/)).
- P-6000 colourways "out of stock everywhere, will it come back?" A thread of people asking where, plus "UK8 out of stock" ([1upnumg](https://www.reddit.com/r/SneakersIndia/comments/1upnumg/)).
- Gel-1130 black: out of stock everywhere or ₹6k, while "people here buy it for ₹3k" ([1xfpovs](https://www.reddit.com/r/SneakerheadsIndia/comments/1xfpovs/), [1unesdv](https://www.reddit.com/r/SneakersIndia/comments/1unesdv/)).
- Settling for less: bought UK10 because UK9 was gone, then the shoe they actually wanted came back in UK9 a few days later ([1xaj90v](https://www.reddit.com/r/SneakersIndia/comments/1xaj90v/)). Bought Dunks they now find ugly because nothing else was in their size ([1xvxnke](https://www.reddit.com/r/SneakersIndia/comments/1xvxnke/)).
- **Edge sizes suffer most.** UK11–13 buyers say big sizes are "super hard to find in India" and sell out first in sales ([1xyrd0x](https://www.reddit.com/r/SneakersIndia/comments/1xyrd0x/), [1wutw31](https://www.reddit.com/r/SneakerheadsIndia/comments/1wutw31/)). Small sizes (UK5) show up too ([1w8odm3](https://www.reddit.com/r/SneakerheadsIndia/comments/1w8odm3/)).
- Some people already **DIY this**: one user built a bot tracker for sale season and got Air Max 95s at ~60% off ([1x3wf9j](https://www.reddit.com/r/SneakerheadsIndia/comments/1x3wf9j/)). Another kept a tracker on Spezials until they hit 50% off ([1wz0xur](https://www.reddit.com/r/SneakersIndia/comments/1wz0xur/)). A newcomer asked whether people who get Kayanos under ₹6k "use price trackers or search manually" ([1tmfoz7](https://www.reddit.com/r/SneakersIndia/comments/1tmfoz7/)).

### 3.2 Deals vanish in minutes

- Nike's sale: "everything out of stock in 4 minutes". App and site crashed, and people spammed the payment button ([1wud0x9](https://www.reddit.com/r/SneakersIndia/comments/1wud0x9/)).
- Palermo for ₹200 on Flipkart (950 upvotes, 178 comments). Most comments are "is there any way to order now?" and "how did you find it?". The finder said they were just scrolling Flipkart ([1wxflc1](https://www.reddit.com/r/SneakerDeals_India/comments/1wxflc1/)).
- New Balance at 92% off on Ajio: gone by the time the poster finished cross-posting, and others found it out of stock within minutes ([1wdoncy](https://www.reddit.com/r/SneakerDeals_India/comments/1wdoncy/)).
- A P-6000 at ₹4k, "only UK8 left". The thread is a chain of "where bro?", "UK7?", "out of stock now" ([1to2fuc](https://www.reddit.com/r/SneakerDeals_India/comments/1to2fuc/)).
- Under "got it on sale" posts, the typical replies are "where was the sale?", "link pls", "which site?" and "how much card discount?" ([1sd0f3j](https://www.reddit.com/r/SneakersIndia/comments/1sd0f3j/), [1tdsypk](https://www.reddit.com/r/SneakersIndia/comments/1tdsypk/)). One buyer credited "a good samaritan in this sub" for a deal they then bought within minutes in their size.

### 3.3 "Is this a good price?" (price-history demand)

- About **2,300 posts (10%)** ask "steal or not?", "should I wait?", "will it go lower?" or "what's the lowest it's been?".
- "What's the cheapest I can get the P-6000 for, what's the lowest it's been, and in which sale?" (50 comments) ([1to2fuc](https://www.reddit.com/r/SneakerDeals_India/comments/1to2fuc/)).
- "Keep or cancel, does it go lower?" Answers: "this is the lowest" vs "I got it for 4k three months ago on Flipkart" ([1tza272](https://www.reddit.com/r/SneakerDeals_India/comments/1tza272/)).
- "Should I wait for Christmas?" Replies say the price is too high and quote prices from past sales ([1xq2urn](https://www.reddit.com/r/SneakerDeals_India/comments/1xq2urn/)).
- People have a sense of each model's fair price: "Gel-1130 under 4k", "SL 72 under 4k is a steal".
- **The effective price includes bank-card offers, coupons and SuperCoins.** Posts quote "4.4k after coupon and card discount". A tracker that shows only the listed price would miss what people actually compare.

### 3.4 Who the buyer is and what they want

Price points mentioned (about 10k mentions): **median ₹4,800**. ₹2–4k: 3,181 · ₹4–6k: 2,488 · ₹6–8k: 1,430 · ₹8–12k: 1,376 · ₹12k+: ~1,000.

Most-mentioned models (posts, all subs):

| Model | Posts | Model | Posts |
|---|---|---|---|
| New Balance (any) | 2,000 | Onitsuka Mexico 66 | 386 |
| ASICS Gel (any) | 1,041 | NB 9060 | 321 |
| AJ1 | 769 | NB 530 | 262 |
| Gel-1130 | 693 | Speedcat | 247 |
| Samba | 666 | Chuck 70 | 239 |
| AF1 | 572 | NB 1906 / 574 / 2002R | 221 / 211 / 180 |
| P-6000 | 452 | Vomero 5 | 208 |
| Dunk | 427 | SL 72 / Evo SL / Spezial | 176 / 173 / 154 |
| Palermo | 420 | Gel-NYC / Gazelle / Kayano 14 | 149 / 134 / 88 |

Wishlist threads point the same way. Asked "what dream shoe do you want discounted?", people named Speedcat, Vomero 5, NB 9060/1906/740, Kayano 14, Gel-NYC, P-6000 and Chuck 70 ([1scfx1q](https://www.reddit.com/r/SneakersOfferIndia/comments/1scfx1q/), [1wlfmb8](https://www.reddit.com/r/SneakerDeals_India/comments/1wlfmb8/)). **Running shoes** (Kayano, Novablast, Cumulus, budget runners at ₹3–5k) are a large secondary group.

Where they buy, by post mentions: Nike 1,918 · Adidas 944 · **Myntra 696 · Flipkart 695 · Ajio 450** · Amazon 146 · Nykaa 126 · Culture Circle 121 · Crepdog 96 · Tata CLiQ 91 · Hypefly 86 · VegNonVeg 67 · Superkicks 60. **Flipkart matters as much as Myntra** for this crowd. Most of its listings come from third-party sellers.

### 3.5 Trust: fakes and non-delivery

**On marketplaces:**
- "Flipkart delivering copies of NB 530" (160 comments). The top comment (158 upvotes) says **not to trust Poizon because it passes everything**. Others say they had a known fake pass Poizon ([1x80rpv](https://www.reddit.com/r/SneakersIndia/comments/1x80rpv/)).
- Fake NB from Ajio ([1vqvdvp](https://www.reddit.com/r/SneakersIndia/comments/1vqvdvp/)), from a Myntra sale ([1wzx8ld](https://www.reddit.com/r/SneakersIndia/comments/1wzx8ld/)), and a Spezial from Tata CLiQ ([1uf4gh6](https://www.reddit.com/r/SneakersIndia/comments/1uf4gh6/)).
- "Is seller X legit?" is a standard question, about Flipkart sellers like HSAtlas, Truecom Retail and Westbury ([1wwgs1w](https://www.reddit.com/r/SneakerDeals_India/comments/1wwgs1w/)). Buyers look for "sold by Nike India Pvt Ltd" or "seller is ASICS India" as a trust signal. Some suspect returned fakes get resold.
- Sale-day failures: Flipkart sellers cancelling and re-listing higher, three times in one case ([1x2eyn8](https://www.reddit.com/r/SneakerDeals_India/comments/1x2eyn8/)). Nike cancelled an AF1 after the sale ([1xcagyk](https://www.reddit.com/r/SneakersIndia/comments/1xcagyk/)). A Myntra sale order with Insider early access was never delivered ([1x9qhei](https://www.reddit.com/r/SneakersIndia/comments/1x9qhei/)).
- Nike India, now run by Nykaa, is widely disliked: wrong boxes, size mix-ups, refused replacements ([1wkqqhn](https://www.reddit.com/r/SneakersIndia/comments/1wkqqhn/), [1xsmpzp](https://www.reddit.com/r/SneakersIndia/comments/1xsmpzp/)).

**Resellers:** a steady stream of SCAM ALERT posts (108 in 8 months on r/SneakersIndia):
- Culture Circle: "can't procure at this price, pay more", cancelled tracking, used shoes delivered ([1wd7z32](https://www.reddit.com/r/SneakersIndia/comments/1wd7z32/), [1xcdz77](https://www.reddit.com/r/SneakersIndia/comments/1xcdz77/), [1xhinfa](https://www.reddit.com/r/SneakerheadsIndia/comments/1xhinfa/)). The sub mocks buyers who still order there.
- Dawntown: months without delivery, ignoring a consumer court case ([1skrog7](https://www.reddit.com/r/SneakersIndia/comments/1skrog7/), [1ubpjn2](https://www.reddit.com/r/SneakersIndia/comments/1ubpjn2/)).
- Mainstreet: no refund 4+ months after cancelling, "same day shipping" not shipped in 10 days ([1y5z9n5](https://www.reddit.com/r/SneakersIndia/comments/1y5z9n5/), [1wtzflx](https://www.reddit.com/r/SneakersIndia/comments/1wtzflx/)).
- Hypefly ghosting ([1tbqcxg](https://www.reddit.com/r/SneakersIndia/comments/1tbqcxg/), [1y1xvyq](https://www.reddit.com/r/SneakersIndia/comments/1y1xvyq/)). Crepdog sent one real shoe and one fake ([1to627q](https://www.reddit.com/r/SneakersIndia/comments/1to627q/)). Kicksmachine ([1x3yqwd](https://www.reddit.com/r/SneakersIndia/comments/1x3yqwd/)).

**The link to the hunt:** people order from risky sellers *because* the shoe isn't available anywhere trusted in their size. The Culture Circle buyer said the shoe wasn't available anywhere in India and they'd been trying for 5 months.

### 3.6 Existing alternatives and how they're received

| Alternative | Reception |
|---|---|
| The subs themselves ("link pls") | The default. Free, but you have to be online at the right minute. |
| WhatsApp deal channels | Linked often. Posters admit deals are gone before they finish cross-posting. |
| r/SneakersOfferIndia affiliate posters | Mostly one person. Low engagement, some "fake / karma farming" accusations. |
| [Snatchfy](https://www.reddit.com/r/SneakersIndia/comments/1t7vn7u/) (multi-store price site) | Launch post: 0 comments, 2 upvotes. "How do you track prices?" post that links Snatchfy: 2 comments, one of which reads like a plant. "Snatchfy v2": 1 comment. **No organic mention found.** |
| "sneakerlootsind" Telegram bot (Amazon deals, 4×/day) | **Removed by mods** and redirected to r/SneakerDeals_India ([1xlqg7w](https://www.reddit.com/r/SneakersIndia/comments/1xlqg7w/)). |
| "Sneaker platform with price comparison, legit checks…" survey | 1 comment ([1v82l55](https://www.reddit.com/r/SneakersIndia/comments/1v82l55/)). |
| BuyHatke, Nike app wishlist, brand "notify me" | Mentioned in passing. Single-store. BuyHatke is Flipkart/Amazon-centric. |
| Sneakopedia | Mentioned once as another price site. |
| Poizon / CheckCheck legit-check apps | Widely used, increasingly distrusted. |

**Takeaway:** tools announced by their builders get ignored or removed. Deals shared by peers get hundreds of comments. Distribution has to come from being *useful inside the conversation* (answering "where/link?"), not from launch posts.

### 3.7 TechEnclave (other forum)

Little sneaker content. The useful bits back up the Reddit findings:
- A buyer looking for AJ1 Low Chicago found adult sizes out of stock on Nike and not shown on VegNonVeg's site, and was told to try offline stores, Instagram resellers ("risky, some send fakes") or importing ([413221](https://techenclave.com/t/where-to-buy-air-jordan-1s-in-india/413221)).
- Puma is "40% off 365 days a year", and its own site's prices are often higher than Amazon's, so people compare across sites ([430987](https://techenclave.com/t/puma-end-of-the-season-sale-coupon/430987)).
- Sale items often have no returns or warranty, which raises the stakes on getting the size right ([410826](https://techenclave.com/t/no-warranty-on-end-of-season-sale-products/410826)).

## 4. Implications for the idea

| Earlier assumption | What the conversations show |
|---|---|
| Target ₹8–20k general-release premium pairs | The active crowd hunts **₹2–6k deals on ₹6–12k list-price models**. Premium hunters exist but are fewer. |
| Comparison across stores is low-value because of MRP parity | Parity holds at full price. In sales, prices differ by store **and by size**, minute to minute. Timing beats comparison. |
| Trust problem = resellers | Also **marketplace third-party sellers**. "Sold by the brand" vs "random seller" is a signal people already use. |
| Alerts are the product | Alerts plus "is this a good price?" price history are both demanded. History may be the better hook because it's useful even when nothing has dropped. |
| Launch via Reddit post | Promo gets removed or ignored on the main sub. The deals sub allows deal posts. Being the one who answers "where?" is the channel. |

**Affiliate math adjusts down:** at a ~₹4.8k typical basket and ~4–8% commission, that's roughly **₹200–400 per sale**, before returns.

**MVP-relevant signals:**
- Size is non-negotiable. An alert without size-level stock is noise.
- Speed matters (minutes), especially in sale windows like Myntra EORS, Flipkart BBD and Nike EOSS.
- Show the seller (brand or official vs third party) next to the price.
- Show the effective price with common card offers, or at least flag that an offer exists.
- A focused list works: Gel-1130, Samba, Palermo/Speedcat, P-6000, NB 530/9060/1906, Spezial/SL 72, Mexico 66, AF1/Dunk, Chuck 70, Vomero 5, Kayano 14/Gel-NYC.

## 5. Open questions Reddit can't answer

- **Would people pay?** No one on Reddit discusses paying for alerts. Everything they use is free. Only a test can answer this.
- Would people DM a bot or join a channel run by a stranger? WhatsApp channels get joins, but there's no data on how many stay.
- How common are "personal" waits (one model in one size for weeks) versus opportunistic deal browsing? Both show up. The ratio is unknown.
- Women's sizing and models are under-represented here (one post noted few options for women).
