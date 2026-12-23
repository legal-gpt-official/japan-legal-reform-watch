# Professional launch — owner review candidate

The current paid service remains unchanged. No launch authority is inferred from
this preview. Price target remains USD 19/month or USD 190/year; retain all
free public records, CSV, RSS, ICS, articles and existing SEO paths.

## Deliverable preview (one manual offline check, no Actions)
On a clean clone of the development branch, record its full commit SHA.
Install requirements.txt and requirements-reports.txt only in a local environment.
Use the actual current JST date and complete matching canonical/raw files.

    python -m unittest discover -s tests -v
    python scripts/preview_professional.py --as-of YYYY-MM-DD --channel all --out-dir /tmp/jlrw-professional-review

This runs no Stripe, Resend, AI or web requests. The generated output includes
three HTML/text daily samples and one English monthly PDF/workbook plus manifest.
Daily example deliberately ignores processed IDs (three-day detection window).
Monthly scope is previous calendar month, current snapshot status. Do not
simulate a future date. Review every PDF page and all sheets for clipping, fonts,
source links, meaningful coverage and formula safety; verify sample row counts
against actual corpus, and manually check original official source for selected
dates. Do not publish automatic monthly outputs; select one clearly dated sample
only after review. Do not send real email, run Actions or upload artifacts.
The standalone operations/professional-preview.html is noindex, not deployed;
sample labels are intentionally nonlinks, and no checkout is enabled.

## Launch gates (must all pass before changing public claims)
1. All accumulated tests including optional report-rendering tests, with skips
   explained. Validate the entire current checkout, not just new test modules.
2. Real-corpus HTML/PDF/Excel review, verify features and source-backed dates.
3. Confirm current Stripe Checkout Session language metadata; existing product
   and customer portal behavior; test-mode mail using authorized test address
   separately, never live customers. Confirm free-tier limits and cost controls.
4. Resolve first-day-only monthly delivery recovery, daily partial failures,
   and provider idempotency limitations. No subscriber identifiers in public git.
5. Revise actual terms/disclosures/checkout copy consistently before activation.
   Monthly attachments currently English only; don't claim trilingual monthly
   deliverables or general statutory deadline/transition coverage.
6. Review landing page; replace sample placeholders with reviewed sample files;
   add a prominent dashboard link and use existing allowlisted Stripe URLs,
   only after service is actually enabled. Verify EN/JA/ZH, mobile, legal links,
   pricing, no broken sample links, SEO and old public pages. No fake reviews.
7. Explicit release approval; coordinated code merge and opt-in variables,
   verify existing scheduled daily update rather than dispatch repeated runs.

If any gate fails, retain existing offer and leave features disabled. The current
branch is a candidate, not evidence of successful test execution or launch.

## Muse test findings — 2026-11-30, commit 79e4d4c

Reported 1344 tests: 1342 successful, 2 environment errors, 0 failures/skips.
Canonical 5959, raw 11781, monthly records 1658, consultations 118, daily 39,
deadlines 41, effective dates 80, conflicting date groups 184. User-supplied
report; actual artifact files not yet reviewed here. P1 PDF metric clipping:
explicit table row heights, leading and vertical alignment added. P2 printing:
one-page Overview, A3 width-fitted calendars and compact A:H register print
area with repeated headings; full digital data preserved and print scope stated.
Empty preview management footer removed. These changes require actual rerender
and regression verification. Prior report does not prove current branch passes.

## Owner scope update — paid launch independent of Dots

Defer detailed explainer email inclusion until a separate Dots-stage decision.
Keep existing public explainers and their publishing workflow unchanged. Retain
candidate code and tests; hard-disable its scheduled delivery and omit it from
sales copy and review samples. No new Muse task. Primary launch scope: ranked
EN/JA/ZH daily email, business impact/action, consultation reminders, supported
milestones, English monthly PDF/XLSX and 90-day calendars. Do not promise
transition deadlines or multilingual monthly documents before verified support.

Daily recovery correction: reject unknown/conflicting 409 responses, retry only
concurrent_idempotent_requests with identical payload, retain failed-channel
records within the existing lookback; overlapping successful subscribers may
see a record again. Do not claim exactly-once record delivery. Original scheduled
run only; manual workflow and reruns do not send. This improves partial failure
handling but is NOT a durable per-subscriber ledger or inbox-delivery proof.
Monthly first-day failure remains a separate unresolved gate: private provider
reconciliation before any cross-day resend. Resend's idempotency retention is
24h, not one month. No automatic blind cross-day monthly replay. No permission
expansion, private customer-state storage or new paid service authorized here.

