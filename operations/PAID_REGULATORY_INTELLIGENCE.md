# Paid regulatory intelligence upgrade — 2026-11-30

Decision: retain the public dashboard, public repository, GitHub Pages, Stripe product and Resend.
No new fixed monthly cost, private repository migration or new scheduled workflow.
Do not change price, Stripe links or public marketing until the advertised deliverables pass tests.

Phase A (this branch): group new items by preliminary impact, keep stable rank inside each group,
show existing AI business impact and suggested review/action only when AI-summary provenance permits.
Preserve original source, stage, deadline reminders, digest selection, idempotency and subscriber handling.
No AI calls. The category is not legal applicability. Display cap stays 25.

Phase B (next): monthly English PDF + Excel action register generated only when active recipients
exist, reuse the same daily workflow and delivery mechanism. The report must be a calendar-month
snapshot, not claim complete Japan-law coverage, retain official sources, distinguish proposal,
promulgation and commencement, and not infer deadlines from narrative. Keep recipient/report state
private, avoid public artifacts, use a bounded retry and attachment size. Preview locally with synthetic
data and then real corpus before enabling delivery. Check actual GitHub and Resend usage.

Phase C: localized email delivery (avoid changing existing checkout values); dated status change
notifications and structured commencement/deadline monitoring from trusted official evidence only.

Verification before merge: python -m unittest discover -s tests; offline preview via existing CLI.
No live Stripe or Resend call for tests. Do not open a PR until offline regression verification.
