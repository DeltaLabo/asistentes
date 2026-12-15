"""Private profiles, supporting uploads, appointment renewals and proposal drafts."""
from datetime import date
import csv
import io

import streamlit as st

from funda.ledger import entities, digest, today, money, number, active_students, PROFILE_FIELDS
from funda.eligibility import appointments, terms, documents, completeness, eligibility
from funda.files import prepare_file, document_reference, profile_document_name
from funda.store import StoreError
from funda.document_downloads import load_documents, batch_html
from funda.proposals import template, validate_proposal, proposal_pdf, proposal_text
from funda.config import coordinator_authorized

from funda.references import reference


def profile_csv(people, selected):
    """Excel-compatible CSV containing only the selected profile information."""
    output = io.StringIO(newline='')
    writer = csv.writer(output)
    writer.writerow(PROFILE_FIELDS.values())
    for sid in selected:
        values = []
        for field in PROFILE_FIELDS:
            value = str(people[sid].get(field, ''))
            # Treat user-entered text as data when opening the export in Excel.
            if value.lstrip().startswith(('=', '+', '-', '@')) or value.startswith(('\t', '\r', '\n')):
                value = "'" + value
            values.append(value)
        writer.writerow(values)
    return output.getvalue().encode('utf-8-sig')


def personal_completeness(person):
    missing = [label for field, label in PROFILE_FIELDS.items() if not str(person.get(field, '')).strip()]
    return not missing, missing


def profile_completeness(data, person, authorization, term):
    missing = personal_completeness(person)[1] + completeness(data, person['id'], authorization, term)[1]
    return not missing, missing


def agreement_text(authorization):
    references = reference('assets/agreement-references.json')
    return references.get(authorization['file']['sha256'], agreement_memo(authorization))


def agreement_memo(authorization):
    return document_reference(authorization['file'], authorization['memo'])


def choose_term(data, key):
    options = sorted(terms(data), reverse=True)
    if not options:
        st.info('No hay un período de documentos disponible. Consulte a coordinación.')
        return None
    return st.selectbox('Período del informe de matrícula', options, key=key,
                        format_func=lambda code: f"{code[:4]} · Semestre {'I' if code[-1]=='1' else 'II'}")


def choose_student(data, key, include_archived=False, *, label='Estudiante'):
    people = entities(data, 'student') if include_archived else active_students(data)
    if not people:
        st.info('Agregue un estudiante para comenzar.')
        return None
    shared = st.session_state.get('selected_student')
    if shared in people and st.session_state.get(key) != shared:
        st.session_state[key] = shared
    elif st.session_state.get(key) not in people:
        st.session_state.pop(key, None)
    def remember():
        st.session_state['selected_student'] = st.session_state[key]
    selected = st.selectbox(label, list(people), format_func=lambda id: people[id]['name'], key=key,
                            on_change=remember)
    st.session_state['selected_student'] = selected
    return selected


def student_management(data, store, submit):
    people = entities(data, 'student')
    if not people:
        return
    with st.expander('Eliminar o recuperar asistentes'):
        st.caption('Eliminar retira al asistente del listado activo. Sus saldos, nombramientos, documentos e historial se conservan. Puede recuperarlo aquí para registrar nuevos cambios.')
        sid = st.selectbox('Asistente a eliminar o recuperar', list(people), key='manage_student',
            format_func=lambda sid: people[sid]['name'] + (' · Retirado' if people[sid].get('archived') else ' · Activo'))
        person = people[sid]
        action = 'Recuperar asistente' if person.get('archived') else 'Eliminar asistente'
        with st.form('student_status_' + sid + '_' + str(st.session_state.get('revision', 0))):
            notes = st.text_area('Motivo de la eliminación o recuperación')
            actor = st.text_input('Registrado por')
            confirmed = st.checkbox('Confirmo que deseo ' + ('recuperar' if person.get('archived') else 'eliminar del listado activo') + ' a este asistente.')
            if st.form_submit_button(action, disabled=store is None):
                if not confirmed:
                    st.error('Confirme la acción antes de guardar.')
                else:
                    submit(store, data, [dict(kind='student_status', student=sid, archived=not person.get('archived', False),
                        expected_hash=digest(person), notes=notes, actor=actor)])


