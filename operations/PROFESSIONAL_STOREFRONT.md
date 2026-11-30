# Professional launch storefront integration

The dashboard includes a responsive entry banner and a link from the existing
paid alert dialog, both hidden by default and controlled by professionalEnabled
in alerts-config.js. All original subscription links, prices, language behavior,
free data, feeds, and public SEO paths remain unchanged.

The launch landing page is staged in docs/professional/index.html with noindex,
an explicit REVIEW ONLY notice, no checkout buttons and no sample links. The
current live subscription remains the legacy English daily digest. The draft
page must NOT be treated as active merely by toggling the config flag.

Before enabling the banner or changing any public product claims:
- Generate, verify and select real dated PDF/XLSX and three language email
  samples. Ensure no customer information, no live management links and no
  fabricated coverage. Publish only the reviewed sample versions.
- Align public terms, commerce disclosure, Stripe checkout copy, thank-you
  page and existing dialog. Confirm applicable taxes, renewal, cancellation,
  actual delivery schedule and language fallback. The Japanese terms are
  authoritative; English reference translation and Chinese notice must agree.
- Replace the review notice, inactive CTA and sample placeholders only when
  production delivery is actually enabled. Use the existing allowlisted six
  payment links, not new products or prices. Test all locales, phone widths,
  keyboard navigation and actual link destinations.
- Only then remove noindex, add sitemap entry if desired, enable the banner
  and update cache-buster. Do not activate on a branch or run live checkout
  from a test. Detailed explainer email remains deferred.

No Stripe changes, paid services, customer mail, Actions or main merge
authorized by the staging commit.

## Sample and activation handoff

Use the downloaded review artifact's samples directory or the pinned sample
pack. From a clean development checkout, run:

    python scripts/stage_professional_samples.py --source /path/to/samples
    python scripts/stage_professional_samples.py --source /path/to/samples --stage

The second command only stages reviewed binary/HTML files into the checkout;
it never pushes, publishes, or turns on professionalEnabled. Verify and commit
those exact six files (five sample assets and sample-index.json). The generated
sample index is pinned to the specific review commit. Browser code checks
manifest consistency and all six Stripe links, and refuses active checkout
if a check fails. The import script checks bytes; browser manifest checks are
not a substitute for release-time file hashes. Use the approved real sample
set; never regenerate silently from a later snapshot.

Before a live launch, coordinate all six current Stripe links and verify
product description, active price (USD 1900/19000 cents), automatic tax and
currency behavior, recurring interval, renewal and cancellation settings,
language metadata, legal consent, and redirect. The legacy billing setup
script must not be run with --apply to overwrite Professional checkout copy.
First deploy the reviewed terms and service-specific disclosures, verify actual
checkout behavior in test mode, confirm monthly/localized/milestone flags
and actual delivery. Only after explicit approval enable the public flag and
remove noindex. Keep detailed explainer mail hard-disabled. A rollback first
hides new purchases/claims and preserves entitlement to existing subscribers;
never silently disable promised delivery for paid contracts.
