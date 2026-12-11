# Asistentes audit and context — 2026-12-10

Confirmed URL: https://deltalab-assistants.streamlit.app/.
Staff is separately at https://deltalab-staff.streamlit.app/. Both portal cards
are intentional. Preserve the historical Work Packages catalog/assets/CLI.

The old deferred-work wording predates implemented commit 28178f9. Current
funda/work_control.py, funda/settlements.py and tests/test_work_control.py support
assignment quantities, hours per unit, progress at frozen agreed terms,
earned/paid/pending balances and a verified source-idempotent opening. Fundatec
commit 1a320ac stores that opening; never import it again.

An explicitly selected receipt work_applied amount settles completed-work debt
without adding another payment event. Never automatically allocate all deposits,
offset purchases or repay advances. Preserve partial payments, current Staff
references, eligibility/documents, frozen prices and complete-ledger saves.

At source cutoff local was 2e098b7; GitHub main was 7e1097a. An isolated newer
snapshot passed 24 tests. It adds:

- 9108f5e: preferred FUNDA_PASSWORD; legacy FUNDATEC_PASSWORD fallback.
- 7e1097a: preferred ASSIST_TOKEN for Staff reads in both tabs; STAFF_TOKEN fallback.
  Explicitly blank preferred aliases mask fallbacks.
- 21a1ed7: VIE Cierre de ejecución compares appointment calculations with canonical
  VIE data/input/scholarship_closures.json at the pinned read revision. Keep source
  hashes/monthly/semester values; comparison must not overwrite appointments.

These changes were inspected, not applied to this working branch. Reconcile
upstream before release; configure credentials for the actual deployed code.

Both live tab logins succeed, but VIE asks to configure VIE_TOKEN and FUNDA reports
a Staff-directory failure mentioning STAFF_TOKEN/links. Student planning/accounts
were not verified live. The exact deployed SHA is unestablished; generic errors
may reflect older active source. No deployment secrets were inspected or changed.

Verify VIE_TOKEN access, Staff read access under the deployed alias, FUNDATEC_TOKEN,
correct repository/branch settings and unique existing Staff links. Other app
deployments' secrets do not configure this one. Confirm both authenticated read
paths before treating the cutover as complete; no synthetic live save is needed.