def request_documents(data, store, sid, aid, term):
    st.caption('Matrícula, identificación y acuerdo del estudiante y semestre seleccionados, en ese orden.')
    st.caption('Si el navegador pide permiso para descargar varios archivos, permita las descargas de esta app.')
    key = f'request_documents_{sid}_{aid}_{term}'
    if st.button('Descargar documentos', key=key, width='stretch'):
        try:
            files = load_documents(data, sid, aid, term, store)
        except StoreError as error:
            st.error(str(error))
            return
        st.html(batch_html(files), unsafe_allow_javascript=True)
        st.success('Se solicitaron las descargas de los documentos disponibles.')
        if len(files) != 3:
            st.info('El expediente está incompleto. Los archivos faltantes se suben en Perfiles.')
        with st.expander('Si el navegador bloquea alguna descarga'):
            st.caption('Puede descargar cada archivo aquí.')
            for index, file in enumerate(files):
                st.download_button(file['name'], file['data'], file['name'], file['mime'],
                    key=key + '_fallback_' + str(index), on_click='ignore', width='stretch')


def named_requests(data, store, submit, sid, *, aid=None, term=None, key='named'):
    requests = {rid: e for rid, e in entities(data, 'fundatec_request').items()
                if e['student'] == sid and (aid is None or e['authorization'] == aid) and (term is None or e['term'] == term)}
    from funda.settlements import received, request_remaining
    receipts = list(entities(data, 'fundatec_receipt').values())
    if not requests:
        st.caption('No hay asistencias nombradas registradas para esta selección.')
        return
    st.markdown('**Asistencias nombradas y pagos recibidos**')
    st.dataframe([{'Inicio': e['start'], 'Final': e['end'], 'Fecha de pago en Fundatec': e.get('form_payment_date', '') if e.get('weeks') else e['date'],
        'Horas por semana': e.get('weekly_hours', ''), 'Semanas': str(len(e['weeks'])) if e.get('weeks') else '',
        'Horas totales': float(e['hours']), 'Moneda': e['currency'], 'Monto nombrado': float(e['amount']),
        'Monto recibido': float(received(data, rid)), 'Saldo pendiente': float(request_remaining(data, e)),
        'Estado': 'Pagado' if request_remaining(data, e) == 0 else 'Pago parcial' if received(data, rid) else 'Nombrado · pendiente de pago',
        'Último depósito': max((r['date'] for r in receipts if r['request'] == rid), default='')} for rid, e in requests.items()], hide_index=True, width='stretch')
    with st.expander('Copiar fechas, horas y monto registrados'):
        chosen = st.selectbox('Asistencia registrada', list(requests), key=key + '_copy_request',
            format_func=lambda rid: f"{requests[rid]['start']} a {requests[rid]['end']} · {requests[rid]['hours']} h")
        entry = requests[chosen]
        for label, value in [('Horas', entry['hours']), ('Monto', entry['amount']),
                             ('Inicio', date.fromisoformat(entry['start']).strftime('%d/%m/%Y')),
                             ('Final', date.fromisoformat(entry['end']).strftime('%d/%m/%Y'))]:
            st.caption(label)
            st.code(value, language=None)
        if entry.get('weeks'):
            st.dataframe([{'Desde': w['start'], 'Hasta': w['end'], 'Horas': float(w['hours'])} for w in entry['weeks']], hide_index=True, width='stretch')
        payment_day = entry.get('form_payment_date') if entry.get('weeks') else entry['date']
        if payment_day:
            st.caption('Fecha de pago en Fundatec')
            st.code(date.fromisoformat(payment_day).strftime('%d/%m/%Y'), language=None)
    st.caption('Los pagos recibidos se registran en Registros → Movimientos.')


def request_copy_field(label, value):
    st.markdown('**' + label + '**')
    if value:
        st.code(value, language=None)
    else:
        st.info('Pendiente de completar en Staff.')


