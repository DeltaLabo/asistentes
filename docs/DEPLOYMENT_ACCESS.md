# Asistentes deployment access

Deployment: https://deltalab-assistants.streamlit.app/, main/app.py.
Streamlit may still label the original repository work-packages after its rename;
do not create a duplicate deployment just because that old label remains.

## December 10 remediation

Recovered context is published in commit 5d70df0, rebased over the current token
aliases and closure comparison. All 24 tests pass. The existing deployment was
rebooted and returned to its login screens. FUNDA now displays the specific Staff
read failure rather than the former generic directory error. The existing
ASSIST_TOKEN is configured but does not successfully read the canonical directory.
No token values, password values, ledger data or document bytes were changed.

The deployment's setting-name/status inspection found:

| Setting | Observed status | Required action |
|---|---|---|
| VIE_PASSWORD | Present; login worked in audit | Keep existing value |
| FUNDA_PASSWORD | Present; login works | Keep existing value |
| VIE_TOKEN | Missing | Add the existing VIE-scoped proposal token used by the standalone VIE app |
| ASSIST_TOKEN | Present; Staff query fails after reboot | Replace with the working Staff-directory read token used by VIE or Schedule |
| FUNDATEC_TOKEN | Present; assistance ledger/reference load reaches the Staff step | Keep existing value; verify full authenticated FUNDA read after fixing Staff |
| FUNDATEC_ADMIN_PASSWORD | Missing | Add the existing Coordination password if administrative modules are to be enabled |
| ASSIST_REPOSITORY / ASSIST_BRANCH | Legacy names not read by current code | Use STAFF_REPOSITORY / STAFF_BRANCH for canonical directory overrides |

Required scope: VIE_TOKEN has Contents/Pull requests read and write in DeltaLabo/vie;
ASSIST_TOKEN has Contents read in DeltaLabo/staff. Reuse the existing properly
scoped values instead of creating a broader token. Do not reuse the Staff app's
write token when a read-only consumer token is available. Do not paste secrets
into chat, source files, reports or command output.

## Apply in Streamlit Settings → Secrets

Keep other existing settings. Edit the existing ASSIST_TOKEN assignment instead
of appending a duplicate TOML key. Add the missing VIE_TOKEN and, for Coordination,
FUNDATEC_ADMIN_PASSWORD. The blank values below are placeholders, not working
credentials or instructions to clear configured values:

```toml
VIE_TOKEN = ""
ASSIST_TOKEN = ""
FUNDATEC_ADMIN_PASSWORD = ""

VIE_REPOSITORY = "DeltaLabo/vie"
VIE_BRANCH = "main"
STAFF_REPOSITORY = "DeltaLabo/staff"
STAFF_BRANCH = "main"
FUNDATEC_REPOSITORY = "DeltaLabo/fundatec"
FUNDATEC_BRANCH = "main"
```

FUNDA_PASSWORD is preferred with FUNDATEC_PASSWORD fallback. ASSIST_TOKEN is
preferred with STAFF_TOKEN fallback. A present blank preferred name masks its
legacy fallback. Configure the preferred keys consistently; do not silently
fall back to a different credential after an authentication error.

## Read-only completion checks

### Live result after the user saved secrets

Verified 2026-12-10 in a fresh browser session:

- VIE authenticated and loaded annual scholarship planning and assignment/category
  controls from VIE and Staff. The former missing-token message disappeared.
- Cierre de ejecución loaded the documented 2026 INVE00 closure, its metrics and
  monthly/semester comparison tables.
- Reportes generated in-memory results and offered Excel and selected CSV downloads.
  No saved historical report was overwritten and no appointment proposal was submitted.
- FUNDA authenticated independently and loaded the canonical Staff-linked profiles,
  balances/work summaries and the selected semester's document metadata. The former
  Staff-query failure disappeared. No uploads or account movements were submitted.
- Coordination displayed its separate configured password gate and rejected the
  ordinary app password. Its successful administrative login/screens remain unverified;
  this audit did not know or inspect the separate password.
- Logout followed by reload hid private tables and restored both tabs' password gates.

Both primary data-loading blockers are resolved in the observed live session.
This verifies read paths and in-memory report generation, not production writes
or every possible record/semester. The historical setting-status table above is
the before-remediation observation, not the current deployment configuration.

1. Save secrets and wait for Streamlit to restart; use a fresh session.
2. Sign into VIE. Verify annual scholarship planning, reports and Cierre de
   ejecución load from the intended VIE/Staff repositories. Do not save a proposal.
3. Switch to FUNDA and sign in independently. Verify profiles, balances and the
   selected semester's document metadata load. Do not upload or report payments.
4. Verify Coordination accepts its second existing password and reveals its
   administrative modules; closing it must hide those controls.
5. Log out, reload, and confirm private content remains hidden.

Until these checks pass, the deployment-access issue remains open even though
the product tests pass. The current failure does not justify copying private
sources into this repository, changing Staff identities or weakening passwords.


## Shared entry and progress corrections — 2026-12-16

The user authorized replacing the two entry prompts with one login before the
VIE/FUNDA tabs. Existing equal VIE_PASSWORD and FUNDA_PASSWORD values work without
secret edits. ASSISTANTS_PASSWORD optionally overrides both. A blank shared
setting or unequal effective legacy passwords blocks both private areas; the
Coordination password and all repository-scoped tokens remain independent.
Verify one entry prompt, both authenticated read paths, Estudiantes > Avances
with direct hours and correction history, then logout and reload. This supersedes
the separate-tab-login completion checks above; their dated observations remain
historical. No new successful live Coordination login is implied.


Live verification of source 5f62bac, 2026-12-16: the single entry prompt unlocked
VIE scholarship planning and FUNDA without a second tab login. Estudiantes >
Avances showed direct-hour entry and correction controls. The repaired assignment
showed 72 performed / 72 agreed / 0 remaining hours; its correction form showed
72 with the original 432-hour entry retained in the expanded audit history.
Coordination still required its second password. Logout and reload returned the
single entry prompt with no private tables. No test movements, uploads or payments
were submitted; the one user-authorized canonical correction was separately
verified against the private Fundatec ledger.


Follow-up verified 2026-12-16: shared authentication is in the left sidebar under
Autenticación, with no duplicate VIE/FUNDA login headings. Both areas stay blocked
before login. Source 8f6b7f8 also loaded the explicitly authorized record
reassignment: selected linked business entries appeared only under the corrected
destination; source profile had no moved work or requests. Personal documents and
existing destination work were retained. No test saves/uploads were made.
Logout/reload restored the sidebar password gate with no private content.
