# Professional release operator checklist — no live changes authorized by this document

Scope: daily EN/JA/ZH, prioritized briefing, recorded milestones, monthly English
PDF and XLSX. Detailed explainer email stays OFF until separate Dots decision.

## A. Evidence and staging (development)
- Exact reviewed sample source f37182fc538af6fa1d93c2396dcff4a9b233f5dc;
  artifact 15378279512; prior structural and visual review recorded.
- Final isolated test/import run 46448443858: PASS (1359 passed, 1 explicit skip, 0 failed); sample commit 383f51023f606b544b39d5f436e9bc2b6aeeeed0. Exact six files and pinned hashes verified; professionalEnabled false. No automatic retries.
- Verify real responsive browser behavior, links and checkout-disabled state.
  Confirm no live billing/portal URLs in sample mail. Review a selection of
  official dates and related sources against the original materials.
- Compare current main against feature branch; preserve newer official records,
  evidence and generated site content. Do not overwrite newer public data.
  Remove temporary review workflow before merge.

## B. Private Stripe read-only preflight
- Use owner's approved connection or Stripe Dashboard; no secret keys in chat.
  Confirm live mode, exact existing product, two active USD prices (1900 / 19000
  cents, recurring monthly / yearly), same six Payment Links and quantity 1.
  Check actual product name/description, tax and adaptive pricing/local currency,
  any promotion/trial, displayed total, next charge, and final confirmation.
- Confirm checkout area options and required field, exact language metadata
  jlrw_language=en/ja/zh-Hans for each link, subscription product, successful
  redirect and mandatory terms consent. Check portal cancel mode at_period_end,
  proration and supported price/address changes. Check aggregate subscribers
  (including existing trialing/past_due grace status), no names/emails exported.
- If actual behavior differs from draft terms, reconcile before activation;
  do not assume prior zero subscribers remains current.
- Stripe setup script without --apply is plan-only, but its legacy checkout
  text is not Professional. Never run its --apply to update Professional.
  For final release, update existing product description and six existing
  payment-link texts in place, with actual approved language/plan texts from
  scripts/professional_checkout_candidate.py. Preserve IDs, price, link URLs,
  area values, metadata and portal configuration unless separately authorized.
  The Chinese text is a reference translation, not authoritative local advice.

## C. Legal and delivery approval
- Owner approves Japanese terms and EN/ZH reference translations, commerce
  disclosure and privacy treatment; verify contact, final effective date,
  tax and actual provider behavior. Publish and verify external legal pages.
- Use separate Stripe test-mode and authorized test email to verify delivery
  behavior, no charge and no real recipients. Check Resend verified sender,
  limits, attachment size and test result. Provider accepted != inbox receipt.
- Owner accepts the bounded manual monthly recovery procedure and daily
  possible repeat listing. Maintain existing contract rights on rollback.

## D. Coordinated go-live, separate explicit approval required
1. Merge tested candidate with default-off storefront (after deleting one-time
   review workflow) only after reviewing latest main, conflict and publication
   effects. Existing paid offer and free public website must stay intact.
2. Confirm GitHub Actions vars ALERT_MONTHLY_REPORTS_ENABLED,
   ALERT_MILESTONES_ENABLED, ALERT_LOCALIZED_DAILY_ENABLED = true at approved
   cutover; ALERT_EXPLAINERS_ENABLED stays hard-disabled. Existing sender secret
   names remain unchanged; no secret values in public repo/log.
3. Align published terms, disclosure, Stripe product/checkout, confirm no
   discrepancy. Test actual approved service configuration before marketing.
4. Enable professionalEnabled and remove noindex only for approved offer;
   verify live landing page, six links, sample bytes and dashboard/thank-you
   locale behavior. Keep existing free services, data and SEO paths.
