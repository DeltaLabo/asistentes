"""Estudiantes y coordinación de asistencias FUNDATEC."""
from decimal import Decimal
from uuid import uuid4

import streamlit as st

from funda.config import authenticated, setting, coordinator_login, require_write_access
from funda.ledger import KINDS, append_batch, balances, entities, today, active_students
from funda.store import Store, StoreError, local_read
from funda.references import load_references
from funda.staff import attach_staff
from funda.admin_screens import profiles, documents_screen, templates_screen, request_screen, choose_term, choose_student, authorizations_screen, link_staff_person, profile_exports
from funda.student_summary import student_summary
from funda.payment_rules import committed_hours
from funda.settlements import received, request_remaining, plan_remaining, purchase_label, work_totals
from funda.assigned_work_ui import edit_assigned_work, record_progress, work_table, correct_progress
from funda.account_reconciliation import current_period




def persist(store):
    pending = st.session_state['pending']
    try:
        require_write_access(pending['payloads'])
    except ValueError as error:
        st.error(str(error))
        return
    try:
        if pending.get('attachments'):
            store.save(pending['payloads'], pending['operation'], attachments=pending['attachments'])
        else:
            store.save(pending['payloads'], pending['operation'])
    except ValueError as error:
        st.session_state.pop('pending')
        st.error(str(error))
        return
    except StoreError as error:
        st.error(str(error))
        return
    st.session_state.pop('pending')
    st.session_state.pop('snapshot', None)
    st.session_state['notice'] = 'Registro guardado.'
    st.session_state['revision'] = st.session_state.get('revision', 0) + 1
    st.rerun()


def submit(store, data, values, attachments=None):
    try:
        require_write_access(values)
        if 'pending' in st.session_state:
            raise ValueError('Confirme primero el registro pendiente para conservar el mismo intento.')
        operation = uuid4().hex
        append_batch(data, values, operation)
    except ValueError as error:
        st.error(str(error))
        return
    st.session_state['pending'] = dict(operation=operation, payloads=values, attachments=attachments or {})
    persist(store)


def student_selector(data, key):
    students = active_students(data)
    if not students:
        st.info('Agregue la persona en Staff y vincúlela desde Perfiles o recupere uno retirado en sus herramientas de coordinación.')
        return None
    return choose_student(data, key)



def quote_screen(data, store):
    st.subheader('Trabajos asignados')
    student = student_selector(data, 'quote_student')
    if not student:
        return
    work_table(data, student)
    action = st.radio('Acción del trabajo asignado', ['Registrar', 'Editar', 'Corregir avance'],
                      horizontal=True, key='assignment_action')
    if action == 'Corregir avance':
        correct_progress(data, store, student, submit)
        return
    if action == 'Editar':
        edit_assigned_work(data, store, student, submit)
        return
    with st.form('quote_' + str(st.session_state.get('revision', 0))):
        a, b = st.columns(2)
        description = st.text_input('Trabajo negociado')
        context = st.text_input('Proyecto, actividad o contexto (opcional)')
        code = st.text_input('Referencia de proyecto o cotización (opcional)')
        quantity = a.text_input('Cantidad acordada (por ejemplo, 2 o 4 cajas)', '1')
        unit = b.text_input('Unidad de trabajo', 'horas')
        hours_per_unit = a.text_input('Horas acordadas por unidad', '1')
        rate = b.text_input('Tarifa por hora', '3000')
        currency = 'CRC'
        a.caption('Moneda: colones (CRC)')
        day = b.date_input('Fecha del acuerdo', value=today())
        actor = st.text_input('Registrado por')
        if st.form_submit_button('Registrar trabajo asignado', disabled=store is None, type='primary'):
            submit(store, data, [dict(kind='quote', student=student, currency=currency, code=code,
                context=context, description=description, quantity=quantity, unit=unit, hours_per_unit=hours_per_unit,
                rate=rate, date=day.isoformat(), actor=actor)])


