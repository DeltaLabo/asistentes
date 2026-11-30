"""Project ID format and explicit, reference-preserving migrations."""
from copy import deepcopy
import re

PROJECT_DATASETS = ("projects", "research_projects")


def project_id(value):
    value = str(value).strip()
    if not re.fullmatch(r"[A-Z]{4}[0-9]{2}", value):
        raise ValueError("Project ID must contain four uppercase letters and two digits (for example, TEST01).")
    return value


def remap_projects(tables, aliases):
    """Only explicitly authorized project keys/references change; input is untouched."""
    for value in aliases.values():
        project_id(value)
    result = deepcopy(tables)
    fields = {"projects": ("id",), "research_projects": ("id", "project_id"),
              "hours1": ("id_proy",), "hours2": ("id_proy",),
              "research_hours": ("research_project",), "research_budgets": ("research_project",)}
    for dataset, keys in fields.items():
        for row in result[dataset][1]:
            for key in keys:
                if key in row:
                    row[key] = aliases.get(row[key], row[key])
    for dataset in PROJECT_DATASETS:
        ids = [row["id"] for row in result[dataset][1]]
        if len(ids) != len(set(ids)):
            raise ValueError("Project ID migration would merge distinct projects.")
    legacy = {row["id"] for row in result["projects"][1]}
    research = {row["id"] for row in result["research_projects"][1]}
    for dataset in ("hours1", "hours2"):
        if any(row["id_proy"] not in legacy for row in result[dataset][1]):
            raise ValueError("Migration left an unresolved assistant project reference.")
    for dataset in ("research_hours", "research_budgets"):
        valid = research | legacy if dataset == "research_budgets" else research
        if any(row["research_project"] not in valid for row in result[dataset][1]):
            raise ValueError("Migration left an unresolved research project reference.")
    if any(row.get("project_id") and row["project_id"] not in legacy for row in result["research_projects"][1]):
        raise ValueError("Migration left an unresolved project allocation link.")
    return result