5. Observe the next normal scheduled daily update and next month-start. Do not
   dispatch the daily workflow solely to test real customer email. Check
   aggregate outcome and monthly renderer status. If delivery cannot meet
   advertised terms, stop new marketing/checkout and honor existing entitlements.

## Rollback
Hide new offer and stop accepting new subscriptions if required; reconcile
existing customer obligations before changing delivery flags. Retain verified
sample and legal revision evidence. Never undo customer payments or disable
promised delivery automatically. No public customer identifiers.

## Legal publishing materials (draft only)
- operations/wordpress-professional-terms.html: full JA/EN/ZH body with stable
  #jlrw-terms-en and #jlrw-terms-zh anchors. Keep existing page URL and title
  update; insert actual effective date and remove draft warning only after approval.
- operations/wordpress-professional-disclosure.html: replace only JLRW-specific
  section on existing commerce disclosure, preserve seller and general conditions.
- operations/PROFESSIONAL_PRIVACY_SUPPLEMENT_DRAFT.md: actual processor and
  cross-border review before final wording. No live changes.
- Confirm the existing contract population immediately before transition.

## Chinese terms and existing-contract transition gate
- Verify the Chinese reference translation at #jlrw-terms-zh on the published
  existing terms URL before enabling Professional. Chinese checkout/landing
  use that anchor; the shared dashboard/thank-you retain the legacy English
  fallback until the Professional flag is true.
- Recheck aggregate existing active/trialing/past_due subscriptions at cutover.
  If any exist, identify their applicable terms and entitlement; do not infer
  agreement to changed terms from payment, language selection or feature flags.
  Preserve existing terms/evidence and agreed rights; review Civil Code 548-4
  requirements or obtain any required consent before applying adverse changes.
  A zero count is evidence only at the time of the check.

## Legal GPT marketing integration — 2026-12-01 JST
- Existing public English introduction page ID 7369, URL
  https://legal-gpt.com/japan-legal-update-monitor/, template lp.php, read back
  unchanged (modified 2026-10-07T16:57:41 JST; 14 area links retained).
- Unpublished review section page ID 10055 created and read back as draft.
  It contains three benefit cards, USD 19/month and 190/year, renewal,
  first eligible monthly delivery, no back issues, EN/JA/ZH daily vs English
  monthly, legal links, and three localized Professional links. No direct
  Stripe checkout. Future offer links are not yet verified in production.
- A full-page clone request returned HTTP 403 (non-JSON response); cause not
  established. No clone was found afterward. Do not bypass access controls.
  The smaller standalone review section saved successfully. Never publish
  the duplicate review section as a separate public landing page.
- After coordinated launch approval, read original page again in edit context,
  preserve its template, SEO URL/title, existing free dashboard CTAs and all
  area links. Insert the reviewed section between hero and Problem sections;
  add internal #professional-plan anchor links beside hero and final free CTAs.
  Narrow the existing free-of-charge/warranty notice to the free dashboard;
  link Professional terms and preserve statutory rights. Keep paid checkout
  on the Professional landing page only. Do not edit the public introduction
  until the linked offer, samples, terms and checkout have been verified live.
- If full-page write remains blocked, use the site's authorized WordPress
  editor for a targeted change, then verify mobile rendering, link targets,
  original area links, published URL, free CTA and no direct checkout.
  Draft preview visual rendering and live destinations are not yet tested.

## Delivery recipient and Stripe list integrity gate
- Current expanded Stripe Customer email only; never deliver to historical
  Checkout customer_details when the current address is invalid, missing or
  deleted. Missing recipients require private review (aggregate only); retain
  daily records within the existing lookback and mark month-start delivery
  incomplete. Same-day idempotency and bounded recovery remain unchanged.
- Reject malformed subscription list pages, contradictory pagination and
  repeated cursors before mail or public queue advancement. Validate current
  customer email expansion and checkout metadata in actual Stripe test mode.
