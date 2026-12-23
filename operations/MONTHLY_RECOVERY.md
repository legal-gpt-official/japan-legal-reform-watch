# Monthly report recovery — owner-approved local fallback

No new scheduled job, customer-state service, API key permissions or fixed
cost. Normal delivery remains the first JST day. Never replay a whole month's
mail after an ambiguous failure. Resend sending-only keys cannot read history;
do not broaden the key merely to automate this exception.

If month-start delivery was missed or partially failed, inspect private Stripe
and Resend dashboards. Only include still-eligible subscriptions where the
owner can establish that the original monthly message was NEVER ACCEPTED,
including earlier email addresses and all previous attempts. A bounce, delayed
delivery, ambiguous timeout, unknown history or absent log alone is NOT proof.
For such cases stop and investigate; no blind replay.

For days 2–7 JST, use a private persistent POSIX machine (not CI) with a clean
reviewed current checkout. Create a mode 0600 plan outside the repo and a mode
0700 persistent journal directory outside the repo. Never paste actual data in
GitHub, public logs, artifacts or this document. Schema (fictional example):

    {"schema_version":1,"month":"2026-11","reviewed_on":"2026-12-03",
     "targets":[{"subscription_id":"sub_example","email":"reader@example.org",
                 "channel":"all","evidence":"owner_verified_never_accepted"}]}

    python scripts/recover_monthly_report.py --plan /private/recovery/plan.json

The default is an offline schema/date/permission check only. It is not proof
that provider history was checked. After explicit owner approval and actual
private review, run with --journal /private/recovery/journal --approve-send.
Use existing authorized delivery credentials, never store them in the plan.
The code checks current subscription/email/area, renders report from current
snapshot (explicitly labelled delayed), atomically claims each subscription
and period before sending. The same persistent journal prevents repeat attempts,
even after failure or crash. Never rotate or delete it to bypass a claim.
A claimed but unconfirmed attempt requires private provider reconciliation;
manual resolution, not automated re-send. Do not run in parallel with any
other recovery client. A new private environment without the same journal
cannot guarantee this protection.

This is an operational fallback, not automatic delivery tracking or proof of
inbox receipt. Day 8 onward, changed customer records, ambiguous provider
history, and non-POSIX/private-environment limitations require owner handling.
Before launch, test with mocked HTTP and verify private test-mode operation
separately. No new live sends authorized by this development commit.
