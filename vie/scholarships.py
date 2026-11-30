"""One annual scholarship budget feeding the established assistant cost engine."""
from datetime import date, timedelta
from decimal import Decimal, ROUND_FLOOR

import pandas as pd

SCHOLARSHIP = "Special student assistant scholarship"
ORIGINAL_ASSIGNMENT_YEAR = 2026


def calendar_for(year):
    from vie.costs import SEMESTERS
    if year == ORIGINAL_ASSIGNMENT_YEAR:
        return {s:dict(c) for s,c in SEMESTERS.items()}
    def monday(month, number):
        first = date(year, month, 1)
        return first + timedelta(days=(7-first.weekday()) % 7 + 7*(number-1))
    return {s:dict(SEMESTERS[s], first_week=monday(2,3) if s == 1 else monday(8,1), free_week=0) for s in (1,2)}


def project_catalog(tables):
    for dataset in ("projects","research_projects"):
        ids = [p["id"] for p in tables.get(dataset,([],[]))[1]]
        if len(ids) != len(set(ids)):
            raise ValueError("Resolve duplicate project IDs before calculating scholarship costs.")
    catalog = {p["id"]:dict(p) for p in tables["projects"][1]}
    for project in tables.get("research_projects", ([],[]))[1]:
        old = catalog.get(project["id"], {})
        catalog[project["id"]] = {**old, "id":project["id"], "titulo":project["title"],
            "codigo":project["code"] or old.get("codigo", ""),
            "tipo":old.get("tipo") or ("PRE" if "extension" in project["project_type"].casefold() else "PRI"),
            "presupuesto":old.get("presupuesto", ""), "start_date":project["start_date"], "end_date":project["end_date"]}
    return catalog


def annual_budget(tables, project, year):
    from vie.data import nonnegative_money
    lines = [r for r in tables.get("research_budgets", ([],[]))[1]
             if r["research_project"] == project and int(r["year"]) == year and r["category"] == SCHOLARSHIP]
    if len(lines) > 1:
        raise ValueError("Duplicate annual scholarship budget. Review the project's budget lines.")
    if lines:
        return nonnegative_money(lines[0]["amount"]), lines[0]["source_document"], lines[0]["notes"]
    old = next((r for r in tables["projects"][1] if r["id"] == project), None)
    if year == ORIGINAL_ASSIGNMENT_YEAR and old and old.get("presupuesto"):
        return nonnegative_money(old["presupuesto"]), "Original 2026 assistant allocation", "Working allocation retained from the original assistant records; source agreement not documented."
    return None, "Not documented", "Add the annual Special student assistant scholarship budget before committing funds."


def cost_projects(tables, year):
    records = []
    for code, item in project_catalog(tables).items():
        budget, _, _ = annual_budget(tables,code,year)
        records.append({**item,"presupuesto":float(budget) if budget is not None else float("nan")})
    return records


def annual_hours(rows, year):
    return [r for r in rows if int(r.get("year") or ORIGINAL_ASSIGNMENT_YEAR) == year]


def appointment_cost(weekly_hours, first_week, last_week, config):
    from vie.costs import fun, row_costs
    dates = fun.calc_fechas(config["first_week"], int(config["free_week"]), int(first_week), int(last_week))
    if any(day.year != config["first_week"].year for day in dates):
        raise ValueError("The appointment crosses the budget year. Split it into dated annual assignments.")
    return Decimal(str(sum(row_costs(dates,int(weekly_hours),config["hourly_cost"]).values())))


def planning_frame(tables, year, configs, weekly_hours=10, weeks=None, semesters=(1,2)):
    if not semesters or weekly_hours <= 0:
        raise ValueError("Choose at least one semester and positive weekly hours.")
    weeks = weeks or {1:16,2:16}
    for semester in (1,2):
        config = configs[semester]
        if config["first_week"].year != year or config["first_week"].weekday() != 0 or config["hourly_cost"] <= 0:
            raise ValueError("Use a Monday in the budget year and a positive hourly rate for each semester.")
    unit = sum((appointment_cost(weekly_hours,1,weeks[s],configs[s]) for s in semesters),Decimal(0))
    if unit <= 0:
        raise ValueError("The appointment must have a positive cost.")
    staff = {p["id"]:p for p in tables["staff"][1]}
    costs, people, uncosted = {}, {}, {}
    for s in (1,2):
        for row in annual_hours(tables[f"hours{s}"][1],year):
            code = row["id_proy"]
            person = staff.get(row["id_asis"], {})
            if person.get("role") != "Research assistant" or person.get("tipo") != "INV":
                uncosted[code] = uncosted.get(code,0)+1
                continue
            costs[code] = costs.get(code,Decimal(0)) + appointment_cost(row["horas"],row["sem_ini"],row["sem_fin"],configs[s])
            people.setdefault(code,set()).add(row["id_asis"])
    records = []
    for code, project in project_catalog(tables).items():
        budget, source, notes = annual_budget(tables,code,year)
        active = (project.get("start_date", "9999")[:4] <= str(year) <= project.get("end_date", "0000")[:4])
        if project.get("start_date") and not active and budget is None and code not in costs and code not in uncosted:
            continue
        committed = costs.get(code,Decimal(0))
        remaining = budget-committed if budget is not None else None
        additional = int((max(remaining,Decimal(0))/unit).to_integral_value(rounding=ROUND_FLOOR)) if remaining is not None else None
        records.append({"Project ID":code,"Project":project["titulo"],"Year":year,
            "Scholarship budget (CRC)":float(budget) if budget is not None else None,
            "Assigned assistants":len(people.get(code,set())),"Assigned cost (CRC)":float(committed),
            "Remaining (CRC)":float(remaining) if remaining is not None else None,
            "Cost per additional assistant (CRC)":float(unit),"Additional assistants":additional,
            "Additional weekly hours":float(max(remaining,Decimal(0))*weekly_hours/unit) if remaining is not None else None,
            "Assignments excluded from stipend costing":uncosted.get(code,0),"Source":source,"Notes":notes})
    return pd.DataFrame(records,columns=("Project ID","Project","Year","Scholarship budget (CRC)","Assigned assistants","Assigned cost (CRC)","Remaining (CRC)","Cost per additional assistant (CRC)","Additional assistants","Additional weekly hours","Assignments excluded from stipend costing","Source","Notes"))


def local_project_tables(data_dir):
    """CLI compatibility: read the same scholarship categories as the web app."""
    from pathlib import Path
    from vie.data import read_table
    return {name:read_table((Path(data_dir)/(name+".csv")).read_text(encoding="utf-8-sig"),name)
            for name in ("projects","research_projects","research_budgets")}
