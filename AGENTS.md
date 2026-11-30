# DeltaLAB Asistentes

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
app owns its budget and reconciliation UI. Changes to assigned-work and
financial rules are deferred until the user reviews those flows.

Preserve the historical Work Packages catalog, IDs, source images and CLI
scripts/generate_work_packages.py. Do not regenerate historical reports or use
real uploads or writes in tests. Use python -m unittest discover -s tests -v.
Repository: DeltaLabo/asistentes. Coordinate publication and verify the
actual Assistants URL before changing the Administration link.