def fundatec_form(data, store, submit, sid, aid, term, *, key):
    a = appointments(data, sid)[aid]
    person = entities(data, 'student')[sid]
    with st.expander('Distribución de horas y tarifa aprobada'):
        distribution = st.radio('Distribución de horas', ['Horas por semana', 'Horas totales en una semana'], horizontal=True, key=key + '_distribution')
        weekly = distribution == 'Horas por semana'
        hours = st.text_input('Horas por semana' if weekly else 'Total de horas', '', key=key + '_hours')
        st.caption(f"Tarifa aprobada: {a['currency']} {a['rate']} por hora. Vigencia: {a['start']} a {a['end']}.")
    weekly = distribution == 'Horas por semana'
    totals = st.container()
    start = st.date_input('Fecha inicio', value=None, key=key + '_start')
    end = st.date_input('Fecha final', value=None, key=key + '_end')
    amount = None
    try:
        total_hours = number(hours)
        if weekly:
            from funda.fundatec_requests import weekly_allocations
            if start is None or end is None:
                raise ValueError('Indique las fechas para calcular el total.')
            weeks = weekly_allocations(start.isoformat(), end.isoformat(), hours)
            total_hours *= len(weeks)
        amount = money(total_hours * number(a['rate']))
        with totals:
            st.metric('Total de horas', str(total_hours))
            st.metric('Monto total de la solicitud', f"{a['currency']} {amount}")
        if weekly:
            with st.expander('Revisar horas por semana'):
                st.caption(f'{len(weeks)} semanas × {hours} horas = {total_hours} horas totales. Semanas de lunes a domingo; máximo 20 horas por semana.')
                st.dataframe([{'Desde': w['start'], 'Hasta': w['end'], 'Horas': float(w['hours'])} for w in weeks], hide_index=True, width='stretch')
    except ValueError as error:
        with totals:
            st.metric('Total de horas', '—')
            st.metric('Monto total de la solicitud', '—')
        if hours and start is not None and end is not None:
            st.info(str(error))
    request_copy_field('Acuerdo de Escuela o Comité Técnico', agreement_text(a))
    request_copy_field('Justificación del gasto', 'Asistencia')
    st.markdown('**Declaración jurada**')
    st.caption('Revise el informe del semestre vigente antes de marcar la declaración jurada en Fundatec.')
    request_copy_field('Carné', person.get('reference', ''))
    request_copy_field('Tipo de asistencia', 'Ocasional')
    request_copy_field('Proyecto', 'DeltaLAB')
    with st.form(key + '_' + sid + '_' + aid + '_' + str(st.session_state.get('revision', 0))):
        payment_date = st.date_input('Fecha de pago indicada en el formulario Fundatec', value=None)
        st.caption('Monto de esta solicitud para la fecha de pago')
        if amount:
            st.code(amount, language=None)
        else:
            st.info('Complete las horas y fechas para calcular el monto.')
        if weekly:
            st.caption('La fecha de pago es la indicada en Fundatec. Las horas se reservan en cada semana del período; la recepción real se registra después.')
        else:
            st.caption('La semana de esta fecha controla el máximo de 20 horas. La recepción real se registra después.')
        reference = st.text_input('Número de solicitud de pago en Fundatec (opcional)')
        actor = st.text_input('Registrado por', key=key + '_actor')
        confirmed = st.checkbox('Confirmo que estos datos son los que ingresé en el formulario Fundatec.')
        if st.form_submit_button('Registrar como nombrado, pendiente de pago', disabled=store is None or entities(data, 'student')[sid].get('archived', False), type='primary'):
            if not confirmed or start is None or end is None or (not weekly and payment_date is None):
                st.error('Complete las fechas y confirme que coinciden con el formulario Fundatec.')
            else:
                values = dict(kind='fundatec_request', student=sid, authorization=aid, term=term,
                    start=start.isoformat(), end=end.isoformat(), reference=reference, actor=actor)
                if weekly:
                    values['weekly_hours'] = hours
                    if payment_date:
                        values['form_payment_date'] = payment_date.isoformat()
                else:
                    values.update(hours=hours, date=payment_date.isoformat())
                submit(store, data, [values])
    named_requests(data, store, submit, sid, aid=aid, term=term, key=key)


def open_student_section(section):
    st.session_state['section'] = 'Estudiantes'
    st.session_state['student_section'] = section