## Monthly recovery candidate

Owner-approved private local fallback implemented; see MONTHLY_RECOVERY.md.
It intentionally does not claim automatic exactly-once recovery or provider
history access. Gate 4 requires tests and owner acceptance of the manual
exception process. Normal first-day delivery and daily jobs unchanged.

## Storefront staging

Dashboard entry points implemented behind a default-off config flag. Staged
landing page remains explicitly review-only, noindex and without checkout or
sample links. See PROFESSIONAL_STOREFRONT.md for coordinated release checklist.

## Terms and checkout staging

Review-only Japanese terms and English reference translation, service-specific
commerce disclosure and all six candidate Stripe texts are prepared. Existing
public terms and live billing setup are not modified. See PROFESSIONAL_TERMS_DRAFT.md,
PROFESSIONAL_DISCLOSURE_DRAFT.md and scripts/professional_checkout_candidate.py.
Tax, payment/portal behavior, mandatory final confirmation disclosures,
cross-border privacy, Chinese reference translation and actual launch date must
be checked before approval. No live Stripe writes are authorized.

## One-time final review run

The current chat runtime could not resolve github.com for a clone. The normal
PR checks trigger unrelated explainer workflow_run handlers and do not install
reporting dependencies. To avoid those side effects, a single branch-only push
review workflow is staged with a unique request marker, read-only contents,
no secrets, no deployment, no Stripe/Resend/AI calls, a 20-minute ceiling and
three-day public-data-only artifact retention. No rerun, schedule or dispatch.
The output is evidence, not approval: actual pass counts, sample manifest and
all rendered pages must be reviewed. If provider execution is blocked, record
that fact instead of automatically retrying. Remove this isolated workflow
before merge. The review snapshot uses the actual JST date of execution.

## Review run 46421426284

Exact SHA f37182fc538af6fa1d93c2396dcff4a9b233f5dc. 1357 tests: 1355 pass,
1 failure (obsolete cache-buster expectations), 1 deliberate live-explainer
state skip. Compile and actual sample generation passed. Report snapshot
2026-11-30: 5959 public, 11781 raw, 39 daily, 41 consultation candidates,
7 milestones, no explainer mail; October 1658 records, 118 consultations,
80 effective dates, 7 PDF pages, 4 workbook sheets. Structure PASS, visual
NOT_RUN because runner lacked pdftoppm. Artifact 15378279512. Corrected
index CSS cache key and test expectations for i18n/app/config/CSS separately;
thank-you asset versions unchanged. No additional Actions triggered.

## Final storefront and pinned sample import

Offer page now supports strict opt-in, exact per-language Stripe URLs and
fixed dated samples, with no active checkout if config or sample index is
missing. Dashboard routes new Professional signups to the full offer; portal
remains available. Thank-you page gains a gated monthly note. Stage the exact
verified artifact using stage_professional_samples.py; default dry-run, no
network, no activation. The actual sample binary files still require a local
checkout/import because the chat's GitHub connector cannot transfer the ZIP
bytes to a git tree. Do not enable config, remove noindex or change public
terms until approved verification and coordinated release.

## Reviewed sample evidence and remaining release decisions

Artifact 15378279512 retrieved and all eight hashes checked. PDF seven pages
rendered locally; first-page metric clipping resolved. Workbook row counts,
print settings and principal sheet regions checked; no unintended formula.
Three HTML samples had no scripts, event handlers, embedded forms or Stripe
links. Source-by-source legal accuracy and all mobile displays remain pending.
The remaining release gates are real sample import, corrected/new code tests,
owner approval of contract text and manual recovery, actual Stripe/portal/tax
and Resend test-mode checks, and coordinated activation. Never infer approval
from an offline artifact or the frontend flag. Do not call the legacy billing
setup with --apply after Professional copy is activated; its current text is
for the old product. Preserve price IDs and existing customer portal.

## Final regression and sample staging — owner authorized development continuation

Use one isolated branch-only run to retrieve artifact 15378279512 from run
46421426284, verify exact SHA and hash-pinned bytes, stage five samples plus
index, and run full offline regression. Only if all checks pass, commit exactly
those six files to this development branch. No force push, no main write,
no customer data, no Stripe/Resend/AI credentials or calls. The storefront flag
remains false. The job's write permission is required solely for this sample
commit; the checkout does not retain credentials. Remove the one-time review
workflow before release. A failed run is not automatically retried.

## Final import run 46447698813 and corrections

