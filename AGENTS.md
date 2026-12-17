# DeltaLAB Asistentes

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
need no approved appointment or institutional dossier. Assigned-work creation and
progress remain behind Coordination; that possible change was explicitly deferred.

Streamlit entry point app.py. The former Work Packages space hosts the VIE and
FUNDA tabs. Keep their separate passwords, Fundatec's second coordination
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
