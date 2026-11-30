# Localized daily briefings (development candidate)

English stays the existing default. Optional ALERT_LOCALIZED_DAILY_ENABLED=true
uses Checkout Session metadata jlrw_language (en, ja, zh-Hans) only; missing or
unknown values fall back to English. No new Stripe permissions, payment links,
customer record mutations, or API translation. Verify actual existing Checkout
Session metadata privately before enabling. Existing checkout terms currently
promise English mail, so do not enable or change marketing until terms and
subscriber expectation are aligned. No independent preference editing yet.

Japanese source-based AI fields require their existing provenance flag and all
three nonempty values. Chinese uses the existing four-field zh-Hans translation
block with English AI-summary provenance. Missing analysis falls back to clearly
labelled English AI analysis or no substantive analysis. Original title and
official sources retained. No new language-model calls. Core stage/status source
values may remain English/Japanese and are labelled as such, not machine-guessed.
Daily render cache keyed by area and language. Monthly PDF, workbook and monthly
cover email remain English pending separate font and language QA.

Run offline unit tests and actual-corpus preview before enabling. Never send
test mail to real subscribers. No changes to live checkout, prices or variables.