Exact reviewed artifact retrieval, hash verification, staging in runner, Python
compile and Node parse all passed. Full regression 1359: 1356 pass, 2 failures,
1 deliberate live-explainer-state skip. The failures were static expectations
for the new Professional unavailable-state guard and shared stylesheet cache
key. No sample commit occurred because the test gate correctly blocked it.
Restore shared CSS byte-for-byte from main; put Professional dashboard rules in
its own versioned CSS file, keeping existing generator contract and avoiding
an unnecessary shared CSS publication trigger. Update the static JS assertion
to test both disabled legacy and Professional routes. The new run is a deliberate
post-fix verification, not a rerun of the failed job. No automatic retries.
Chinese reference terms and operator release checklist prepared. Actual external
legal pages, Stripe/Resend settings, approval and customer delivery remain open.

## Successful final regression and sample import

Run 46448443858 on candidate b99393f680bb62257b5b9f2176b41cfe525290a5:
1360 tests, 1359 passed, 0 failed/errors, 1 intentional live-explainer-state skip.
All steps successful (dependency install, exact artifact retrieval, five
hash checks, Python/Node parse, full regression, staged paths, normal non-force
push). Sample-only commit 383f51023f606b544b39d5f436e9bc2b6aeeeed0 contains
exactly five reviewed assets and sample-index.json. Read-back of the index
matches the reviewed 2026-11-30 snapshot. This proves offline candidate tests,
not actual checkout, paid delivery or whole merged main. No additional runs.
One-time workflows and request markers removed after success.
Main 76cfa6bd2f78f3bdddfe2cd76542e47d930e3bac was three commits ahead of
original merge base 794584e8c0f7ef7570389eba3567b48fe6f1f680; the 23 changed
main paths are evidence/ledger only, no overlap with candidate changes at
review time. Recheck immediately before merge. Do not replace main's data.
Current public terms and commerce disclosures still describe English-only
daily email. Both published pages retrieved; private Stripe Checkout settings
could not be retrieved from public links, and no connected Stripe action is
available. Privacy supplement and paste-ready legal HTML drafts prepared.
No approval inferred. No live writes/real email/main merge. Live browser
checkout, actual tax/portal behavior, private data handling, test-mode mail,
legal approval and coordinated activation remain required. 

## External preflight and WordPress staging — 2026-12-01 JST

Run 46454726106 completed successfully as a diagnostic (not a release gate
pass). Existing WordPress blog credential authenticated but lacked page
editing capability; three page reads returned HTTP 403. Do not expand this
routine publishing credential. Subsequently the owner connected the existing
legal-gpt.com site through Jetpack. Authenticated WordPress page reads and
three new unpublished review drafts succeeded, and the published originals
were read back unchanged:

| Original page ID | Draft ID | Purpose |
|---|---|---|
| 8497 | 10052 | JA/EN/ZH terms |
| 2185 | 10053 | Commerce disclosure; preserve other sales conditions |
| 2188 | 10054 | Privacy supplement; include Jetpack data sync review |

Drafts are not effective terms. Do not publish duplicate review pages. After
approval, update the existing page IDs in place and preserve their URLs.
Stripe sender credential returned HTTP 200 for product (live, active),
subscription queries (active/trialing/past_due each zero, complete), and
portal (unique matching configuration; cancellation at period end). Prices
and payment links returned HTTP 403, so actual six checkout settings and
price/tax behavior are unverified. All three Professional delivery flags
were false. Do not broaden the routine sender credential or reuse it for
billing writes. Owner can inspect existing links in Stripe Dashboard or
connect a separately authorized Stripe integration; if necessary use a
separate temporary minimum-read key in a secret store, never chat or git.
The one-time external preflight workflow is removed after its run. No
additional Actions, production change, external writes or test customer mail
are authorized by this evidence record. WordPress draft creation is the only
external write already performed. Recheck current subscriptions at cutover.

## Final offline regression — 2026-12-01 JST
- Run 46476404929, job 142051638585, exact tested SHA
  544702cdeac6d22597c83ffeaea3c338de4659bc, attempt 1: SUCCESS.
  Python compileall, Node syntax checks (offer, i18n, app, thank-you),
  pinned sample-byte verification and full unittest discovery all passed.
  1375 tests in 40.207 seconds: 1374 passed, 0 failed/errors, 1 skipped.
  Live explainer repository-state checks were run in report mode.
- Remove the isolated review workflow in the evidence-only follow-up commit.
  No implementation code changes in cleanup; no repeat CI or deployment.
- This is offline regression evidence, not proof of live checkout or successful
  paid delivery. Stripe account discrepancy, actual six-link settings, legal
  approval, test-mode end-to-end delivery and responsive browser checks remain
  open. Do not enable Professional or merge merely on this result.
