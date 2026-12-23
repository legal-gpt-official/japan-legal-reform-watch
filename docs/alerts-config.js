/* =============================================================
   Japan Legal Reform Watch — email-alert integration settings

   Public configuration only. Never place API keys, webhook secrets, or other
   credentials in this file: GitHub Pages serves it to every visitor.

   Values come from `python scripts/setup_alert_billing.py --apply`:
   checkoutLinks are the English Stripe Payment Links (buy.stripe.com),
   localizedCheckoutLinks the same plans with the area list written in
   Japanese or Simplified Chinese (Stripe never translates that list), and
   manageSubscriptionUrl is the Stripe customer-portal login page
   (billing.stripe.com/p/login/...). The dashboard opens the link for its
   current language and uses the English link while a language's link is
   empty. Until checkoutLinks are set, it shows that subscriptions are not
   open yet and offers only the free feeds.
   ============================================================= */

(function () {
  "use strict";

  window.JLRW_ALERTS_CONFIG = Object.freeze({
    // Leave false until every launch gate is satisfied, including real samples,
    // terms and billing copy. A flag does not activate backend delivery.
    professionalEnabled: false,
    // Sales are hosted on Legal GPT WordPress, not GitHub Pages.
    professionalExternalSalesEnabled: true,
    checkoutLinks: Object.freeze({
      monthly: "https://buy.stripe.com/cNiaEYa927jv7H36WW3cc00",
      yearly: "https://buy.stripe.com/14A4gA1CwbzLbXjbdc3cc01",
    }),
    localizedCheckoutLinks: Object.freeze({
      ja: Object.freeze({
        monthly: "https://buy.stripe.com/cNidRaepifQ14uRfts3cc02",
        yearly: "https://buy.stripe.com/dRmeVe3KE5bn1iF6WW3cc04",
      }),
      "zh-Hans": Object.freeze({
        monthly: "https://buy.stripe.com/eVqaEY80UdHTf9v4OO3cc03",
        yearly: "https://buy.stripe.com/28E5kE6WQcDPgdz4OO3cc05",
      }),
    }),
    manageSubscriptionUrl: "https://billing.stripe.com/p/login/cNiaEYa927jv7H36WW3cc00",
  });
})();