def movements_screen(data, store, record=None, *, student_mode=False, student=None):
    record = record or submit
    st.subheader('Registrar movimiento')
    student = student or student_selector(data, 'movement_student')
    if not student:
        return
    currency = 'CRC'
    st.caption('Montos en colones (CRC).')
    b = balances(data, student, currency)
    st.write(f"Trabajo pendiente: {b['work']:,.2f} · Reintegros: {b['expenses']:,.2f} · Préstamos: {b['loans']:,.2f} {currency}")
    with st.expander('Compras y reintegros'):
        st.caption('Registre las compras que pagó con su dinero y los reintegros que recibió. Puede registrar reintegros parciales; el saldo pendiente se conserva.' if student_mode else 'Registre cualquier compra pagada por el estudiante: corte láser en LAIMI, tornillos, materiales u otros gastos. Use Compra pagada por estudiante. Los reintegros se registran por separado y pueden ser parciales.')
        st.metric('Compras pendientes de reintegro', f"{currency} {b['expenses']:,.2f}")
        purchases = [e for e in data['events'] if e['kind'] in ('expense', 'pay_expense')
                     and e['student'] == student and e['currency'] == currency]
        if purchases:
            st.dataframe([{'Fecha':e.get('date',''), 'Concepto':e.get('description',''),
                           'Laboratorio / proveedor':purchase_label(e) if e['kind']=='expense' else 'Reintegro personal',
                           'Compra':float(e['amount']) if e['kind']=='expense' else 0,
                           'Reintegro':float(e['amount']) if e['kind']=='pay_expense' else 0}
                          for e in purchases], hide_index=True, width='stretch')
        else:
            st.caption('No hay compras ni reintegros registrados para este estudiante y moneda.')
    choices = ['expense', 'pay_expense', 'fundatec_receipt', 'personal_work_payment', 'repayment'] if student_mode else ['fundatec_receipt', 'personal_work_payment', 'loan', 'repayment', 'pay_expense', 'expense']
    kind = st.selectbox('Tipo', choices, format_func=KINDS.get)
    help_text = {
        'personal_work_payment': 'Registre el monto que usted entregó personalmente por trabajo ya realizado. Puede ser un abono parcial; el saldo restante se conserva. Los depósitos de Fundatec se registran por separado.',
        'work': 'Genera un saldo por pagar por horas efectivamente realizadas.',
        'expense': 'El estudiante pagó con su dinero una compra que usted debe reintegrarle, como corte láser, tornillos o materiales. El proveedor es opcional.',
        'pay_work': 'Dinero entregado al estudiante para cancelar trabajo pendiente.',
        'pay_expense': 'Dinero que usted devuelve personalmente al estudiante por gastos que pagó. No es una solicitud de Fundatec.',
        'loan': 'Dinero que usted entrega y el estudiante debe devolver. No cuenta como pago de trabajo.',
        'repayment': 'Dinero que el estudiante le devuelve para cancelar un préstamo.',
        'fundatec_receipt': 'Registre la fecha real en que recibió el dinero de Fundatec. Seleccione el nombramiento que le pagaron; no cancela préstamos ni reintegros personales.',
    }
    if student_mode:
        help_text.update(personal_work_payment='Registre el pago personal que recibió por trabajo ya realizado.',
            expense='Registre una compra que ya pagó con su dinero: corte láser en LAIMI, tornillos, materiales u otros gastos. El proveedor es opcional; el monto quedará pendiente de reintegro.',
            pay_expense='Registre el reintegro que recibió por una compra que había pagado.',
            repayment='Registre el dinero que devolvió para cancelar un adelanto.',
            fundatec_receipt='Seleccione el pago pendiente y registre únicamente el depósito que ya recibió.')
    st.info(help_text[kind])
    selected_payment = None
    selected_plan = None
    source = None
    term = None
    if kind == 'fundatec_receipt':
        requests = {rid: e for rid, e in entities(data, 'fundatec_request').items()
                    if e['student'] == student and e['currency'] == currency and request_remaining(data, e) > 0}
        plans = {pid: e for pid, e in entities(data, 'installment').items()
                 if e['student'] == student and e['currency'] == currency and plan_remaining(data, e) > 0}
        options = ['request:' + rid for rid in requests] + ['plan:' + pid for pid in plans] + ([] if student_mode else ['direct'])
        if not options:
            st.info('No hay pagos FUNDATEC pendientes de confirmar para esta persona. Puede seleccionar otro tipo de movimiento recibido.')
            return
        def payment_label(value):
            if value == 'direct':
                return 'Otras horas de trabajo registradas, sin solicitud asociada'
            prefix, identifier = value.split(':', 1)
            entry = requests[identifier] if prefix == 'request' else plans[identifier]
            period = f"{entry['start']} a {entry['end']}" if prefix == 'request' else entry['date']
            remaining = request_remaining(data, entry) if prefix == 'request' else plan_remaining(data, entry)
            return f"{period} · pendiente {entry['currency']} {remaining}" if student_mode else f"{period} · {entry['hours']} h · pendiente {entry['currency']} {remaining}"
        source = st.selectbox('Pago de Fundatec que recibí', options, format_func=payment_label, key='movement_payment')
        if source.startswith('request:'):
            selected_payment = requests[source.split(':', 1)[1]]
            if student_mode:
                st.metric('Saldo pendiente de este pago', f"{currency} {request_remaining(data, selected_payment)}")
            elif current_period(data, student, currency)['cut']:
                st.metric('Saldo pendiente actual', f"{currency} {request_remaining(data, selected_payment)}")
                with st.expander('Datos originales de la solicitud (incluye historial anterior al corte)'):
                    st.write(f"Nombrado original: {selected_payment['amount']} · Recibido acumulado: {received(data, selected_payment['id'])} {currency}")
            else:
                st.metric('Monto nombrado', f"{currency} {selected_payment['amount']}")
                st.caption(f"Recibido: {received(data, selected_payment['id'])} · Pendiente: {request_remaining(data, selected_payment)} {currency}")
        elif source.startswith('plan:'):
            selected_plan = plans[source.split(':', 1)[1]]
            st.metric('Saldo pendiente de la cuota', f"{currency} {plan_remaining(data, selected_plan)}")
        else:
            term = choose_term(data, 'movement_term')
    if source == 'direct':
        st.caption(f"Horas pagadas/programadas esta semana: {committed_hours(data, student, today().isoformat())} / 20")
    quotes = {id: e for id, e in entities(data, 'quote').items() if e['student'] == student and e['currency'] == currency}
    with st.form(f'movement_{kind}_{student}_{currency}_{source}_{st.session_state.get("revision", 0)}'):
        day = st.date_input('Fecha', value=None if kind == 'fundatec_receipt' else today(), max_value=today() if kind == 'fundatec_receipt' or student_mode else None)
        description = st.text_input('Descripción', 'Pago recibido de Fundatec' if kind == 'fundatec_receipt' else '')
        values = dict(kind=kind, student=student, currency=currency, date=day.isoformat() if day else '',
                      description=description, quote='', term=term)
        if kind in ('personal_work_payment', 'work') or selected_payment or selected_plan or source == 'direct':
            options = ['', *quotes]
            due = [key for key in quotes if work_totals(data, student, currency, key)[2] > 0] if kind == 'personal_work_payment' else []
            default = options.index(due[0]) if len(due) == 1 else 0
            values['quote'] = st.selectbox('Trabajo asignado relacionado (opcional)', options, index=default,
                format_func=lambda key: quotes[key]['description'] if key else 'Sin asignación relacionada')
        if kind == 'work':
            a, b, c = st.columns(3)
            values['quantity'] = a.text_input('Cantidad de unidades', '1')
            values['hours_per_unit'] = b.text_input('Horas por unidad', '1')
            values['rate'] = c.text_input('Tarifa por hora', '3000')
            st.caption('Total = cantidad × horas por unidad × tarifa. Para horas directas use cantidad = 1.')
        elif selected_payment:
            values['request'] = selected_payment['id']
            values['received_amount'] = st.text_input('Monto recibido de Fundatec', str(request_remaining(data, selected_payment)))
            st.caption('Ingrese solo este depósito. Puede ser menor que el saldo pendiente; la solicitud seguirá abierta por la diferencia.')
            if quotes:
                values['work_applied'] = st.text_input('Monto de este depósito aplicado al trabajo seleccionado (opcional)',
                    help='Si recibió ₡90.000 y ₡60.000 pagan este trabajo, escriba 60000. Si todo paga este trabajo, escriba 90000. Déjelo vacío si aún no va a asignarlo a un trabajo. No registra otro pago ni cancela reintegros de compras.')
                st.caption('Este monto reduce lo pendiente de ese trabajo usando el mismo depósito; no es un pago adicional. Seleccione el trabajo al que corresponde.')
        elif selected_plan:
            amount = st.text_input('Monto recibido de Fundatec', str(plan_remaining(data, selected_plan)))
            values.update(kind='payout', installment=selected_plan['id'], term=selected_plan.get('term'),
                rate=selected_plan['rate'], work_amount=amount, expense_amount='0')
            try:
                from funda.ledger import number
                values['hours'] = str(number(amount) / number(selected_plan['rate']))
            except ValueError:
                values['hours'] = ''
        elif kind == 'fundatec_receipt':
            values['kind'] = 'payout'
            a, b = st.columns(2)
            values['hours'] = a.text_input('Horas de asistencia a pagar', '20')
            values['rate'] = b.text_input('Tarifa por hora aprobada', '3000')
            values['expense_amount'] = '0'
            st.caption('El total se calcula como horas × tarifa. El pago debe estar dentro del nombramiento y tener ambos documentos del semestre.')
        else:
            values['amount'] = st.text_input('Monto', placeholder='Ejemplo: 30000.00')
        if kind == 'expense':
            values['vendor'] = st.text_input('Laboratorio / proveedor (opcional)', placeholder='Ejemplo: LAIMI, ferretería u otro proveedor')
        values['reference'] = st.text_input('Comprobante / referencia (opcional)')
        values['notes'] = st.text_area('Notas')
        values['actor'] = st.text_input('Registrado por')
        confirmed = st.checkbox('Confirmo que ya recibí este pago de Fundatec.' if student_mode else 'Confirmo que el estudiante ya recibió este pago de Fundatec.') if kind == 'fundatec_receipt' else True
        if st.form_submit_button('Guardar movimiento', disabled=store is None, type='primary'):
            if day is None or not confirmed:
                st.error('Indique la fecha real y confirme que el pago fue recibido.')
                return
            if values['kind'] == 'payout' and selected_plan is None:
                try:
                    from funda.ledger import money, number
                    values['work_amount'] = money(number(values['hours']) * number(values['rate']))
                except ValueError as error:
                    st.error(str(error))
                    return
            record(store, data, [values])