def profiles(data, store, submit):
    st.subheader('Perfil')
    st.caption('Consulte los datos personales. La cuenta y sus movimientos están en Saldos; los archivos se actualizan en Documentos.')
    include_archived = st.checkbox('Mostrar asistentes retirados', key='profiles_show_archived')
    sid = choose_student(data, 'profile_student', include_archived=include_archived)
    people = entities(data, 'student') if include_archived else active_students(data)
    if sid:
        person = people[sid]
        st.markdown('**Información del perfil**')
        for field, label in {'staff_id':'Código Staff', 'role':'Rol', 'gender':'Género', **PROFILE_FIELDS}.items():
            value = person.get(field, '')
            st.caption(label)
            if value:
                st.text(value)
            else:
                st.info(label + ' pendiente de completar.')
        st.link_button('Editar datos personales en Staff', 'https://deltalab-staff.streamlit.app/')
        complete, missing = personal_completeness(person)
        if complete:
            st.success('✅ Datos personales completos en Staff.')
        else:
            st.warning('Datos personales pendientes en Staff: ' + ', '.join(missing))
        st.button('Ver mis trabajos y pagos', on_click=open_student_section, args=('Saldos',))
        st.button('Actualizar mis documentos', on_click=open_student_section, args=('Documentos',))


def profile_exports(data):
    if not coordinator_authorized():
        st.info('Ingrese a Coordinación para exportar datos.')
        return
    st.subheader('Exportación de datos')
    include_archived = st.checkbox('Incluir asistentes retirados', key='export_show_archived')
    people = entities(data, 'student') if include_archived else active_students(data)
    with st.container():
        term = choose_term(data, 'profiles_term')
        rows = []
        for row_sid, person in people.items():
            personal_complete, personal_missing = personal_completeness(person)
            docs_complete, docs_missing = completeness(data, row_sid, None, term) if term else (False, ['Sin período seleccionado'])
            rows.append({'Estudiante': person['name'], 'Estado': 'Retirado' if person.get('archived') else 'Activo',
                'Datos personales (Staff)': '✅ Completos' if personal_complete else 'Falta: ' + ', '.join(personal_missing),
                'Documentos del semestre': '✅ Completos' if docs_complete else 'Falta: ' + ', '.join(docs_missing)})
        st.dataframe(rows, hide_index=True, width='stretch')
        selected = st.multiselect('Perfiles a incluir', list(people), default=list(people),
            format_func=lambda value: people[value]['name'], key='profile_export_students')
        st.download_button('Descargar CSV', profile_csv(people, selected), 'perfiles-fundatec.csv',
            'text/csv; charset=utf-8', disabled=not selected, on_click='ignore')


def link_staff_person(data, store, submit):
    if '_staff_directory' in data:
        used = {person.get('staff_id') for person in entities(data, 'student').values()}
        available = {code:person for code,person in data['_staff_directory'].items() if code not in used}
        with st.expander('Vincular una persona de Staff a Fundatec'):
            st.caption('La persona se crea y se modifica en Staff. Vincularla no autoriza pagos ni crea un nombramiento.')
            st.link_button('Abrir Staff', 'https://deltalab-staff.streamlit.app/')
            if available:
                code = st.selectbox('Persona de Staff', list(available), format_func=lambda code: available[code]['name'] + ' · ' + code)
                with st.form('link_staff_' + str(st.session_state.get('revision', 0))):
                    actor = st.text_input('Vinculado por')
                    if st.form_submit_button('Vincular a Fundatec', disabled=store is None):
                        submit(store, data, [dict(kind='student', staff_id=code, actor=actor)])