- This does not change grace-period eligibility (active/trialing/past_due),
  area fallback or pricing; reconcile those policies with real Stripe settings
  at cutover. No claim of exactly-once delivery beyond provider retention.

## Stripe account identity discrepancy — 2026-12-01 JST
- Prior sender-key preflight run 46454726106, job 141974456777: configured
  product exists and is active/live (HTTP 200), aggregate deliverable
  subscription statuses all zero; one matching active portal and period-end
  cancellation. Price and Payment Link read permissions returned HTTP 403.
- Owner's Stripe Dashboard screenshot on 2026-12-01 shows the exact configured
  product ID, USD 19 monthly and USD 190 annually, zero active subscriptions
  at both prices, and no trial shown. This supports the price/display evidence,
  not the full API, renewal, tax, metadata or Payment Link audit.
- ChatGPT-connected live Stripe account (same displayed account name) returns
  two different products priced USD 29 and 149 monthly, two nonmatching links,
  no portal configurations, and no such product for the configured product ID
  or its price list. Reauthorization did not change the observed account.
  Root cause unknown: do not assume either a separate account or a connector
  defect without further evidence. A matching display name is insufficient.
- HARD STOP on all Stripe mutation and cutover until the intended product,
  all six link URLs, portal and price IDs are confirmed in the same verified
  context. Never create replacement products/prices to work around a mismatch;
  never redirect the sender to the unrelated catalog. Do not broaden the
  existing sender key or request secret values in chat. No live settings changed.

## Professional conversion observation — no new analytics service
- The Professional offer loads the existing Cloudflare cookieless beacon only
  after the launch flag, sample-index and six distinct canonical link gates
  succeed. Preview offer page views are not deliberately counted. No new
  tracker, cookie, recipient identifier or customer data is added.
- Existing owner access report includes top request paths. Observe
  /professional/ and /alerts/thank-you.html where reported; absence from the
  top-N list is not zero traffic. Completion URL visits are unverified and
  may be direct or repeated, not proof of purchase. Compare aggregate verified
  Stripe subscriptions only after account identity is established. Do not
  report these page-view ratios as actual checkout or paid conversion rates.
- Before launch, verify rendering and beacon loading in real browser with
  the approved privacy notice; no external analytics provider is added.

## Staged sample and offer DOM integrity — 2026-12-01 JST
- Retrieved all five checked-in sample blobs at commit 9342b33 and verified
  SHA-256 against the reviewed manifest: 5/5 exact matches, including PDF and
  XLSX. Added a normal offline regression test that recomputes real file
  hashes and verifies the checked-in sample index against the staging pin.
- Offer must contain exactly one section for each language, exactly monthly
  and yearly anchors per section and exactly the five allowed sample anchors
  per section; missing/duplicate/extra anchors or a missing status element
  block activation before assigning links or displaying the live offer.
- Manifest validation is not a per-visitor hash check of sample downloads.
  Verify deployed bytes again at cutover and conduct a real browser test.

## Repeatable private Stripe structural audit — 2026-12-01 JST
- The two links returned by the connected Stripe account match the exact Pro/Team
  pilot URLs explicitly marked retired in setup_alert_billing.py. This further
  confirms that catalog must not be used to substitute for the configured digest.
  It does not establish why the current connection shows the pilot catalog.
- Added scripts/audit_professional_stripe.py, private GET-only, pinned to the
  configured product and the six canonical URLs read from alerts-config.js.
  Requires a separate restricted live read credential via private environment;
  never the sender key, no CI execution, no customer data output, no live writes.
  Explicit execution: python scripts/audit_professional_stripe.py --read-only-live
- Checks product, exact recurring USD amounts, six links and line items, required
  localized area values/labels, metadata, redirect, consent, no trial and portal
  capabilities. Reports tax, promotion and proration settings as observations,
  not an automatic policy decision. Structural pass never authorizes release.
  Provider/browser validation, legal and delivery review remain separate gates.
  If provider response shapes differ, stop and inspect rather than relax checks
  blindly. Do not request API keys in chat; no live audit executed here.

