"""Staff management schemas and validation. Importing never reads or writes data."""

import csv
from decimal import Decimal, InvalidOperation
from io import StringIO
from pathlib import Path
import re

import pandas as pd
from vie.research import RESEARCH_SCHEMAS, RESEARCH_PATHS, OPTIONAL, validate_research, research_conflicts


SCHEMAS = {
    "staff": ("id", "nombre", "genero", "tipo", "carne", "carrera", "cedula", "e-mail", "telefono", "banco", "cuenta", "role", "iban"),
    "eligibility": ("id_asis", "tipo"),
    "projects": ("id", "tipo", "presupuesto", "codigo", "titulo"),
    "hours1": ("id_asis", "id_proy", "semestre", "horas", "sem_ini", "sem_fin", "year"),
    "hours2": ("id_asis", "id_proy", "semestre", "horas", "sem_ini", "sem_fin", "year"),
}
PATHS = {"projects": "data/input/projects.csv", "hours1": "data/input/hours_01.csv",
         "hours2": "data/input/hours_02.csv", "eligibility": "data/input/eligibility.csv"}
SCHEMAS.update(RESEARCH_SCHEMAS)
PATHS.update(RESEARCH_PATHS)
LABELS = {
    "id": "ID", "nombre": "Full name", "genero": "Gender", "tipo": "Type",
    "carne": "Student number", "carrera": "Degree program", "cedula": "Identity document",
    "e-mail": "Email", "telefono": "Phone", "banco": "Bank", "cuenta": "Account number", "iban": "IBAN",
    "presupuesto": "Budget (CRC)", "codigo": "Institutional project code", "titulo": "Project title",
    "id_asis": "Staff member", "id_proy": "Project", "semestre": "Semester", "role": "Role",
    "horas": "Hours per week", "sem_ini": "First week", "sem_fin": "Last week",
    "title": "Title", "description": "Description", "objectives": "Objectives", "tasks": "Tasks",
    "equipment": "Equipment", "deliverables": "Deliverables", "work breakdown": "Work breakdown",
    "payment": "Payment", "supervisor": "Supervisor", "professor": "Professor",
}
HOUR_KEY = ("id_asis", "id_proy", "year", "semestre", "sem_ini", "sem_fin")
LABELS.update({field: field.replace("_", " ").capitalize() for schema in RESEARCH_SCHEMAS.values() for field in schema if field not in LABELS})
LABELS.update(id_asis="Staff member")
LABELS["source_page"] = "Source page / worksheet number"
ROLES = ("Research assistant", "Intern", "Junior member", "Researcher", "Teaching assistant")


def read_table(text, dataset):
    reader = csv.DictReader(StringIO(text.lstrip("\ufeff")))
    fields = reader.fieldnames or []
    if len(fields) != len(set(fields)) or not set(SCHEMAS[dataset]).issubset(fields):
        raise ValueError(f"{PATHS.get(dataset, 'Staff directory')}: missing or duplicate columns.")
    rows = list(reader)
    if any(None in row or any(value is None for value in row.values()) for row in rows):
        raise ValueError(f"{PATHS.get(dataset, 'Staff directory')}: malformed CSV row.")
    return fields, rows


