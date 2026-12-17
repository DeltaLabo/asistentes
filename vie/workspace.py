"""VIE assistant appointments, scholarship planning and cost reports."""

import hashlib
import hmac
from uuid import uuid4
from pathlib import Path

import streamlit as st

from vie.data import LABELS, SCHEMAS, data_issues, display_frame, export_csv, export_frame, key_for, load_local
from vie.github_store import VIEStore, GitHubError
from vie.reports import make_reports, workbook
from vie.config import settings
from vie.closures import CLOSURES_PATH, comparison, read_closures
from vie.research import budget_reconciliation
from zoneinfo import ZoneInfo
from datetime import datetime
from vie.scholarships import calendar_for, project_catalog, planning_frame


def client_for(config):
    return VIEStore(config["token"], config["repository"], config["branch"], staff_token=config["staff_token"], staff_repository=config["staff_repository"], staff_branch=config["staff_branch"]) if config["token"] else None


@st.cache_data(ttl=30, max_entries=4, show_spinner=False)
def live_data(token, repository, branch, staff_token, staff_repository, staff_branch):
    store = VIEStore(token, repository, branch, staff_token=staff_token,
                     staff_repository=staff_repository, staff_branch=staff_branch)
    sha = store.head()
    return store.snapshot(sha), sha


def authenticated(password):
    if not password.strip():
        st.info("VIE is not enabled. Configure VIE_PASSWORD in Streamlit Secrets.")
        return False
    version = hashlib.sha256(password.encode()).hexdigest()
    if st.session_state.get("vie_authenticated_version") == version:
        if st.session_state.get('assistant_auth') and st.session_state.get('assistant_auth') == st.session_state.get('assistant_source'):
            return True
        if st.button("Log out"):
            st.session_state.clear()
            st.rerun()
        return True
    with st.form("vie_login"):
        entered = st.text_input("VIE password", type="password", key="vie_login_password")
        submitted = st.form_submit_button("Log in")
    if submitted:
        if hmac.compare_digest(entered.encode(), password.encode()):
            st.session_state["vie_authenticated_version"] = version
            st.session_state.pop("vie_login_password", None)
            st.rerun()
        st.error("Incorrect password.")
    return False


def row_label(dataset, row):
    if dataset.startswith("hours"):
        return f"{row['id_asis']} / {row['id_proy']} · {row['year']} · weeks {row['sem_ini']}–{row['sem_fin']}"
    if dataset == "eligibility":
        return row["id_asis"]
    field = {"staff": "nombre", "projects": "titulo"}[dataset]
    return f"{row[field]} · {row['id']}"


def entry_fields(dataset, original, tables):
    values = {}
    for field in SCHEMAS[dataset]:
        value = original.get(field, "") if original else ""
        key = "editor_" + field
        if field in ("id_asis", "id_proy"):
            source = "staff" if field == "id_asis" else "projects"
            unique = {code:f"{row['titulo']} · {code}" for code,row in project_catalog(tables).items()} if source == "projects" else {row["id"]: row_label(source, row) for row in tables[source][1]}
            choices = sorted(unique, key=lambda code: unique[code].casefold())
            if value and value not in choices:
                choices.append(value)
            choice = st.selectbox(LABELS[field], choices, index=choices.index(value) if value in choices else None,
                                  format_func=lambda code, names=unique: names.get(code, f"Missing record: {code}"), key=key)
            values[field] = choice or ""
        elif field == "tipo":
            choices = list(dict.fromkeys(["INV", "DOC", *[row[field] for row in tables[dataset][1] if row[field]], *([value] if value else [])]))
            values[field] = st.selectbox(LABELS[field], choices, index=choices.index(value) if value in choices else None, key=key) or ""
        elif dataset.startswith("hours"):
            if field == "year":
                values[field] = str(st.number_input("Year", min_value=2000, max_value=2100, step=1, key=key))
            elif field == "semestre":
                values[field] = dataset[-1]
                st.caption(f"Semester: {dataset[-1]}")
            else:
                minimum = -53 if field == "sem_ini" else 1
                values[field] = str(st.number_input(LABELS[field], min_value=minimum, step=1, key=key))
        else:
            values[field] = st.text_input(LABELS[field], max_chars=300, key=key)
    return values