## Final offline regression — 2026-12-01 JST
- Run 46476404929, job 142051638585, exact tested SHA
  544702cdeac6d22597c83ffeaea3c338de4659bc, attempt 1: SUCCESS.
  Python compileall, Node syntax checks (offer, i18n, app, thank-you),
  pinned sample-byte verification and full unittest discovery all passed.
  1375 tests in 40.207 seconds: 1374 passed, 0 failed/errors, 1 skipped.
  Live explainer repository-state checks were run in report mode.
- Remove the isolated review workflow in the evidence-only follow-up commit.
  No implementation code changes in cleanup; no repeat CI or deployment.
- This is offline regression evidence, not proof of live checkout or successful
  paid delivery. Stripe account discrepancy, actual six-link settings, legal
  approval, test-mode end-to-end delivery and responsive browser checks remain
  open. Do not enable Professional or merge merely on this result.

## Stripe account identity follow-up — 2026-12-01 JST
- Connected context still lists one live account. An exact product-ID filtered
  list returned zero records; the inactive-product list also returned zero.
  Inactive Payment Links and active portal configurations returned zero.
  The prior direct product read returned "No such product". These observations
  do not prove whether the dashboard is in a different account/sandbox or the
  connector response differs from the intended live account.
- Public checkout URL retrieval could not be completed by the text browser;
  this is not evidence that the six links are inactive.
- Next required identity proof: compare the owner's Dashboard account ID
  (acct_..., distinct from the display name) and live/sandbox mode with the
  connected account's ID and mode. Stripe official account guide:
  https://docs.stripe.com/get-started/account
  Do not ask for keys, passwords, or verification codes in chat.
- If identity differs, authorize the intended live context. If identity and
  mode match but the exact product remains absent, treat the connector
  discrepancy as unresolved; use authorized private Dashboard verification
  or the already-prepared separate restricted-read audit, and escalate to
  provider support if necessary. No new Stripe objects or writes, no sender
  key expansion, no live mail or activation. Offline regression remains valid
  for the tested implementation; no rerun for this documentation-only change.

## Correct live Stripe account verified — 2026-12-01 JST (supersedes identity hold)
- Owner's Dashboard account ID differs from the previously connected retired
  pilot account. Correct account now authorized and direct live GET reads
  succeed. Use acct_1UJR7rLeF7mEJ4eA only for JLRW; never the old OSZg context.
  The identity discrepancy is resolved, not a Stripe connector defect.
- Configured prod_VK6Evr0VfNOZfD is active/live. Both active USD recurring
  prices match (1900/month and 19000/year, quantity 1, interval_count 1).
  Price IDs: month price_1UJS1tLeF7mEJ4eAucvQZnCA; year
  price_1UJS1tLeF7mEJ4eA9qIdisym. Tax behavior unspecified.
  All six active links match the configured URLs and their individual line
  item reads confirm exact price/product/currency/interval and quantity.
- All six have the required localized area dropdown with 15 options (all
  plus 14 areas), role and price metadata, required terms consent, no trial,
  and subscription role alert_digest. JA and ZH language metadata correct;
  both EN links lack explicit jlrw_language (delivery already falls back EN).
  All six use the legacy github.io completion URL with correct plan/lang.
  The canonical custom-domain and legacy completion URLs could not be
  retrieved by the current text browser; verify both in a real browser.
- Active/trialing/past_due subscription lists each empty and complete.
  Recheck at cutover; this is not proof of future zero subscribers.
- Unique active portal login URL matches config, email update, invoice history,
  payment method update, cancellation at period end, and subscription update
  price allowed; expanded subscription_update.products confirms both exact
  price IDs. Proration create_prorations. Quantity adjustment is marked
  enabled in the product entry while default_allowed_updates only permits
  price; verify actual portal UI cannot change quantity; do not assume it can
  or change this configuration without separate need.