def write_table(fields, rows):
    out = StringIO(newline="")
    writer = csv.DictWriter(out, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue()


def attach_staff(tables, directory):
    """Use current identities; costing categories belong exclusively to VIE."""
    fields, rows = directory
    categories = {}
    for item in tables["eligibility"][1]:
        if item["id_asis"] in categories:
            raise ValueError("Duplicate VIE costing categories. Resolve them before loading records.")
        if item["tipo"] not in ("INV", "DOC"):
            raise ValueError("Invalid VIE costing category.")
        categories[item["id_asis"]] = item["tipo"]
    tables["staff"] = (list(SCHEMAS["staff"]), [
        {key: str(row.get(key, "")) for key in SCHEMAS["staff"]} | {"tipo": categories.get(row["id"], "")}
        for row in rows])
    return tables


def load_local(root, config=None):
    from vie.config import settings
    from vie.directory import load_directory
    config = config or settings()
    tables = {name: read_table((Path(root) / path).read_text(encoding="utf-8-sig"), name)
              for name, path in PATHS.items()}
    return attach_staff(tables, load_directory(config["staff_token"], config["staff_repository"],
                        config["staff_branch"], local_path=config.get("staff_local_path", "")))


def key_for(dataset, row):
    return tuple(row.get(key, "") for key in (HOUR_KEY if dataset.startswith("hours") else ("id_asis",) if dataset == "eligibility" else ("id",)))


def require(value, label, limit=300, multiline=False):
    value = str(value).strip()
    if not value or len(value) > limit or "\x00" in value or (not multiline and any(c in value for c in "\r\n")):
        raise ValueError(f"{label}: enter a valid value (maximum {limit} characters).")
    return value


def nonnegative_money(value):
    try:
        result = Decimal(str(value))
        if not result.is_finite() or result < 0:
            raise InvalidOperation
    except InvalidOperation:
        raise ValueError("Budget must be a nonnegative number, without currency symbols or thousands separators.") from None
    return result


def validate_record(dataset, values, tables):
    row = {name: str(values.get(name, "")).strip() for name in SCHEMAS[dataset] if name != "id"}
    for name, value in row.items():
        if dataset in RESEARCH_SCHEMAS and name in OPTIONAL and not value:
            continue
        if dataset == "staff" and name not in ("nombre", "role") and not value:
            continue
        require(value, LABELS[name], 12000 if dataset == "opportunities" else 300,
                multiline=dataset == "opportunities")
    if dataset in RESEARCH_SCHEMAS:
        validate_research(dataset, row, tables)
    elif dataset == "eligibility":
        if row["tipo"] not in ("INV", "DOC"):
            raise ValueError("Select a supported VIE costing category.")
        if sum(item["id"] == row["id_asis"] for item in tables["staff"][1]) != 1:
            raise ValueError("Select a uniquely registered staff member.")
    elif dataset == "projects":
        nonnegative_money(row["presupuesto"])
    elif dataset == "staff":
        if row["role"] not in ROLES:
            raise ValueError("Select a supported staff role.")
        if row["e-mail"] and not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", row["e-mail"]):
            raise ValueError("Enter a valid email address.")
    elif dataset.startswith("hours"):
        if not row["year"].isdigit() or not 2000 <= int(row["year"]) <= 2100:
            raise ValueError("Assignment year must be between 2000 and 2100.")
        for name in ("semestre", "horas", "sem_ini", "sem_fin"):
            value = row[name]
            minimum = -53 if name == "sem_ini" else 1
            if not re.fullmatch(r"-?[0-9]+", value) or int(value) < minimum:
                raise ValueError(f"{LABELS[name]} must be a whole number of at least {minimum}.")
        semester = int(dataset[-1])
        if int(row["semestre"]) != semester:
            raise ValueError("The semester must match the selected hours table.")
        if int(row["sem_ini"]) > int(row["sem_fin"]) or int(row["sem_fin"]) > 53:
            raise ValueError("The first week must be no later than the last; the last week cannot exceed 53. Zero and negative start weeks represent pre-semester assignments.")
        if int(row["horas"]) > 168:
            raise ValueError("Weekly hours cannot exceed 168.")
        from vie.scholarships import project_catalog
        if sum(item["id"] == row["id_asis"] for item in tables["staff"][1]) != 1:
            raise ValueError("Select a uniquely registered staff member.")
        catalog = project_catalog(tables)
        if row["id_proy"] not in catalog:
            raise ValueError("Select a uniquely registered project.")
        project = catalog[row["id_proy"]]
        if project.get("start_date") and not int(project["start_date"][:4]) <= int(row["year"]) <= int(project["end_date"][:4]):
            raise ValueError("Assignment year must fall within the project's execution period.")
    return row


def data_issues(tables):
    issues = []
    for dataset, (_, rows) in tables.items():
        seen = set()
        for index, row in enumerate(rows, 1):
            key = key_for(dataset, row)
            if key in seen:
                issues.append(f"{dataset}, row {index}: duplicate record key; review before editing.")
            seen.add(key)
            try:
                validate_record(dataset, row, tables)
                research_conflicts(dataset, row, rows)
            except ValueError as error:
                issues.append(f"{dataset}, row {index}: {error}")
    return issues


def display_frame(rows, fields=None):
    return pd.DataFrame(rows, columns=fields).rename(columns=LABELS)


def export_frame(frame):
    frame = frame.copy()
    for column in frame:
        frame[column] = frame[column].map(lambda value: "'" + str(value) if str(value).lstrip().startswith(("=", "+", "-", "@")) else value)
    return frame


def export_csv(fields, rows):
    return export_frame(pd.DataFrame(rows, columns=fields).rename(columns=LABELS)).to_csv(index=False).encode("utf-8-sig")
