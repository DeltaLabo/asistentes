"""VIE stipend calculation used by reports and planning."""
from datetime import date

import pandas as pd

from vie import week_helpers as fun


MONTHS = [
    "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
]
SEMESTERS = {
    1: {
        "hours_file": "hours_01.csv",
        "first_week": date(2026, 2, 16),
        "free_week": 7,
        "hourly_cost": 2400,
    },
    2: {
        "hours_file": "hours_02.csv",
        "first_week": date(2026, 8, 3),
        "free_week": 0,
        "hourly_cost": 2400,
    },
}

def row_costs(dates, weekly_hours, hourly_cost):
    """Calculate monthly costs by the month in which each work week starts."""
    values = {month: 0.0 for month in MONTHS}
    costs = fun.costo_por_mes(dates, weekly_hours, hourly_cost)
    for month, _, amount in costs:
        values[MONTHS[month - 1]] = amount
    return values


def validate_hours_file(hours, semester, filename):
    found_semesters = set(hours["semestre"].astype(int))
    if found_semesters != {semester}:
        raise ValueError(
            f"{filename} must contain only semester {semester}; "
            f"found {sorted(found_semesters)}"
        )


def calculate_semester(semester, staff, projects, hours, config=None):
    config = config or SEMESTERS[semester]
    if "year" in hours:
        hours = hours[pd.to_numeric(hours["year"]) == config["first_week"].year]
    if not hours.empty:
        validate_hours_file(hours, semester, config["hours_file"])

    staff_member_index = staff.set_index("id")
    project_index = projects.set_index("id")
    cost_rows = []
    detail_rows = []

    for row in hours.itertuples(index=False):
        if row.id_asis not in staff_member_index.index:
            raise ValueError(f"Missing staff data for {row.id_asis}")
        if row.id_proy not in project_index.index:
            raise ValueError(f"Missing project data for {row.id_proy}")
        if staff_member_index.at[row.id_asis, "tipo"] != "INV":
            continue
        if "role" in staff_member_index.columns and staff_member_index.at[row.id_asis, "role"] != "Research assistant":
            continue

        dates = fun.calc_fechas(
            config["first_week"],
            config["free_week"],
            int(row.sem_ini),
            int(row.sem_fin),
        )
        for index in range(0, len(dates), 2):
            detail_rows.append({
                "id_proy": row.id_proy,
                "tipo": project_index.at[row.id_proy, "tipo"],
                "id_asis": row.id_asis,
                "fecha_ini": dates[index],
                "fecha_fin": dates[index + 1],
                "horas_semana": int(row.horas),
                "semestre": semester,
            })

        monthly_costs = row_costs(
            dates, int(row.horas), config["hourly_cost"]
        )
        cost_rows.append({
            "id_proy": row.id_proy,
            "id_asis": row.id_asis,
            **monthly_costs,
        })

    costs = pd.DataFrame(cost_rows, columns=["id_proy", "id_asis", *MONTHS])
    costs = costs.groupby(["id_proy", "id_asis"], as_index=False)[MONTHS].sum()
    costs = costs.sort_values(["id_proy", "id_asis"]).reset_index(drop=True)
    costs["total"] = costs[MONTHS].sum(axis=1)

    staff_costs = costs.copy()
    staff_costs["nombre"] = staff_costs["id_asis"].map(
        staff_member_index["nombre"]
    )
    staff_costs = staff_costs.reindex(
        columns=["id_proy", "id_asis", "nombre"] + MONTHS + ["total"]
    )

    project_costs = costs.groupby("id_proy")[MONTHS].sum().reset_index()
    project_costs["total"] = project_costs[MONTHS].sum(axis=1)

    details = pd.DataFrame(detail_rows)
    return details, staff_costs, project_costs
