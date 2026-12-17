<!-- organization-workspace:begin -->
# asistentes - working contract

One job: Host Asistentes (GitHub DeltaLabo/asistentes): VIE student planning and FUNDA assistance UI over their canonical private repositories; preserve the historical Work Packages catalog and CLI.

## Inputs
- Working/reference: `AGENTS.md`.
- Working/reference: `README.md`.
- Working/reference: `app.py`.
- Working/reference: `vie/workspace.py`.
- Working/reference: `vie/github_store.py`.
- Working/reference: `funda/workspace.py`.
- Working/reference: `funda/store.py`.
- Working/reference: `funda/work_control.py`.
- Working/reference: `data/work_packages.csv`.
- Working/reference: `scripts/generate_work_packages.py`.

Load the selected task inputs, not the entire repository.

## Process
1. Inspect the task and existing diff; identify the source owner.
2. Edit the authoritative source, then generate only the affected outputs.
3. Run applicable checks and record actual results and source revisions.
4. Hand off affected consumers; distinguish local changes, publication, and any applicable approval.

### Configured commands
- From this repository root: `python -m unittest discover -s tests -v`.

Commands are documented, never executed by the workspace generator.

## Outputs
- The task's named deliverable, recorded with its source provenance.

## Check
Run python -m unittest discover -s tests -v using invented fixtures and mocked remote reads/writes. Validate separate VIE/FUNDA passwords, the second Fundatec coordination gate, complete-ledger saves, reviewed VIE proposals and Staff references. Never copy private source data/assets here. Work Packages data and CLI are historical; do not regenerate saved reports.

An automated check writes a task-local `check.md` inside `tmp/` or beside its deliverable beginning with `pass` or `fail: <reason>`; a failure stops the next handoff.

## Consumes from
- [vie](../vie/CONTEXT.md).
- [fundatec](../fundatec/CONTEXT.md).
- [staff](../staff/CONTEXT.md).

Root files follow the [shared convention](../workspace/ROOT_FILES.md).
<!-- organization-workspace:end -->


## Current authentication check (2026-12-16)

The user authorized one shared entry before VIE/FUNDA selection, superseding the
separate-tab-password check in the generated template above. Validate shared login,
logout, credential/source invalidation, the independent Coordination gate and
student direct-hour progress/corrections. See AGENTS.md for the current scope.
