"""Researcher appointments: Staff IDs, documentary references and CONS ownership."""
from datetime import date
from decimal import Decimal, InvalidOperation

import pandas as pd

RESEARCH_SCHEMAS = {
    "research_history": ("id", "code", "nombre", "ini_proy", "fin_proy", "tipo", "escuela", "ini_nom", "fin_nom", "horas", "id_asis"),
    "research_projects": ("id", "code", "title", "project_type", "start_date", "end_date", "approved_budget", "source_document", "notes"),
    "research_budgets": ("id", "research_project", "year", "category", "amount", "source_document", "source_page", "notes"),
    "research_hours": ("id", "id_asis", "research_project", "condition", "position_type", "weekly_hours", "start_date", "end_date", "cons_owner_id", "source_document", "source_page", "verification", "notes"),
    "cons_capacity": ("id", "id_asis", "weekly_hours", "start_date", "end_date", "source_document", "verification", "notes"),
}
RESEARCH_PATHS = {key: f"data/input/{key}.csv" for key in RESEARCH_SCHEMAS}
OPTIONAL = {"code", "cons_owner_id", "cons_owner_reference", "approved_budget", "notes", "ini_nom", "fin_nom"}
VERIFICATIONS = ("CIE approved", "School endorsement", "Imported - verify source")


def hours(value):
    try:
        number = Decimal(value)
        if not number.is_finite() or not 0 < number <= 168:
            raise InvalidOperation
        return number
    except (InvalidOperation, ValueError):
        raise ValueError("Weekly hours must be a number greater than 0 and no more than 168.") from None


def validate_research(dataset, row, tables):
    if dataset == "research_history":
        from datetime import datetime
        hours(row["horas"])
        for key in ("ini_proy", "fin_proy", "ini_nom", "fin_nom"):
            if row[key]:
                datetime.strptime(row[key], "%d/%m/%Y")
        if sum(p["id"] == row["id_asis"] for p in tables["staff"][1]) != 1:
            raise ValueError("Historical appointments require a registered Staff identity.")
        return
    if dataset == "research_budgets":
        from vie.data import nonnegative_money
        from vie.scholarships import project_catalog
        nonnegative_money(row["amount"])
        project = project_catalog(tables).get(row["research_project"])
        if project is None:
            raise ValueError("Select a registered project or funding allocation.")
        if not row["year"].isdigit() or not 2000 <= int(row["year"]) <= 2100:
            raise ValueError("Budget year must be between 2000 and 2100.")
        if project.get("start_date") and not int(project["start_date"][:4]) <= int(row["year"]) <= int(project["end_date"][:4]):
            raise ValueError("Budget year must fall within project execution.")
        if not row["source_page"].isdigit() or int(row["source_page"]) < 1:
            raise ValueError("Source page must be positive.")
        return
    start, end = (date.fromisoformat(row[key]) for key in ("start_date", "end_date"))
    if start.isoformat() != row["start_date"] or end.isoformat() != row["end_date"]:
        raise ValueError("Use YYYY-MM-DD dates.")
    if start > end:
        raise ValueError("Start date must be no later than end date.")
    for field in ("id_asis", "cons_owner_id"):
        if row.get(field) and sum(item["id"] == row[field] for item in tables["staff"][1]) != 1:
            raise ValueError("Select a uniquely registered Staff member, or leave the link pending.")
    if dataset == "research_projects":
        if row["approved_budget"]:
            from vie.data import nonnegative_money
            nonnegative_money(row["approved_budget"])
        return
    hours(row["weekly_hours"])
    if row["verification"] not in VERIFICATIONS:
        raise ValueError("Select a supported verification status.")
    if dataset == "research_hours":
        projects = [p for p in tables["research_projects"][1] if p["id"] == row["research_project"]]
        if len(projects) != 1:
            raise ValueError("Select a uniquely registered research project.")
        if row["start_date"] < projects[0]["start_date"] or row["end_date"] > projects[0]["end_date"]:
            raise ValueError("Appointment dates must fall within project execution dates.")
        if row["position_type"] not in ("VIE", "CONS", "REC"):
            raise ValueError("Position type must be VIE, CONS or REC.")
        if row["position_type"] == "CONS" and not row["cons_owner_id"]:
            raise ValueError("CONS hours require their original owner.")
        if row["position_type"] != "CONS" and row["cons_owner_id"]:
            raise ValueError("CONS ownership applies only to CONS hours.")
        if not row["source_page"].isdigit() or int(row["source_page"]) < 1:
            raise ValueError("Source page must be a positive whole number.")


def active(row, on_date):
    return date.fromisoformat(row["start_date"]) <= on_date <= date.fromisoformat(row["end_date"])