- All six allow promotion codes, but active promotion-code list is empty.
  Automatic tax is false for all six; Stripe Tax settings status pending,
  no default tax behavior/code. Adaptive/local-currency behavior not exposed
  in the response; actual totals, currency, applicable tax treatment and
  renewal disclosure still require review. Do not infer tax exemption.
- The strict standalone audit intentionally would NOT yet pass: EN metadata
  and the canonical redirect differ, and the portal products require expanded
  retrieval. Direct connector reads above are evidence, not a claim that
  the standalone audit ran or passed. Do not relax the release gates.

### Exact live change set — preparation only; no live writes
| Slot | Existing Payment Link ID |
|---|---|
| EN monthly | plink_1UKZuSLeF7mEJ4eAJcxYEkf2 |
| EN yearly | plink_1UKZuSLeF7mEJ4eARrYxOTnP |
| JA monthly | plink_1ULwe3LeF7mEJ4eAGso0rC0j |
| JA yearly | plink_1ULwe4LeF7mEJ4eAcjiP7bpJ |
| ZH monthly | plink_1ULwe3LeF7mEJ4eAhqnZ5Tv7 |
| ZH yearly | plink_1ULwe4LeF7mEJ4eAVoDlR8ck |

At coordinated approved cutover:
1. Read back all seven objects and snapshot the existing product name and
   description, each link's custom_text, consent_collection, metadata and
   after_completion privately. Recheck account, product, all six URLs and
   subscription count. Preserve current checkout until approved service
   and contract documents are ready; current live links remain reachable.
2. Update the same product name to Japan Legal Reform Watch Professional
   and description to accurately state approved trilingual daily scope
   (English fallback), supported date notifications and English monthly
   PDF/XLSX. Do not create products or prices.
3. Apply only approved candidate custom_text and required consent to the
   six existing links, including ZH reference terms anchor. Add EN
   jlrw_language=en without removing other metadata. Change after_completion
   to verified custom-domain equivalent preserving plan/lang only after
   real browser verification; no additional identifiers. Preserve original
   price, quantity, all area choices, subscription metadata, link URLs, tax,
   promotion and portal settings unless separately authorized.
4. Read back every changed field. If any write fails, stop further changes
   and reconcile privately with the snapshot; no blind retries or implicit
   rollback of live customer rights. Keep Professional hidden until the
   complete coordinated checks pass. Writing requires the owner's explicit
   approval and appropriate Stripe permissions. No Stripe write attempted.
5. No test-mode account is authorized in the current connector. Do not
   simulate payment by charging a live card. Separate test-mode delivery
   and responsive browser checks remain open.

## Final checkout disclosure review — 2026-12-01 JST
- Reopened WordPress drafts 10052/10053/10054/10055 and original published pages 8497/2185/2188. Terms and disclosure agree on base price, timing, renewal, cancellation and language scope.
- Consumer Affairs Agency mail-order guidance, Act art. 12-6: https://www.no-trouble.caa.go.jp/what/mailorder/guidelines.html and https://laws.e-gov.go.jp/document?lawid=351AC0000000057
- Added one/all area, daily caps, monthly scope, no detailed explainer email, support contact, external fees and 12-month base-price illustration (USD 228, not a minimum commitment) to the six review-only checkout texts; Japanese disclosure adds the estimate. Confirm actual final screen amounts, subsequent payment, date, payment methods, quantity, editable selection, consent and cancellation; draft text alone is not proof of compliance.
- Privacy draft adds cookieless Cloudflare page-view counting on dashboard, thank-you and enabled Professional page. Provider roles, countries, safety measures, foreign transfer legal basis and retention remain open under APPI; see PPC offshore guidance. Do not publish draft as is.
- No change to tax collection, pricing, checkout, public pages or release flag. Update matching WordPress drafts only; read back before legal approval. Run amended text tests at next necessary regression, not an isolated paid workflow solely for text changes.