def documents_screen(data, store, submit):
    st.subheader('Documentos')
    st.caption('Cargue o actualice la matrícula y la identificación de la persona y el semestre seleccionados.')
    include_archived = st.checkbox('Mostrar asistentes retirados', key='documents_show_archived')
    sid = choose_student(data, 'documents_student', include_archived=include_archived)
    term = choose_term(data, 'documents_term')
    if not sid or not term:
        return
    p = entities(data, 'student')[sid]
    st.markdown('**Documentos de ' + p['name'] + '**')
    # Student uploads belong to the person and semester. They do not expose or
    # require selecting administrative approval metadata.
    aid = None
    complete, missing = personal_completeness(p)
    if complete:
        st.success('✅ Datos personales completos en Staff.')
    else:
        st.warning('Datos personales pendientes en Staff: ' + ', '.join(missing))
    docs_complete, docs_missing = completeness(data, sid, aid, term)
    if docs_complete:
        st.success('✅ Documentos completos para el semestre seleccionado.')
    else:
        st.warning('Documentos pendientes en Fundatec para el semestre seleccionado: ' + ', '.join(docs_missing))
    docs = documents(data, sid, aid, term)
    for kind, e in docs.items():
        st.write(('Informe de matrícula' if kind == 'enrollment' else 'Identificación') + ': ' + profile_document_name(data, sid, kind, e['file']))
    with st.form('upload_' + sid + (aid or 'pending') + term + '_' + str(st.session_state.get('revision', 0))):
        st.markdown('**Subir mis documentos**')
        st.caption('PDF, PNG o JPG; máximo 5 MB por archivo. Seleccione su perfil antes de enviarlos.')
        st.caption('Los archivos se renombran automáticamente con su código Staff y el tipo de documento (matricula o cedula).')
        enrollment = st.file_uploader('Informe de matrícula del semestre seleccionado', type=['pdf', 'png', 'jpg', 'jpeg'])
        identity_file = st.file_uploader('Copia de identificación para este expediente', type=['pdf', 'png', 'jpg', 'jpeg'])
        actor = st.text_input('Subido por')
        correct = st.checkbox('Confirmo que estos archivos corresponden al estudiante y semestre seleccionados.')
        if st.form_submit_button('Guardar documentos', disabled=store is None or p.get('archived', False), type='primary'):
            if not correct or not (enrollment or identity_file):
                st.error('Adjunte al menos un archivo y confirme el perfil y semestre.')
            else:
                try:
                    values, attachments = [], {}
                    for kind, upload in [('enrollment', enrollment), ('identity', identity_file)]:
                        if upload is None:
                            continue
                        raw = upload.getvalue()
                        meta = prepare_file(upload.name, raw)
                        meta['name'] = profile_document_name(data, sid, kind, meta)
                        values.append(dict(kind='document', student=sid, authorization=aid, term=term, doc_type=kind, file=meta, actor=actor))
                        attachments[meta['path']] = raw
                    submit(store, data, values, attachments)
                except ValueError as error:
                    st.error(str(error))


