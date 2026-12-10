"""Compare documented scholarship execution with the existing appointment report."""
from datetime import date
import json

import pandas as pd

from vie.reports import ENGLISH_MONTHS, make_reports
from vie.scholarships import calendar_for


CLOSURES_PATH = 'data/input/scholarship_closures.json'
MONTHS = ('Enero', 'Febrero', 'Marzo', 'Abril', 'Mayo', 'Junio', 'Julio',
          'Agosto', 'Setiembre', 'Octubre', 'Noviembre', 'Diciembre')


def read_closures(text):
    if text is None:
        return {}
    data = json.loads(text)
    if not isinstance(data, dict) or data.get('version') != 1 or not isinstance(data.get('closures'), list):
        raise ValueError('El archivo de cierres VIE tiene un formato inválido.')
    records = {}
    for entry in data['closures']:
        if not isinstance(entry, dict):
            raise ValueError('Cada cierre VIE debe ser un registro.')
        year, project = entry.get('year'), entry.get('project')
        if (type(year) is not int or not 2000 <= year <= 2100 or not isinstance(project, str)
                or not project.strip() or (year, project) in records or entry.get('currency') != 'CRC'):
            raise ValueError('El cierre debe identificar un proyecto, año y moneda válidos, sin duplicados.')
        monthly, semesters = entry.get('monthly'), entry.get('semesters')
        if (not isinstance(monthly, list) or len(monthly) != 12 or
                not isinstance(semesters, list) or len(semesters) != 2 or
                any(type(amount) is not int or amount < 0 for amount in monthly + semesters)):
            raise ValueError('El cierre debe incluir doce importes mensuales y dos semestrales en colones.')
        executed, budget, available = (entry.get(key) for key in ('executed', 'budget', 'available'))
        if (any(type(amount) is not int for amount in (executed, budget, available)) or budget < 0 or
                executed != sum(monthly) or executed != sum(semesters) or budget - executed != available):
            raise ValueError('Los totales y el saldo del cierre VIE no cuadran.')
        source, codes, extensions = entry.get('source'), entry.get('project_codes'), entry.get('extensions', [])
        if (not isinstance(source, dict) or not isinstance(source.get('filename'), str)
                or not isinstance(codes, list) or not all(isinstance(code, str) for code in codes)
                or not isinstance(extensions, list)):
            raise ValueError('El cierre debe incluir su fuente y los códigos de financiamiento.')
        for row in extensions:
            if (not isinstance(row, dict)
                    or any(not isinstance(row.get(key), str) or not row[key]
                           for key in ('staff_id', 'start', 'end', 'evidence'))
                    or any(type(row.get(key)) is not int or row[key] <= 0 for key in ('weekly_hours', 'executed'))):
                raise ValueError('Revise los datos de las extensiones documentadas.')
            first, last = (date.fromisoformat(row[key]) for key in ('start', 'end'))
            if first > last or first.year != year or last.year != year:
                raise ValueError('Las fechas de las extensiones deben pertenecer al año del cierre.')
        records[year, project] = entry
    return records


def comparison(tables, closure):
    year, project = closure['year'], closure['project']
    reports = make_reports(tables, calendar_for(year))
    totals = reports['Project costs']
    selected = totals[totals['Project ID'] == project]
    calculated = [int(selected[month].sum()) for month in ENGLISH_MONTHS.values()]
    semester_costs = []
    for semester in (1, 2):
        costs = reports[f'Semester {semester}']
        semester_costs.append(int(costs.loc[costs['Project ID'] == project, 'Total (CRC)'].sum()))

    def table(label, periods, estimates, amounts):
        return pd.DataFrame({
            label: [*periods, 'Total'],
            'Nombramientos calculados (₡)': [*estimates, sum(estimates)],
            'Ejecución reportada (₡)': [*amounts, sum(amounts)],
            'Diferencia (₡)': [*(a - c for a, c in zip(amounts, estimates, strict=True)), sum(amounts) - sum(estimates)],
        })

    return (table('Mes', MONTHS, calculated, closure['monthly']),
            table('Período', ('I semestre', 'II semestre'), semester_costs, closure['semesters']))