## Targeted integrated delivery verification — 2026-12-01 JST
- Run 46479917392, job 142064122126, exact tested SHA
  52647978b35f26c551c27215091180d318c9adc3: all steps successful.
  py_compile passed; checkout candidate suite 5/5 and sender suite 54/54,
  total 59 passed, no failures, errors or skips in these suites.
- The new integrated test exercises the actual sender, real PDF/XLSX
  generation and attachment encoding on a synthetic month-start snapshot
  with JA energy, ZH privacy, EN all-area subscriptions. Verifies separate
  daily/monthly recipient and idempotency keys, previous-month scope,
  exclusion of other products and canceled subscriptions, current rather
  than historical checkout email, attachment content isolation and
  sanitized summary. Stripe and Resend HTTP are mocked, not live calls.
- Remove the one-off workflow in an evidence-only commit with [skip ci].
  No further CI required for that cleanup. Existing full regression at
  544702c remains prior evidence; do not sum overlapping test counts.
- Remaining gates: actual checkout/portal behavior and tax decision,
  authorized test-mode purchase-to-entitlement and test-only delivery,
  legal approval and coordinated publication, real-browser sample/offer
  checks. No live checkout, provider email, price or flag change performed.

## Provider review and hosting policy gate — 2026-12-01 JST
- Official provider privacy/DPA/retention materials and PPC guidance reviewed;
  see PROFESSIONAL_PRIVACY_SUPPLEMENT_DRAFT.md. Actual account terms, country,
  safeguards, retention and APPI legal basis remain unresolved, not certified.
- GitHub Pages terms restrict use as free hosting for online business,
  e-commerce or sites primarily directed at facilitating transactions or SaaS:
  https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits
  https://docs.github.com/en/site-policy/github-terms/github-terms-for-additional-products-and-features
  This does not establish a violation by the free monitoring dashboard;
  however, enabling a dedicated checkout-driven offer on Pages increases
  policy risk. Recommended (not owner-approved): keep public database on
  Pages, move sales/offer and post-payment destination to existing legal-gpt.com
  WordPress/hosting, and use Stripe-hosted checkout there. Review current
  dashboard checkout CTAs, samples, sitemap/links and migration implications;
  avoid direct sales flows on Pages unless provider position confirms use.
  Do not enable the Pages Professional sales flag before resolving this gate.
  No DNS, hosting migration or public content change authorized or performed.
- Consolidated owner decisions, live-test requirements and cutover sequence
  in PROFESSIONAL_OWNER_APPROVAL.md. No new CI, no public changes.

## Owner-authorized production staging — 2026-12-01 JST
- Owner requested production reflection. Stage previously verified implementation
  and sample assets on main with professionalEnabled=false; existing legacy
  checkout and free services stay unchanged. This is not Professional sales
  activation or authority to bypass remaining live checks.
- WordPress unpublished full sales draft 10058 and completion draft 10060
  saved; five samples linked to planned deployed paths. Draft content must
  not be represented as live. Verify actual deploy and samples before
  publishing; remove draft-only notes only at approved cutover.
- main before staging: 76cfa6bd2f78f3bdddfe2cd76542e47d930e3bac.
  Candidate before this record: 4e34c57c43b4f83a7849985405916279054ee5fc.
  Prior full regression and targeted integrated test evidence above.
  No runtime code changes since tested 52647978 (documentation only).
- Current sender flags were false at last external preflight; no permission
  to reread repository variables from connector. Do not change flags,
  Stripe objects, prices, public WordPress pages or live mail here.
  Existing sender schedule remains unchanged. Existing Pages deploy may
  run once as normal; do not manually start data update or paid API stages.
- Live test-mode connection absent. Actual sales activation remains held
  until the checkout, delivery, hosting and final conditions are verified.