def authorizations_screen(data, store, submit):
    st.subheader('Acuerdos aprobados del Comité Técnico')
    student_management(data, store, submit)
    lead = st.number_input('Avisar renovación con estos días de anticipación', min_value=0, max_value=180, value=60)
    people = entities(data, 'student')
    rows = []
    revoked = {e['authorization'] for e in data['events'] if e['kind']=='revoke_authorization'}
    for aid, a in entities(data, 'authorization').items():
        days = (date.fromisoformat(a['end']) - today()).days
        status = 'Asistente retirado' if people[a['student']].get('archived') else ('Suspendido' if aid in revoked else ('Vencido' if days < 0 else ('Aún no inicia' if a['start'] > today().isoformat() else ('Renovar pronto' if days <= lead else 'Vigente'))))
        rows.append({'Estudiante': people[a['student']]['name'], 'Memorando': agreement_memo(a), 'Desde': a['start'], 'Hasta': a['end'],
                     'Tarifa': f"{a['currency']} {a['rate']}", 'Estado': status, 'Días hasta vencimiento': days})
    st.dataframe(rows, hide_index=True, width='stretch')
    if any(r['Estado'] in ('Renovar pronto', 'Vencido') for r in rows):
        st.warning('Hay nombramientos por renovar. Prepare una propuesta; la nueva vigencia se habilita al registrar el acuerdo aprobado.')
    with st.expander('Registrar nombramiento aprobado o renovación'):
        selected = st.multiselect('Estudiantes incluidos en el mismo acuerdo', list(active_students(data)), format_func=lambda id: people[id]['name'])
        with st.form('authorization_' + str(st.session_state.get('revision', 0))):
            memo = st.text_input('Referencia del acuerdo / memorando')
            a, b = st.columns(2)
            start = a.date_input('Inicio aprobado', value=None)
            end = b.date_input('Final aprobado', value=None)
            rate = a.text_input('Tarifa por hora aprobada', '3000')
            currency = 'CRC'
            b.caption('Moneda aprobada: colones (CRC)')
            project = st.text_input('Proyecto', '10002601 – DeltaLAB')
            file = st.file_uploader('Acuerdo aprobado en PDF', type=['pdf'])
            notes = st.text_area('Notas / diferencias del documento original')
            actor = st.text_input('Registrado por')
            approved = st.checkbox('Este documento contiene un nombramiento aprobado; no es una propuesta.')
            if st.form_submit_button('Registrar nombramiento', disabled=store is None, type='primary'):
                if not file or not selected or not start or not end:
                    st.error('Seleccione estudiantes y adjunte el acuerdo con ambas fechas.')
                else:
                    try:
                        raw = file.getvalue(); meta = prepare_file(file.name, raw)
                        submit(store, data, [dict(kind='authorization', student=sid, memo=memo, start=start.isoformat(), end=end.isoformat(),
                            rate=rate, currency=currency, project=project, file=meta, notes=notes, actor=actor, approved=approved) for sid in selected], {meta['path']: raw})
                    except ValueError as error:
                        st.error(str(error))
    with st.expander('Suspender un nombramiento'):
        options = {aid:a for aid,a in entities(data,'authorization').items() if aid not in revoked and a['student'] in active_students(data)}
        if options:
            selected = st.selectbox('Nombramiento', list(options), format_func=lambda id: people[options[id]['student']]['name']+' · '+agreement_memo(options[id]))
            with st.form('revoke_' + selected):
                notes = st.text_area('Motivo de suspensión')
                actor = st.text_input('Registrado por')
                confirm = st.checkbox('Confirmo la suspensión')
                if st.form_submit_button('Suspender', disabled=store is None):
                    if not confirm:
                        st.error('Confirme la suspensión antes de guardar.')
                    else:
                        submit(store, data, [dict(kind='revoke_authorization', student=options[selected]['student'], authorization=selected, notes=notes, actor=actor)])
    with st.expander('Registrar un nuevo año y semestre'):
        with st.form('term'):
            year = st.number_input('Año', min_value=2000, max_value=2100, value=today().year)
            semester = st.selectbox('Semestre', [1, 2])
            actor = st.text_input('Registrado por')
            if st.form_submit_button('Registrar período', disabled=store is None):
                submit(store, data, [dict(kind='term', code=f'{year}-{semester}', actor=actor)])
    st.link_button('Calendario oficial TEC', 'https://www.tec.ac.cr/semestre-verano')
    calendar = reference('assets/calendar-2026.json')
    st.dataframe(calendar['semesters'], hide_index=True, width='stretch')
    st.caption('Las fechas lectivas son referencia académica. La ventana de pago se controla con el nombramiento aprobado; el semestre del informe se selecciona expresamente.')


def templates_screen(data, store, submit):
    st.subheader('Machotes')
    selected = st.radio('Tipo de propuesta', ['Nombramiento de asistentes', 'Otro tipo de propuesta'], horizontal=True, key='proposal_type')
    if selected == 'Otro tipo de propuesta':
        custom_proposal_screen(data, store, submit)
    else:
        proposals_screen(data, store, submit)


def custom_proposal_screen(data, store, submit):
    st.caption('Use el mismo formato de propuesta para Comité Técnico con el contenido que necesite. Se genera un borrador sin firma.')
    with st.form('custom_proposal'):
        values = dict(kind='proposal', template='custom')
        values['title'] = st.text_input('Nombre de la propuesta')
        values['proposer'] = st.text_input('Proponente(s)')
        submitted = st.date_input('Fecha de envío a Comité Técnico', value=today())
        values['submitted'] = submitted.isoformat()
        values['session'] = st.text_input('Sesión prevista')
        values['grounds'] = st.text_area('Resultando que', height=140)
        values['considerations'] = st.text_area('Considerando que', height=140)
        values['agreement'] = st.text_area('Propuesta de acuerdo', height=140)
        values['actor'] = st.text_input('Preparado por')
        if st.form_submit_button('Preparar texto y PDF', type='primary'):
            try:
                st.session_state['proposal_preview_custom'] = validate_proposal(data, values)
            except ValueError as error:
                st.error(str(error))
    proposal_results(data, store, submit, 'proposal_preview_custom')


