# DeltaLAB Asistentes

Student navigation order (2026-12-17): Saldos, Avances, Documentos, Perfil.
Fresh sessions open Saldos by default. Keep Perfil available for occasional
personal-data checks and preserve explicit navigation/selected-person state.

## Resumed work — 2026-12-16

The user explicitly resumed all collected requests ("si dale haz todo").
Asistentes uses one entry password in the left sidebar under Autenticación,
before VIE/FUNDA selection. Keep all private modules blocked until login; do not
move the login to the main page or repeat per-module authentication headings. Prefer
ASSISTANTS_PASSWORD; existing equal VIE_PASSWORD and FUNDA_PASSWORD values work
without changing secrets. Mismatched or blank entry settings fail closed. Retain
FUNDATEC_ADMIN_PASSWORD as an independent Coordination gate and invalidate all
private session state on credential/token/source changes.

Students register their own assigned-work progress under Estudiantes > Avances,
in direct new hours, never multiplying user-entered hours by hours per unit.
Prevent progress beyond agreed hours. Assignment creation/terms stay in
Coordination; student self-assignment remains deferred. Students and Coordination
may correct individual progress entries with work_revision events, mandatory
reason/recorder, frozen rate/unit terms, target/account version checks and no
negative unpaid balance. Preserve original events and actual payments. Reject
corrections across an account cut; those require explicit reconciliation. Use
effective work entities in totals/history, and retain the correction history.
The reported 72-to-432 error was verified: 72 was interpreted as units of 6 hours.
The identified record was corrected remotely to 72 hours with append-only
provenance; never repeat the repair or rewrite its original event.

The receipt allocation field explains how much of the same received deposit
pays the selected work. It creates no extra payment and does not reimburse
purchases. Keep allocation explicit and optional.

Explicit wrong-person corrections can be represented by record_reassignment
audit events in the private Fundatec ledger. Project their student/authorization
patches for reads, retaining linked quote/request/work IDs and original events.
Store saves must unproject _reassigned_originals before serializing, preserving
raw history and the transfer receipt. This is a controlled maintenance path,
not a student/UI event kind. Do not move Staff identities, personal documents or
appointments to correct a misselected account. Validate the destination's own
authorization/dossier, dependency closure, weekly limits and unchanged global
totals before any specifically authorized transfer.

On 2026-12-17 the user explicitly requested removing the confirmed duplicate
Fuentes assignment even from app history. Canonical private cleanup retained the
original agreement and linked existing progress/receipt to it; there is now one
72-hour assignment with unchanged paid/pending amounts. Do not recreate the
removed duplicate or replay the earlier transfer from a stale snapshot. This was
a one-off user-authorized cleanup, not a general exception for other history.

Read [the December 10 reconciliation](docs/WEB_APP_CONTEXT_2026-12-10.md) for
the verified app URL, newer upstream credential names and deployment blockers.
Use [deployment access](docs/DEPLOYMENT_ACCESS.md) for the specific missing/failed
secret settings and read-only completion checks. Keep secret values out of records.

Payment-request order follows the user-confirmed Fundatec form (2026-12-15):
beneficiary/identity, total hours, calculated total, start/end, agreement,
Asistencia justification, declaration/student code, Ocasional, DeltaLAB project,
form payment date and this request's amount. Extra contact/bank/document controls
belong below the main flow. Weekly requests may retain form_payment_date without
moving their weekly reservations; never turn that date into a received payment
or override the amount derived from approved rate and hours.

The user clarified on 2026-12-16 that students register their own purchases
(expense) and received reimbursements (pay_expense) under Estudiantes > Saldos.
Allow these through the student write guard, retaining actual dates, positive
amounts, partial reimbursements, category balances and idempotent saves. Purchases
need no approved appointment or institutional dossier. Assigned-work creation stays in Coordination; student progress and correction
follow the resumed scope above.

Streamlit entry point app.py. The former Work Packages space hosts the VIE and
FUNDA tabs. Use one entry password and Fundatec's separate coordination
password and authenticated access to each private repository. Keep static
serving disabled. No private ledgers, documents, staff lists, budget snapshots
or secrets belong in this checkout. Local paths are explicit read-only previews.
Configured remote errors must block access without falling back to local data.

VIE is the canonical source for scholarships, appointments and eligibility.
Read annual Special student assistant scholarship lines once. Preserve semester,
year, eligibility, negative/zero starts, free weeks, stipend rates and monthly
allocation. Keep reviewed, idempotent appointment/category proposals in VIE.
Project and annual budget edits stay in the VIE app.

Fundatec is the canonical source for assistance records, private reference
assets, documents and budget history. FUNDA writes only assistance events and
retains the complete ledger on a save. Preserve authorization, attachment
verification, current Staff links, compare-and-swap and idempotent retries.
Staff is the canonical personal directory for both tabs. The Fundatec financial
app owns its budget and reconciliation UI. Preserve the implemented assignment
progress, verified opening and explicit receipt allocation described in
docs/WEB_APP_CONTEXT_2026-12-10.md. Further work-rule changes need the user's scope.

Preserve the historical Work Packages catalog, IDs, source images and CLI
scripts/generate_work_packages.py. Do not regenerate historical reports or use
real uploads or writes in tests. Use python -m unittest discover -s tests -v.
Repository: DeltaLabo/asistentes. Coordinate publication and verify the
actual Assistants URL before changing the Administration link.

<!-- organization-workspace:begin -->
## Workspace routing

Host Asistentes (GitHub DeltaLabo/asistentes): VIE student planning and FUNDA assistance UI over their canonical private repositories; preserve the historical Work Packages catalog and CLI.

Read [CONTEXT.md](CONTEXT.md) for selected inputs, outputs, and the check.
Preserve existing work and load only the task's named sources.

Root files follow the [shared convention](../workspace/ROOT_FILES.md).
<!-- organization-workspace:end -->
