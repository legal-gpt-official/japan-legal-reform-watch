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