def manage(dataset, tables, client, filters=None, defaults=None):
    fields, rows = tables[dataset]
    filters, defaults = filters or {}, defaults or {}
    rows = [row for row in rows if all(row.get(key) == str(value) for key,value in filters.items())]
    st.dataframe(display_frame(rows, fields), hide_index=True, width="stretch")
    st.download_button("Download approved records (CSV)", export_csv(fields, rows), file_name=dataset + ".csv", mime="text/csv")
    mode = st.radio("Action", ("View", "Add", "Edit"), horizontal=True)
    if mode == "View":
        return
    if client is None:
        st.info("Local preview: forms can be filled in, but saving requires VIE_TOKEN.")
    original = None
    if mode == "Edit":
        keys = [key_for(dataset, row) for row in rows]
        eligible = [row for row, key in zip(rows, keys) if keys.count(key) == 1]
        if not eligible:
            st.info("No uniquely identified records are available to edit.")
            return
        selected = st.selectbox("Record to edit", range(len(eligible)), format_func=lambda index: row_label(dataset, eligible[index]))
        original = eligible[selected]
    context = (dataset, mode, tuple(sorted(filters.items())), key_for(dataset, original) if original else None)
    if st.session_state.get("editor_context") != context:
        for key in list(st.session_state):
            if key.startswith("editor_"):
                del st.session_state[key]
        st.session_state.update(editor_context=context, editor_original=dict(original) if original else None, editor_id=uuid4().hex)
    frozen = st.session_state["editor_original"]
    for field in SCHEMAS[dataset]:
        key = "editor_" + field
        if key in st.session_state:
            continue
        value = frozen.get(field, "") if frozen else defaults.get(field, "")
        if dataset.startswith("hours") and field in ("horas", "sem_ini", "sem_fin", "year"):
            if field == "year" and not value:
                value = datetime.now(ZoneInfo("America/Costa_Rica")).year
            value = int(value) if value else 1
        elif not value and field in ("tipo", "id_asis", "id_proy"):
            value = None
        st.session_state[key] = value
    st.session_state.setdefault("editor_person", "")
    st.session_state.setdefault("editor_reason", "")
    if st.session_state.get("editor_saved"):
        st.success("Proposal submitted. Approved data changes only after review and merge.")
        st.link_button("Review proposal on GitHub", st.session_state["editor_saved"])
        if st.button("Start another change"):
            st.session_state.pop("editor_context", None)
            st.rerun()
        return
    with st.form("record_form"):
        values = entry_fields(dataset, st.session_state["editor_original"], tables)
        person = st.text_input("Recorded by", max_chars=100, key="editor_person")
        reason = st.text_input("Reason / note", max_chars=300, key="editor_reason")
        submitted = st.form_submit_button("Submit for review", disabled=client is None)
    if submitted:
        try:
            with st.spinner("Saving proposal in GitHub…"):
                url = client.propose(st.session_state["editor_id"], dataset, values, person, reason, st.session_state["editor_original"])
        except (ValueError, GitHubError) as error:
            st.error(str(error))
            return
        st.session_state["editor_saved"] = url
        st.rerun()


def reports(tables):
    st.caption("Build scholarship cost reports by year. Annual Special student assistant scholarship lines provide the budget. Costs include Research assistants with category INV. Missing annual budgets remain unknown. Generating reports does not change saved budgets or hours.")
    year = st.number_input("Report year", min_value=2000, max_value=2100, value=datetime.now(ZoneInfo("America/Costa_Rica")).year)
    defaults_by_semester = calendar_for(year)
    if year != 2026:
        st.caption("Calendar and rates are planning assumptions. Confirm the official semester dates, break weeks and hourly rate before issuing appointments.")
    configs = {}
    with st.form("report_settings"):
        for semester, defaults in defaults_by_semester.items():
            st.subheader(f"Semester {semester} calculation settings")
            configs[semester] = {
                "first_week": st.date_input("First Monday", value=defaults["first_week"], key=f"report_start_{year}_{semester}"),
                "free_week": st.number_input("Break week (0 means no break)", min_value=0, max_value=53, value=defaults["free_week"], key=f"report_break_{year}_{semester}"),
                "hourly_cost": st.number_input("Hourly rate (CRC)", min_value=0, value=defaults["hourly_cost"], key=f"report_rate_{year}_{semester}"),
                "hours_file": defaults["hours_file"],
            }
        build = st.form_submit_button("Generate reports")
    if build:
        try:
            if any(config["first_week"].weekday() != 0 for config in configs.values()):
                raise ValueError("The first week must start on a Monday.")
            if any(config["first_week"].year != year for config in configs.values()):
                raise ValueError("Semester dates must belong to the selected report year.")
            issues = [issue for issue in data_issues(tables) if issue.startswith(("hours", "projects"))]
            if issues:
                raise ValueError("Resolve project/hour data issues before generating reports: " + issues[0])
            st.session_state["report_result"] = make_reports(tables, configs)
        except (ValueError, KeyError, TypeError) as error:
            st.session_state.pop("report_result", None)
            st.error(str(error))
    if st.session_state.get("report_result") is not None:
        result = st.session_state["report_result"]
        st.caption("Generated from the approved snapshot loaded when Generate reports was pressed. Settings apply to this download and are not saved as repository defaults.")
        st.download_button("Download all reports (Excel)", workbook(result), file_name="vie_reports.xlsx")
        chosen = st.selectbox("Report", list(result))
        st.dataframe(result[chosen], hide_index=True, width="stretch")
        st.download_button("Download selected report (CSV)", export_frame(result[chosen]).to_csv(index=False).encode("utf-8-sig"), file_name="vie_report.csv", mime="text/csv")


