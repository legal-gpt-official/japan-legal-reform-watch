# Regulatory milestone notices — development candidate

Opt-in ALERT_MILESTONES_ENABLED=true, not enabled in production. Same scheduled
digest, no network calls, no new API or workflow. Only generate if recipients
exist; no raw loading during dry run. Send even without new daily items when
an e-Gov recorded effective date is exactly 90/60/30/7/0 days away JST.
Require a dated promulgation, exact target and instrument numbers, official
HTTPS e-Gov URL, strict ISO date and a matching published record. Conflicting
dates for the same target/instrument are not resolved automatically.
An e-Gov effective date is not conclusive evidence of commencement of every
provision. Do not infer transition deadlines, commencement delegated to order,
or business-specific deadlines from AI narrative. These remain out of scope.

Progress = a newly detected official promulgation record linked by existing
conservative law_timeline rules to an older detected bill/consultation.
Not actual before/after tracking of changed statuses of existing records.
Does not imply draft adopted in full. Earlier official URL included.
Cap notices at 20 per email; overflow flagged. Existing same-day idempotency
and daily processed-item state remain unchanged; missed reminder dates and
partial delivery are not replayed automatically. Before enablement, review
real source metadata and representative original official texts; run full
regression and offline render test. No marketing claims until approved.

## Retained Diet status observation comparison

The collector's identity key includes status, so status changes can create new IDs.
Compare exact category/session/number/title/progress-page URL across retained
observations. Compare the two latest distinct first-seen dates; require unique
recognized statuses and a newly detected published record. Unknown or ambiguous
observations block comparison. A new Submitted label is not treated as a change
because the collector substitutes it for blank status. Earlier Submitted is
explicitly labelled as a collector label. This is an observation comparison,
not proof of the date of Diet action, and cannot reconstruct reversions to an
already-seen status or uncollected intermediate states. No new snapshot file.
Calendar mode selects all recorded effective dates in a specified future window,
not just reminder days; it excludes progress and status notices.
