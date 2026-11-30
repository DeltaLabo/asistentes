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
