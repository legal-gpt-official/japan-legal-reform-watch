# Monthly report generation (development branch)

The generator is offline and **not connected to email delivery yet**.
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