def proposals_screen(data, store, submit, *, template_kind='nomination'):
    renewal = template_kind == 'renewal'
    st.markdown('**Propuesta de ' + ('renovación' if renewal else 'nombramiento') + '**')
    source = template()
    st.caption('Machote basado en la propuesta aportada. Generar o guardar una propuesta no crea un nombramiento aprobado.')
    people = active_students(data)
    selected = st.multiselect('Estudiantes propuestos', list(people), format_func=lambda id: people[id]['name'])
    preview_key = 'proposal_preview_' + template_kind
    with st.form('proposal_' + template_kind):
        title = st.text_input('Nombre de la propuesta', ('Renovación del nombramiento' if renewal else 'Nombramiento') + ' de asistentes para el Laboratorio Delta')
        proposer = st.text_input('Proponente(s)', source['proposer'])
        a, b = st.columns(2)
        submitted = a.date_input('Fecha de envío a Comité Técnico', value=today())
        session = b.text_input('Sesión prevista')
        start = a.date_input('Inicio propuesto', value=None)
        end = b.date_input('Final propuesto', value=None)
        project = st.text_input('Proyecto', '10002601 – DeltaLAB')
        rate = a.text_input('Tarifa propuesta por hora', '3000')
        currency = 'CRC'
        b.caption('Moneda: colones (CRC)')
        duties = st.text_area('Funciones y necesidad de asistentes', source['duties'], height=150)
        actor = st.text_input('Preparado por')
        if st.form_submit_button('Preparar texto y PDF', type='primary'):
            try:
                p = validate_proposal(data, dict(kind='proposal', title=title, proposer=proposer, submitted=submitted.isoformat(),
                    session=session, start=start.isoformat() if start else '', end=end.isoformat() if end else '', project=project,
                    rate=rate, currency=currency, duties=duties, students=selected, actor=actor, template=template_kind))
                st.session_state[preview_key] = p
            except ValueError as error:
                st.error(str(error))
    proposal_results(data, store, submit, preview_key)


def proposal_results(data, store, submit, preview_key):
    if preview_key in st.session_state:
        p = st.session_state[preview_key]
        st.code(proposal_text(p), language=None)
        st.download_button('Descargar propuesta PDF sin firma', proposal_pdf(p), 'propuesta-asistentes.pdf', 'application/pdf')
        if st.button('Guardar propuesta', disabled=store is None):
            submit(store, data, [p])
    saved = list(entities(data, 'proposal').values())
    if saved:
        with st.expander('Propuestas guardadas'):
            chosen = st.selectbox('Propuesta', range(len(saved)), format_func=lambda i: saved[i]['submitted']+' · '+saved[i]['title'])
            st.code(proposal_text(saved[chosen]), language=None)
            st.download_button('Descargar PDF de la propuesta guardada', proposal_pdf(saved[chosen]), 'propuesta-guardada.pdf', 'application/pdf')


def request_screen(data, store, submit):
    st.subheader('Solicitud de pago')
    sid = choose_student(data, 'request_student', label='Beneficiario (estudiante)')
    if not sid:
        return
    p = entities(data, 'student')[sid]
    request_copy_field('Cédula', p.get('identity', ''))
    st.caption('La cuenta a depositar y la moneda se completan en Fundatec.')
    options = appointments(data, sid)
    if not options:
        st.warning('No hay acuerdo aprobado para esta persona.')
        return
    with st.expander('Nombramiento y expediente'):
        aid = st.selectbox('Acuerdo correspondiente', list(reversed(options)), format_func=lambda id: agreement_memo(options[id]))
        a = options[aid]
        term = choose_term(data, 'request_term')
        complete, missing = completeness(data, sid, aid, term)
        if complete:
            st.success('✅ Documentos completos para el nombramiento y semestre seleccionados.')
        else:
            st.warning('Documentos pendientes: ' + ', '.join(missing))
    if term:
        fundatec_form(data, store, submit, sid, aid, term, key='request_fundatec_' + sid + '_' + aid + '_' + term)
    with st.expander('Documentos y datos adicionales'):
        request_documents(data, store, sid, aid, term)
        for label, value in [('Teléfono', p.get('phone', '')), ('Correo', p.get('email', '')),
                             ('Banco', p.get('bank', '')), ('Cuenta', p.get('iban', ''))]:
            request_copy_field(label, value)
    st.caption('Los pagos de Fundatec cubren horas de asistencia. Los reintegros y adelantos personales se registran en Movimientos.')
