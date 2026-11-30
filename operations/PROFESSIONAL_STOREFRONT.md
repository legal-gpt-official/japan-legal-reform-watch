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
