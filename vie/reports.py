"""In-memory downloads using the repository's established cost calculations."""

from io import BytesIO

import pandas as pd

from vie.data import SCHEMAS, export_frame
from vie.branding import brand_sheet
from vie.costs import MONTHS, SEMESTERS, calculate_semester
from vie.scholarships import cost_projects, annual_hours


ENGLISH_MONTHS = dict(zip(MONTHS, ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")))
REPORT_LABELS = {**ENGLISH_MONTHS, "id_proy": "Project ID", "id_asis": "Staff ID", "nombre": "Full name", "total": "Total (CRC)", "presupuesto": "Budget (CRC)", "disponible": "Remaining budget (CRC)", "porc_ejecucion": "Budget used (%)", "fecha_ini": "Start date", "fecha_fin": "End date", "horas_semana": "Hours per week", "semestre": "Semester", "tipo": "Project type"}


def make_reports(tables, configs=None):
    configs = configs or SEMESTERS
    year = configs[1]["first_week"].year
    if configs[2]["first_week"].year != year:
        raise ValueError("Both semesters must use the same assignment year.")
    staff = pd.DataFrame(tables["staff"][1], columns=SCHEMAS["staff"])
    projects = pd.DataFrame(cost_projects(tables,year), columns=SCHEMAS["projects"])
    if staff["id"].duplicated().any() or projects["id"].duplicated().any():
        raise ValueError("Resolve duplicate staff or project IDs before generating reports.")
    projects["presupuesto"] = pd.to_numeric(projects["presupuesto"])
    results = {}
    details, staff_costs = [], []
    for semester in (1, 2):
        hours = pd.DataFrame(annual_hours(tables[f"hours{semester}"][1],year), columns=SCHEMAS[f"hours{semester}"])
        for name in ("semestre", "horas", "sem_ini", "sem_fin"):
            hours[name] = pd.to_numeric(hours[name], errors="raise")
        detail, costs, _ = calculate_semester(semester, staff, projects, hours, (configs or SEMESTERS)[semester])
        details.append(detail)
        staff_costs.append(costs)
        results[f"Semester {semester}"] = costs.rename(columns=REPORT_LABELS)
    combined = pd.concat(staff_costs, ignore_index=True)
    combined = combined.groupby(["id_proy", "id_asis", "nombre"], as_index=False)[MONTHS].sum()
    combined["total"] = combined[MONTHS].sum(axis=1)
    totals = combined.groupby("id_proy", as_index=False)[MONTHS].sum()
    totals["total"] = totals[MONTHS].sum(axis=1)
    totals["presupuesto"] = totals["id_proy"].map(projects.set_index("id")["presupuesto"])
    totals["disponible"] = totals["presupuesto"] - totals["total"]
    totals["porc_ejecucion"] = (100 * totals["total"] / totals["presupuesto"].replace(0, float("nan"))).round(1)
    results["Staff costs"] = combined.rename(columns=REPORT_LABELS)
    results["Project costs"] = totals.rename(columns=REPORT_LABELS)
    results["Assignment details"] = pd.concat(details, ignore_index=True).rename(columns=REPORT_LABELS)
    return results


def workbook(reports):
    output = BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        for name, frame in reports.items():
            export_frame(frame).to_excel(writer, index=False, sheet_name=name[:31])
            brand_sheet(writer.sheets[name[:31]])
    return output.getvalue()