def assistant_planning(tables, client):
    st.subheader("Special student assistant scholarship")
    st.caption("Plan assistant appointments against each project's annual scholarship budget. Assigned costs use the existing week, break, monthly allocation and eligibility rules. Funds are not transferred between projects.")
    year = st.number_input("Budget year", min_value=2000, max_value=2100, value=datetime.now(ZoneInfo("America/Costa_Rica")).year+1, key="planning_year")
    weekly = st.number_input("Weekly hours per additional assistant", min_value=1, max_value=40, value=10)
    semesters = st.multiselect("Appointment semesters", (1,2), default=(1,2))
    configs, weeks = calendar_for(year), {}
    with st.expander("Calendar, rates and appointment length"):
        st.caption("For future years these are editable planning assumptions, not a verified institutional calendar or rate. Counts refer to a full appointment across the selected semesters.")
        for semester in (1,2):
            st.write(f"Semester {semester}")
            config = configs[semester]
            config["first_week"] = st.date_input("First Monday",value=config["first_week"],key=f"plan_start_{year}_{semester}")
            config["hourly_cost"] = st.number_input("Hourly rate (CRC)",min_value=1,value=config["hourly_cost"],key=f"plan_rate_{year}_{semester}")
            config["free_week"] = st.number_input("Break week (0 means no break)",min_value=0,max_value=53,value=config["free_week"],key=f"plan_break_{year}_{semester}")
            weeks[semester] = st.number_input("Weeks per appointment",min_value=1,max_value=53,value=16,key=f"plan_weeks_{year}_{semester}")
    try:
        frame = planning_frame(tables,year,configs,weekly,weeks,tuple(semesters))
    except ValueError as error:
        st.error(str(error))
        return
    known = frame[frame["Scholarship budget (CRC)"].notna()]
    st.metric("Additional assistants supported by listed budgets", int(known["Additional assistants"].sum()))
    st.caption(f"{weekly} hours/week across semesters {', '.join(map(str,semesters))}. Each project is rounded down separately. Unknown budgets are excluded from the count.")
    st.dataframe(frame[["Project ID","Scholarship budget (CRC)","Assigned cost (CRC)","Remaining (CRC)","Additional assistants","Additional weekly hours"]],hide_index=True,width="stretch",
        column_config={column:st.column_config.NumberColumn(format="%.2f") for column in ("Scholarship budget (CRC)","Assigned cost (CRC)","Remaining (CRC)","Additional weekly hours")})
    if not frame.empty:
        st.caption(f"One additional appointment costs CRC {frame.iloc[0]['Cost per additional assistant (CRC)']:,.2f} with the selected hours, semesters and rates.")
    with st.expander("Budget sources, project names and costing exclusions"):
        st.dataframe(frame,hide_index=True,width="stretch")
    st.download_button("Download assistant plan (CSV)",export_frame(frame).to_csv(index=False).encode("utf-8-sig"),f"assistant_plan_{year}.csv","text/csv")
    if (frame["Remaining (CRC)"].fillna(0)<0).any():
        st.warning("Assigned costs exceed a project's scholarship budget. Review its appointments or documented budget.")
    if (frame["Assignments excluded from stipend costing"]>0).any():
        st.warning("Some assignments are excluded from stipend costs because the Staff role or VIE costing category does not qualify. Review Costing categories before relying on the remaining balance.")
    if frame["Scholarship budget (CRC)"].isna().any():
        st.info("Some projects have no documented scholarship budget for this year. Register the annual scholarship budget in VIE to calculate capacity.")
    discrepancies = budget_reconciliation(tables)
    if not discrepancies.empty and (discrepancies["Status"] == "Agreement total differs from annual distribution").any():
        st.warning("A source agreement's global total differs from its annual distribution. Review the project budget notes before confirming appointments.")
    action = st.radio("Scholarship records",("Assistant assignments", "Costing categories"),horizontal=True)
    if action == "Assistant assignments":
        semester = st.selectbox("Semester",(1,2),key="planning_semester")
        manage(f"hours{semester}",tables,client,filters={"year":str(year)},defaults={"year":str(year)})
    else:
        manage("eligibility",tables,client)


