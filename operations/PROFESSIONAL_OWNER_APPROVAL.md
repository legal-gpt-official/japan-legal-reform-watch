# Professional owner review — 2026-12-01 JST
Status: HOLD for coordinated release. Internal integration tests passed,
live provider acceptance and legal/hosting approval outstanding.

## Decisions for one owner review (no secret values)
1. Hosting: recommended existing legal-gpt.com WordPress/hosting for sales
   page, reviewed samples and completion page; GitHub Pages free dashboard
   remains free. Alternative: retain current design only if Pages commercial
   use policy is resolved. No DNS change assumed. Existing direct checkout
   entry points must be reviewed. Keep existing Stripe URLs and product.
2. Tax: confirm actual tax treatment and whether to use Stripe Tax.
   Current auto-tax disabled; USD 19/190 base amounts. No assumption of
   exemption. Confirm actual currency/renewal amount and external fees.
3. Privacy: confirm actual Stripe/Resend/GitHub/Cloudflare/Jetpack contracts,
   applicable plans and settings. Review APPI Art 28 basis and measures;
   no passwords, keys, customer records or private contracts in public git.
4. Test mode: authorize only intended sandbox context, separate test product
   and owner-controlled test inbox. No real card charge. Test subscriptions
   must not be read by production sender. Avoid changing production secrets.
5. Approve final JA/EN/ZH terms and sales/privacy disclosure after real
   screens and actual terms are verified. Publish original page IDs,
   not duplicate drafts. Explicit separate live release approval.

## Test and release sequence
- Recheck current main and candidate, exact sample hashes, live account,
  6 Payment Links, 2 prices, active subscriptions and portal settings.
- Sandbox: create isolated test product/price/link(s) only after permission;
  complete test card checkout, confirm session language/area, subscription
  entitlement, current email, interval and cancellation. Test-only sender
  must use test credentials and allowlisted recipient, private output,
  no production state writes. Validate monthly/daily mail with owner inbox.
- Browser: desktop/mobile sales and final checkout screens in JA/EN/ZH,
  consent link, totals and subsequent billing, cancel and switch intervals,
  area selection/correction, completion redirect and sample downloads.
- Hosting gate: prepare alternative sales and completion pages privately,
  verify served links and assets, free dashboard remains intact. Review
  CTA changes before deployment. No extra hosting bill without approval.
- At cutover: preserve private snapshots, approve effective date, align
  published legal pages, existing product/copy/links, backend flags and
  frontend activation as one controlled release. Existing URLs are live;
  avoid misleading interim state. No charge or mail to real users for tests.
- Read back every step and verify production without creating a real
  subscription; monitor normal scheduled delivery and aggregate evidence.
  Stop on mismatch, no blind retries/automatic payment reversal.
- Detailed explainer email remains disabled pending separate Dots project.
