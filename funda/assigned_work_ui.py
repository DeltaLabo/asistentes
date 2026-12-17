"""Editing agreed work while retaining its original identity and ledger links."""

from datetime import date
import copy

import streamlit as st

from funda.ledger import digest, entities


def edit_assigned_work(data, store, student, submit):
    choices = {key: quote for key, quote in entities(data, 'quote').items() if quote['student'] == student}
    if not choices:
        st.info('Este estudiante no tiene trabajos asignados para editar.')
        return
    if st.session_state.get('assignment_selected') not in choices:
        st.session_state.pop('assignment_selected', None)
    selected = st.selectbox('Trabajo asignado a editar', list(choices), key='assignment_selected',
        format_func=lambda key: f"{choices[key].get('code') or 'Sin referencia'} · {choices[key]['description']} · {choices[key].get('date', '')}")
    if st.button('Restablecer formulario'):
        st.session_state.pop('assignment_edit_context', None)
        st.rerun()
    context = (selected, st.session_state.get('revision', 0))
    if st.session_state.get('assignment_edit_context') != context:
        for key in list(st.session_state):
            if key.startswith('assignment_field_'):
                del st.session_state[key]
        original = copy.deepcopy(choices[selected])
        st.session_state['assignment_edit_context'] = context
        st.session_state['assignment_original'] = original
    original = st.session_state['assignment_original']
    defaults = dict(description=original['description'], context=original.get('context', ''),
        code=original.get('code', ''), client=original.get('client', ''),
        quantity=original.get('quantity', original['hours']), unit=original.get('unit', 'horas'),
        hours_per_unit=original.get('hours_per_unit', '1'), rate=original['rate'],
        date=date.fromisoformat(original['date']) if original.get('date') else None,
        actor='', notes='')
    # Streamlit removes hidden widget values when leaving this screen. Restore
    # them from the frozen original when returning, without silently rebasing.
    for field, value in defaults.items():
        st.session_state.setdefault('assignment_field_' + field, value)
    st.caption(f"Moneda: {original['currency']}. Se conservan el estudiante y los registros de trabajo realizado y pagos. La edición queda en el historial.")
    with st.form('edit_assigned_work'):
        fields = {}
        for field, label in (('description', 'Trabajo negociado'), ('context', 'Proyecto, actividad o contexto (opcional)'),
                             ('code', 'Referencia de proyecto o cotización (opcional)'), ('client', 'Cliente (opcional)'),
                             ('quantity', 'Cantidad acordada'), ('unit', 'Unidad de trabajo'),
                             ('hours_per_unit', 'Horas acordadas por unidad'), ('rate', 'Tarifa por hora')):
            fields[field] = st.text_input(label, key='assignment_field_' + field)
        day = st.date_input('Fecha del acuerdo', key='assignment_field_date')
        fields['date'] = day.isoformat() if day else ''
        actor = st.text_input('Registrado por', key='assignment_field_actor')
        reason = st.text_input('Motivo de la edición', key='assignment_field_notes')
        saved = st.form_submit_button('Guardar cambios del trabajo', disabled=store is None, type='primary')
    if saved:
        submit(store, data, [dict(kind='quote_revision', quote=selected, student=original['student'],
            expected_hash=digest(original), fields=fields, actor=actor, notes=reason)])

def work_table(data, student):
    from funda.work_control import assignment_progress, opening_rows

    rows = []
    for quote in entities(data, 'quote').values():
        if quote['student'] != student:
            continue
        progress = assignment_progress(data, quote)
        rows.append({
            'Trabajo': quote['description'], 'Moneda': quote['currency'],
            'Cantidad acordada': float(quote.get('quantity', quote['hours'])),
            'Unidad': quote.get('unit', 'horas'), 'Horas por unidad': float(quote.get('hours_per_unit', '1')),
            'Horas acordadas': float(quote['hours']), 'Horas realizadas': float(progress['hours']),
            'Tarifa por hora': float(quote['rate']),
            'Cantidad realizada': float(progress['quantity']) if progress['quantity'] is not None else None,
            'Monto acordado': float(quote['amount']), 'Monto realizado': float(progress['earned']),
            'Pagado': float(progress['paid']), 'Pendiente': float(progress['balance']),
            'Proyecto / actividad': quote.get('context') or quote.get('client', ''), 'Referencia': quote.get('code', ''),
        })
    if rows:
        st.dataframe(rows, hide_index=True, width='stretch', column_config={
            field: st.column_config.NumberColumn(format='localized')
            for field in ('Tarifa por hora', 'Monto acordado', 'Monto realizado', 'Pagado', 'Pendiente')
        })
        if any(row['Horas realizadas'] > row['Horas acordadas'] for row in rows):
            st.warning('Hay trabajo realizado por encima de las horas acordadas.')
    else:
        st.caption('Todavía no hay trabajos asignados para esta persona.')

    historical = [
        {'Trabajo': row['description'], 'Moneda': currency, 'Cantidad': float(row['quantity']),
         'Unidad': row['unit'], 'Horas por unidad': float(row['hours_per_unit']), 'Horas': float(row['hours']),
         'Tarifa por hora': float(row['rate']), 'Total': float(row['amount']), 'Pagado': float(row['paid']), 'Pendiente': 0}
        for currency in ('CRC', 'USD') for row in opening_rows(data, student, currency) if not row['quote']
    ]
    if historical:
        with st.expander('Trabajos ya cerrados en la hoja anterior'):
            st.dataframe(historical, hide_index=True, width='stretch')