def closure_screen(tables, client, sha, local_path):
    st.subheader('Cierre de ejecución')
    try:
        if client:
            source = client.read(CLOSURES_PATH, sha, optional=True)
        else:
            path = Path(local_path) / CLOSURES_PATH
            source = path.read_text(encoding='utf-8') if path.exists() else None
        closures = read_closures(source)
        if not closures:
            st.info('No hay cierres documentados en el repositorio VIE.')
            return
        selected = st.selectbox('Año y proyecto', sorted(closures, reverse=True),
                                format_func=lambda key: f'{key[0]} · {key[1]}')
        closure = closures[selected]
        monthly, semesters = comparison(tables, closure)
    except (GitHubError, ValueError, OSError) as error:
        st.error(f'No se pudo mostrar el cierre: {error}')
        return

    st.caption('CF ' + ', '.join(closure['project_codes']) + ' · ' + closure['source']['filename'])
    budget, actual, available = st.columns(3)
    budget.metric('Presupuesto reportado', f"₡{closure['budget']:,.0f}")
    actual.metric('Ejecución reportada', f"₡{closure['executed']:,.0f}")
    available.metric('Disponible al cierre', f"₡{closure['available']:,.0f}")
    st.caption('Diferencia = ejecución reportada menos nombramientos calculados con el calendario y la tarifa de referencia del año.')
    st.dataframe(semesters, hide_index=True, width='stretch')
    st.dataframe(monthly, hide_index=True, width='stretch')
    st.download_button('Descargar comparación mensual (CSV)', export_frame(monthly).to_csv(index=False).encode('utf-8-sig'),
                       f"cierre_{closure['project']}_{closure['year']}.csv", 'text/csv')
    if closure.get('extensions'):
        names = {person['id']: person['nombre'] for person in tables['staff'][1]}
        with st.expander('Extensiones documentadas'):
            st.dataframe([
                {'Asistente': names.get(row['staff_id'], row['staff_id']), 'Inicio': row['start'], 'Fin': row['end'],
                 'Horas semanales': row['weekly_hours'], 'Ejecución (₡)': row['executed'], 'Referencia': row['evidence']}
                for row in closure['extensions']
            ], hide_index=True, width='stretch')


def workspace(config):
    with st.sidebar:
        if not st.session_state.get('assistant_auth'):
            st.header("Autenticación VIE")
        allowed = authenticated(config["password"])
    if not allowed:
        return

    client = client_for(config)
    if not client and not config["local_path"].strip():
        st.info("Configure VIE_TOKEN para consultar el presupuesto y los nombramientos.")
        return

    if st.button("Refresh approved VIE data"):
        live_data.clear()
        for key in ("editor_context", "report_result"):
            st.session_state.pop(key, None)
        st.rerun()
    sha = None
    try:
        if client:
            tables, sha = live_data(config["token"], config["repository"], config["branch"],
                               config["staff_token"], config["staff_repository"], config["staff_branch"])
        else:
            tables = load_local(Path(config["local_path"]), config)
    except (GitHubError, ValueError, OSError) as error:
        st.error(str(error))
        return

    if not client:
        st.info("Vista local de solo lectura.")
    st.link_button("Open Staff directory", "https://deltalab-staff.streamlit.app/")
    issues = [issue for issue in data_issues(tables) if issue.startswith(("hours", "projects", "eligibility"))]
    if issues:
        with st.expander(f"Data to review ({len(issues)})"):
            for issue in issues:
                st.write(issue)
    section = st.radio("VIE", ("Nombramientos", "Reportes", "Cierre de ejecución"), horizontal=True, key="vie_section")
    if section == "Nombramientos":
        assistant_planning(tables, client)
    elif section == "Reportes":
        reports(tables)
    else:
        closure_screen(tables, client, sha, config["local_path"])