def student_screen(data, store):
    section = st.radio('Estudiantes', ['Saldos', 'Avances', 'Documentos', 'Perfil'], horizontal=True, key='student_section')
    if section == 'Perfil':
        profiles(data, store, submit)
    elif section == 'Documentos':
        documents_screen(data, store, submit)
    elif section == 'Avances':
        student = student_selector(data, 'progress_student')
        if student:
            work_table(data, student)
            action = st.radio('Avances de mi trabajo', ['Registrar avance', 'Corregir avance'], horizontal=True)
            if action == 'Registrar avance':
                record_progress(data, store, student, submit)
            else:
                correct_progress(data, store, student, submit)
    else:
        st.subheader('Saldos')
        student = choose_student(data, 'balance_student')
        if student:
            student_summary(data, student)
            student_movements(data, student)
            movements_screen(data, store, student_mode=True, student=student)


def student_movements(data, student):
    with st.expander('Historial de movimientos'):
        from funda.work_corrections import effective_events
        assignments = entities(data, 'quote')
        rows = [{'Fecha': event.get('date', ''), 'Movimiento': KINDS[event['kind']],
                 'Descripción': event.get('description', ''), 'Moneda': event['currency'],
                 'Monto': event['amount'], 'Trabajo': assignments.get(event.get('quote'), {}).get('description', ''),
                 'Aplicado al trabajo': event.get('work_applied', '')} for event in effective_events(data)
                if event.get('student') == student and event['kind'] in KINDS and event['kind'] != 'fundatec_request']
        if rows:
            st.dataframe(rows, hide_index=True, width='stretch')
        else:
            st.caption('No hay movimientos registrados para esta persona.')