def research_conflicts(dataset, row, rows):
    """Reject accidental duplicate commitments while retaining distinct hour types."""
    for other in rows:
        if other is row or row.get("id") and other["id"] == row["id"]:
            continue
        if dataset == "research_budgets":
            if all(other[k] == row[k] for k in ("research_project", "year", "category")):
                raise ValueError("This project/year/budget category already exists. Edit its existing record.")
        elif dataset in ("research_hours", "cons_capacity"):
            fields = ("id_asis", "research_project", "position_type") if dataset == "research_hours" else ("id_asis",)
            if all(other[k] == row[k] for k in fields) and row["start_date"] <= other["end_date"] and other["start_date"] <= row["end_date"]:
                raise ValueError("Overlapping appointments or CONS capacity for the same person/type/project. Edit or split the existing period.")


def identity(row, owner=False):
    return row.get("cons_owner_id" if owner else "id_asis", "")


def person_label(row, tables, owner=False):
    code = row.get("cons_owner_id" if owner else "id_asis", "")
    names = {p["id"]: p["nombre"] for p in tables["staff"][1]}
    return names.get(code, f"Missing Staff: {code}")


def appointment_frame(tables, on_date=None):
    projects = {p["id"]: p for p in tables.get("research_projects", ([], []))[1]}
    records = []
    for row in tables.get("research_hours", ([], []))[1]:
        if on_date and not active(row, on_date):
            continue
        project = projects.get(row["research_project"], {})
        records.append({"ID": row["id"], "Researcher": person_label(row, tables),
            "Project": project.get("title", row["research_project"]), "Project reference": project.get("code") or project.get("id"),
            "Type": row["position_type"], "Hours per week": float(hours(row["weekly_hours"])),
            "Condition": row["condition"], "From": row["start_date"], "Until": row["end_date"],
            "CONS owner": person_label(row, tables, True) if row["position_type"] == "CONS" else "",
            "Agreement": row["source_document"], "Page": row["source_page"], "Verification": row["verification"],
            "Staff link": "Linked" if row["id_asis"] else "Pending", "Notes": row["notes"]})
    return pd.DataFrame(records, columns=("ID", "Researcher", "Project", "Project reference", "Type", "Hours per week", "Condition", "From", "Until", "CONS owner", "Agreement", "Page", "Verification", "Staff link", "Notes"))


def cons_balances(tables, on_date):
    records = []
    for capacity in tables.get("cons_capacity", ([], []))[1]:
        if not active(capacity, on_date):
            continue
        assigned = [r for r in tables.get("research_hours", ([], []))[1]
                    if r["position_type"] == "CONS" and active(r, on_date) and identity(r, True) == identity(capacity)]
        own = sum((hours(r["weekly_hours"]) for r in assigned if identity(r) == identity(capacity)), Decimal(0))
        transferred = sum((hours(r["weekly_hours"]) for r in assigned if identity(r) != identity(capacity)), Decimal(0))
        total = hours(capacity["weekly_hours"])
        records.append({"CONS owner": person_label(capacity, tables), "Capacity": float(total),
            "Assigned to owner": float(own), "Transferred": float(transferred), "Unallocated": float(total-own-transferred),
            "Verification": capacity["verification"], "Note": "Includes documentary assignments; verify endorsements and imported records."})
    known = {identity(r) for r in tables.get("cons_capacity", ([], []))[1] if active(r, on_date)}
    missing = {}
    for row in tables.get("research_hours", ([], []))[1]:
        if row["position_type"] == "CONS" and active(row, on_date) and identity(row, True) not in known:
            owner = identity(row, True)
            missing.setdefault(owner, {"CONS owner": person_label(row, tables, True), "Capacity": None, "Assigned to owner": 0.0, "Transferred": 0.0, "Unallocated": None, "Verification": "Capacity not documented for selected date", "Note": "Do not assume renewal or infer unused hours."})
            field = "Assigned to owner" if identity(row) == owner else "Transferred"
            missing[owner][field] += float(hours(row["weekly_hours"]))
    return pd.DataFrame([*records, *missing.values()])


def budget_reconciliation(tables):
    records = []
    for project in tables.get("research_projects", ([], []))[1]:
        items = [r for r in tables.get("research_budgets", ([], []))[1] if r["research_project"] == project["id"]]
        if not project["approved_budget"]:
            status = "Approved total not documented"
        elif not items:
            status = "Annual distribution not recorded"
        elif sum(Decimal(r["amount"]) for r in items) != Decimal(project["approved_budget"]):
            status = "Agreement total differs from annual distribution"
        else:
            status = "Reconciled"
        records.append({"Project": project["title"], "Approved total (CRC)": project["approved_budget"],
            "Annual distribution (CRC)": str(sum((Decimal(r["amount"]) for r in items), Decimal(0))) if items else "",
            "Status": status})
    return pd.DataFrame(records)
