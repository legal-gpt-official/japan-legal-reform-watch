# Monthly report generation (development branch)

The generator supports offline previews. Scheduled delivery is connected in this development branch but remains **disabled by default** pending tests and activation approval.
English PDF = condensed review, top 12 records, up to 15 open consultation deadlines.
Excel = all records detected in the previous calendar month in the selected channel,
plus a separate 90-day open consultation calendar and internal workflow fields.
The snapshot date is not a month-end historical legal-status reconstruction.
No commencement or statutory compliance dates are inferred from prose.

Run from a checkout:
    python -m pip install -r requirements-reports.txt
    python -m unittest discover -s tests -p test_monthly_regulatory_report.py -v
    python scripts/monthly_regulatory_report.py --as-of 2026-11-30 --channel all --out-dir /tmp/jlrw-monthly-preview

The output must be outside the repository. No Stripe, Resend or AI request is made.
Inspect PDF and workbook visually with real canonical data before customer delivery.
The standard PDF fonts explicitly defer unsupported text to the full Unicode workbook.

Delivery integration remains gated: skip when zero eligible subscribers; lazy render
once per channel; no public report artifacts; attachment size bound; monthly
idempotency and retries beyond provider retention must be designed before enabling
delivery. The public repo must not contain per-recipient delivery records or PII.
No new scheduled workflow or fixed monthly charge. Keep daily email failures isolated.

## Delivery candidate (disabled by default)

The existing scheduled daily job can send one additional monthly email per eligible subscription on JST day 1 only. Enable only after review and testing via repository variable ALERT_MONTHLY_REPORTS_ENABLED=true. No new schedule. No report generation on zero eligible recipients, dry-run, other dates, or disabled mode. Optional dependency installation can still occur once on day 1 when enabled, before subscriber lookup. Files remain in memory; neither personal data nor report files are committed or uploaded. Same-day retry uses the same month/subscription key and identical bytes for an unchanged snapshot. Resend retains keys 24 hours, and a 409 conflict is not proof of successful monthly delivery. An outage, changed snapshot, or missed first-day run requires private review; no automatic cross-day replay. Provider acceptance is not proof of inbox delivery. The legacy daily 409 handling is unchanged in this patch. Monthly uses the current Stripe channel and statuses (active, trialing, past_due). No change to checkout, existing pricing or advertised benefits until activation approval.

## Recorded effective dates calendar

An optional matching raw history (--raw data/raw_items.json) adds a separate
90-day effective-date calendar to the PDF and Excel (fourth worksheet).
The scheduled monthly report reuses the already-loaded raw history only when
milestones are enabled and source processing succeeds. Otherwise the calendar
explicitly states that the source data was not evaluated, rather than zero dates.
All eligible dates in the window, not merely reminder dates, are included in Excel.
PDF lists up to 15. Conflicting target/instrument dates are omitted and counted
across the monitored dataset; the selected channel determines displayed notices.
This is not an independent legal review of commencement/transition provisions.