def coordination_screen(data, store):
    st.subheader('Coordinación')
    if not coordinator_login():
        return
    section = st.radio('Gestión de Coordinación', ['Solicitud de pago', 'Trabajos asignados', 'Movimientos',
        'Nombramientos y personas', 'Machotes', 'Exportación'], horizontal=True, key='coordination_section')
    if section == 'Solicitud de pago':
        request_screen(data, store, submit)
    elif section == 'Trabajos asignados':
        quote_screen(data, store)
    elif section == 'Movimientos':
        movements_screen(data, store)
    elif section == 'Nombramientos y personas':
        authorizations_screen(data, store, submit)
        link_staff_person(data, store, submit)
    elif section == 'Machotes':
        templates_screen(data, store, submit)
    else:
        profile_exports(data)


def workspace():
    with st.sidebar:
        if not st.session_state.get('assistant_auth'):
            st.header('Autenticación FUNDA')
        allowed = authenticated()
    if not allowed:
        return

    token = setting('FUNDATEC_TOKEN')
    try:
        store = Store(token, setting('FUNDATEC_REPOSITORY', 'DeltaLabo/fundatec'),
                      setting('FUNDATEC_BRANCH', 'main')) if token else None
        if 'snapshot' not in st.session_state:
            st.session_state['snapshot'] = store.read()[0] if store else local_read()
        load_references(store)
    except StoreError as error:
        st.error(str(error))
        return
    if not store:
        st.warning('Vista local de solo lectura. Configure FUNDATEC_TOKEN para guardar.')
    if 'notice' in st.session_state:
        st.success(st.session_state.pop('notice'))
    if 'pending' in st.session_state:
        try:
            require_write_access(st.session_state['pending']['payloads'])
        except ValueError:
            st.info('Hay un cambio administrativo pendiente. Ingrese a Coordinación para confirmarlo.')
        else:
            st.warning('Hay un registro pendiente de confirmar. Reinténtelo antes de crear otro.')
            if st.button('Reintentar el mismo registro', disabled=store is None):
                persist(store)
            return
    if st.button('Actualizar datos'):
        for key in ('snapshot', 'funda_references', 'assignment_edit_context'):
            st.session_state.pop(key, None)
        st.rerun()
    try:
        data = attach_staff(st.session_state['snapshot'])
    except StoreError as error:
        st.error(str(error))
        return
    except (ValueError, OSError):
        st.error('No se pudo cargar el directorio compartido de Staff.')
        return

    screen = st.radio('Sección', ['Estudiantes', 'Coordinación'], horizontal=True, key='section')
    if screen == 'Estudiantes':
        student_screen(data, store)
    else:
        coordination_screen(data, store)
