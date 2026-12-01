# Do-early checklist (start 29–30 Nov)

These depend on someone else's approval, so start them before writing code. All rates and
rules were checked on 29 Nov 2026 from public pages. Re-check inside each dashboard,
because networks change terms often.

## 0. First, about 45 minutes: give the applications something to point at

Every affiliate network and Razorpay asks for a "website / traffic source". Have these
ready **before** applying:

1. **Pick a name.** Then in Telegram, use **@BotFather** → `/newbot` to reserve the bot username.
   Create the **public channel**, and a private **admin group** with the bot added.
2. **A one-page landing site** (Carrd, or the old Vercel setup) with:
   - one line on what we do and a "Start on Telegram" button;
   - an **affiliate disclosure** line;
   - footer pages: **Privacy, Terms, Refund policy, Contact** (email). Payment providers check
     for these, and the refund policy is where the "full refund if we don't launch" promise goes.
3. **A short pitch to paste into every application:**
   "Telegram bot and channel that alerts Indian sneaker buyers to price drops and restocks
   in their UK size. Organic traffic only (Reddit, Instagram, WhatsApp, Telegram). No paid ads."
   Most campaigns ban paid social ads with affiliate links, so don't run any.

## 1. Payments: start Razorpay and one backup today

### Razorpay (main choice: trusted, Payment Pages, no code needed)

Review takes about 3–4 business days. Individuals without GST can sign up.
[KYC docs](https://razorpay.com/docs/payments/business-types-kyc-documents?preferred-country=IN) · [FAQs](https://razorpay.com/docs/payments/faqs?preferred-country=IN) · [Activation help](https://razorpay.com/docs/payments/account-activation-support)

1. Sign up at **dashboard.razorpay.com** with your mobile and email.
2. **Business type:** *Individual / Unregistered*.
3. **PAN:** your personal PAN. Identity is auto-fetched from CKYC; if that fails, video KYC / DigiLocker is the fallback.
4. **Category:** pick the closest software or digital-services category. **Description:** paste the pitch from section 0.
5. **Website:** the landing page URL. If the form offers "no website", give the Telegram channel link.
6. **Bank account:** a savings account in the **same name as the PAN**.
7. Submit, then answer any document requests quickly. Each back-and-forth adds a day.
8. **Once active**, create a **Payment Page**:
   - Item: *Founding member, ₹699, one-time, no auto-renew*.
   - Add a **required custom field "Telegram username"**. The bot matches paid users on it.
   - Put the refund terms on the page.

Fees are about 2% + GST per payment.

### Backup, applied for the same day: Instamojo

PAN, bank account and KYC only. Usually 1–2 days. About 2% + ₹3 per payment.
Use whichever of the two activates first.

### Last resort: a UPI QR

PhonePe Business or Paytm for Business is instant. The buyer pays, then sends their UTR and
Telegram username, and you mark them paid in `paid_users` by hand. That's fine for 15
payments, but it looks less trustworthy.

## 2. Affiliates: apply in this order

The test needs one confirmed sale, and the first links are needed by about 3 Dec.

| # | Network / program | Gives us | Speed | Notes |
| --- | --- | --- | --- | --- |
| 1 | **EarnKaro** (earnkaro.com or app) | Myntra (listed up to 10%), Ajio, Nykaa, Tata CLiQ | Instant | Fastest day-1 links. Myntra orders track within about 36 h. No commission if the buyer pays with Myntra Credits. Check its terms on Telegram sharing. [Myntra on EarnKaro](https://earnkaro.com/blog/how-to-earn-money-by-becoming-a-myntra-affiliate) |
| 2 | **INRDeals** (inrdeals.com) | **Nykaa Fashion**, pre-approved, up to 6.8%, which also covers Nike.in + Foot Locker | Fast | Also email them about **Super Affiliate API access** for Nykaa Fashion (eligibility isn't public). [Campaign](https://inrdeals.com/campaigns/nykaa-fashion-affiliate-program) |
| 3 | **Cuelinks** (cuelinks.com) | **Superkicks**, Ajio | 1–2 days, sometimes slower | After signup, add the Telegram channel as a "channel" for approval. ⚠️ **Cuelinks' Myntra campaign bans Telegram**, so don't use Cuelinks for Myntra. VegNonVeg on Cuelinks is **paused**. [Superkicks](https://www.cuelinks.com/campaigns/superkicks-affiliate-program) · [Myntra rule](https://www.cuelinks.com/campaigns/myntra-affiliate-program) · [Ajio](https://www.cuelinks.com/campaigns/ajio) |
| 4 | **Admitad** (admitad.com/in) | Myntra (about 7% new / 3.5% repeat), **VegNonVeg CPS**, maybe adidas | Days; may decline low-traffic publishers | Worth it for VegNonVeg. [Myntra on Admitad](https://www.admitad.com/in/blog/myntra-affiliate-program) |
| 5 | **Nykaa Affiliate Program (direct)** (affiliate.nykaa.com) | 8% flat | Up to 2 weeks | **Needs 5K+ followers.** Skip unless one of you has that, and use INRDeals for Nykaa instead. Your NAP email must match your Nykaa account email. [NAP](https://affiliate.nykaa.com) · [Commission](https://affiliate.nykaa.com/commission.html) |

- **adidas.co.in:** check for it inside Admitad, Cuelinks and INRDeals once you're in. Listed rates are low-confidence.
- **PAN and bank details** are needed by every network for payouts. Keep them handy.
- **What this means for the code:** the `affiliate_url` column will mix EarnKaro, INRDeals and
  Cuelinks links. That's fine, because `/r/{alert_id}` just redirects. For the commission tiebreak,
  add a `commission_pct` column to `listings`.

## 3. Other things to start early

- **Google Sheet.** Create it with the tabs listed in `CLAUDE.md` (local CSVs stand in for it while we build). Cloud setup waits until Piyush decides.
- **Reddit rules.** Read the r/SneakersIndia and r/SneakerheadsIndia self-promotion rules, and
  **message the mods** asking whether a free EORS price-by-size post is OK. One approved post is
  worth more than anything else on the channel list.
- **Distill.io.** Create an account and check whether webhooks need a paid plan. Only needed if the store spike says so.
- **Snatchfy pass (₹99).** Buy it on **4 Dec** so its one month covers the whole sale.
- **Go/kill numbers.** Write them down and agree them: go = 300 users with a size / 15 paid / 25% CTR / 1 sale; kill = < 100 users or < 5 paid.