def record_progress(data, store, student, submit):
    from funda.ledger import today
    from funda.work_control import assignment_progress

    choices = {key: quote for key, quote in entities(data, 'quote').items() if quote['student'] == student}
    if not choices:
        st.info('Primero registre el trabajo asignado de esta persona.')
        return
    selected = st.selectbox('Trabajo realizado', list(choices), format_func=lambda key: choices[key]['description'])
    quote = choices[selected]
    progress = assignment_progress(data, quote)
    st.caption(f"Realizadas: {progress['hours']} h · Acordadas: {quote['hours']} h · Pendientes de realizar: {progress['available']} h.")
    st.info('Ingrese solo las horas nuevas de este avance, no el total acumulado. Las horas se usan directamente, sin multiplicarlas por unidades.')
    with st.form(f'work_progress_{selected}_{st.session_state.get("revision", 0)}'):
        day = st.date_input('Fecha del avance', value=today(), max_value=today())
        hours = st.text_input('Horas realizadas en este avance', help='Si realizó 72 horas, escriba 72.')
        actor = st.text_input('Registrado por')
        if st.form_submit_button('Guardar avance', disabled=store is None, type='primary'):
            submit(store, data, [dict(kind='work', student=student, currency=quote['currency'],
                date=day.isoformat(), description=quote['description'], quote=selected, hours=hours,
                agreement_hash=digest(quote), actor=actor)])


def correct_progress(data, store, student, submit):
    from funda.account_reconciliation import account_version
    from funda.ledger import today

    choices = {key: e for key, e in entities(data, 'work').items()
               if e['student'] == student and e.get('quote')}
    if not choices:
        st.info('No hay avances de trabajos asignados para corregir.')
        return
    selected = st.selectbox('Avance a corregir', list(choices),
        format_func=lambda key: f"{choices[key]['date']} · {choices[key]['description']} · {choices[key]['hours']} h · {key[-8:]}")
    current = choices[selected]
    st.caption('Cambie las horas de este avance, no el total acumulado. Use 0 para anular un avance erróneo. Se conserva el historial y no se modifican pagos recibidos ni la tarifa acordada.')
    with st.form(f'correct_progress_{selected}_{digest(current)}'):
        day = st.date_input('Fecha correcta del avance', value=date.fromisoformat(current['date']), max_value=today())
        hours = st.text_input('Horas correctas de este avance', value=current['hours'])
        reason = st.text_input('Motivo de la corrección')
        actor = st.text_input('Registrado por')
        if st.form_submit_button('Guardar corrección del avance', disabled=store is None, type='primary'):
            submit(store, data, [dict(kind='work_revision', work=selected, student=student,
                expected_hash=digest(current), account_hash=account_version(data, student),
                date=day.isoformat(), hours=hours, notes=reason, actor=actor)])
    revisions = [e for e in data['events'] if e['kind'] == 'work_revision' and e['work'] == selected]
    if revisions:
        with st.expander('Historial de correcciones de este avance'):
            original = next(e for e in data['events'] if e['id'] == selected)
            st.caption(f"Registro original: {original['hours']} horas el {original['date']}.")
            st.dataframe([{'Fecha de corrección': e['recorded_at'], 'Horas correctas': e['fields']['hours'],
                           'Motivo': e['notes'], 'Registrado por': e['actor']} for e in revisions],
                         hide_index=True, width='stretch')
