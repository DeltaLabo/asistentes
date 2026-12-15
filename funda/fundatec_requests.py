"""Form appointments and reported receipts, separate from agreed/completed work."""
from datetime import date, timedelta
from decimal import Decimal


def weekly_allocations(start, end, hours):
    from funda.ledger import number
    first, last = date.fromisoformat(start), date.fromisoformat(end)
    if first > last:
        raise ValueError('La fecha inicial de la asistencia supera la fecha final.')
    hours = format(number(hours).normalize(), 'f')
    monday = first - timedelta(days=first.weekday())
    weeks = []
    while monday <= last:
        weeks.append(dict(week=monday.isoformat(), start=max(first, monday).isoformat(),
            end=min(last, monday + timedelta(days=6)).isoformat(), hours=hours))
        monday += timedelta(days=7)
    return weeks


def validate_request(data, p):
    from funda.eligibility import appointments, completeness, terms, events
    from funda.ledger import entities, money, number, today
    from funda.payment_rules import committed_hours, MAX_WEEKLY_HOURS

    if p.get('student') not in entities(data, 'student'):
        raise ValueError('Seleccione un estudiante registrado.')
    if p['kind'] == 'fundatec_receipt':
        request = entities(data, 'fundatec_request').get(p.get('request'))
        if not request or request['student'] != p['student']:
            raise ValueError('Seleccione un nombramiento Fundatec de esta persona.')
        from funda.settlements import request_remaining
        remaining = request_remaining(data, request)
        if remaining <= 0:
            raise ValueError('Este nombramiento ya fue reportado como pagado.')
        amount = money(p.get('received_amount', remaining))
        if Decimal(amount) > remaining:
            raise ValueError('El depósito supera el saldo pendiente de esta solicitud.')
        actual = date.fromisoformat(p.get('date') or '')
        if actual > today():
            raise ValueError('La fecha de recepción no puede estar en el futuro.')
        if actual < date.fromisoformat(request['start']):
            raise ValueError('La recepción no puede ser anterior al inicio de esta asistencia.')
        for field in ('authorization', 'term', 'currency', 'rate', 'hours', 'amount', 'start', 'end'):
            p[field] = request[field]
        for field in ('weekly_hours', 'weeks'):
            if field in request:
                p[field] = request[field]
        # Appointment hours remain a snapshot, not a new weekly allocation.
        p['request_amount'] = request['amount']
        p['amount'] = p['received_amount'] = amount
        reference = str(p.get('reference', '')).strip()
        if any(e['kind'] == 'fundatec_receipt' and e.get('request') == p['request']
               and e['date'] == p['date'] and Decimal(e['amount']) == Decimal(amount)
               and e.get('reference', '') == reference for e in data['events']):
            raise ValueError('Este depósito ya está registrado. Use una referencia distinta para otro depósito.')
        if p.get('work_applied'):
            applied = money(p['work_applied'])
            assignment = entities(data, 'quote').get(p.get('quote'))
            if not assignment or (assignment['student'], assignment['currency']) != (p['student'], p['currency']):
                raise ValueError('Seleccione un trabajo de esta persona y moneda para aplicar el depósito.')
            from funda.ledger import balances
            from funda.settlements import work_totals
            balance = work_totals(data, p['student'], p['currency'], assignment['id'])[2]
            if Decimal(applied) > min(Decimal(amount), balance, balances(data, p['student'], p['currency'])['work']):
                raise ValueError('El abono debe caber en el depósito y en el saldo pendiente del trabajo.')
            p['work_applied'] = applied
        else:
            p.pop('work_applied', None)
        p['description'] = 'Pago recibido de Fundatec: ' + request['description']
        p['reference'] = str(p.get('reference', '')).strip()
        return p

    authorization = appointments(data, p['student']).get(p.get('authorization'))
    if not authorization:
        raise ValueError('Seleccione un acuerdo aprobado y no suspendido para esta persona.')
    person = entities(data, 'student')[p['student']]
    original_identity = events(data, 'student')[p['student']].get('identity', '')
    from funda.staff import identity_key
    if identity_key(person.get('identity', '')) != identity_key(authorization.get('authorized_identity', original_identity)):
        raise ValueError('La cédula del perfil no coincide con el nombramiento aprobado.')
    weekly = 'weekly_hours' in p
    if weekly:
        p['date'] = p.get('start', '')
    for field in ('start', 'end', 'date'):
        if not p.get(field):
            raise ValueError('Indique las fechas de la asistencia en el formulario Fundatec.')
        date.fromisoformat(p[field])
        if not authorization['start'] <= p[field] <= authorization['end']:
            raise ValueError('Las fechas del formulario deben estar dentro del acuerdo aprobado.')
    if p['start'] > p['end']:
        raise ValueError('La fecha inicial de la asistencia supera la fecha final.')
    if p.get('term') not in terms(data) or any(int(p[field][:4]) != int(p['term'][:4]) for field in ('start', 'end', 'date')):
        raise ValueError('Seleccione el período del informe de matrícula correspondiente al año de la asistencia.')
    if p.get('form_payment_date'):
        form_date = date.fromisoformat(p['form_payment_date'])
        if not authorization['start'] <= form_date.isoformat() <= authorization['end']:
            raise ValueError('La fecha de pago del formulario debe estar dentro del acuerdo aprobado.')
        if form_date.year != int(p['term'][:4]):
            raise ValueError('La fecha de pago debe corresponder al año de la asistencia.')
    if not completeness(data, p['student'], p['authorization'], p['term'])[0]:
        raise ValueError('Complete el informe de matrícula y la identificación de este expediente antes de registrar la asistencia.')
    if weekly:
        p['weekly_hours'] = format(number(p['weekly_hours']).normalize(), 'f')
        p['weeks'] = weekly_allocations(p['start'], p['end'], p['weekly_hours'])
        p['hours'] = format(sum(Decimal(w['hours']) for w in p['weeks']), 'f')
    else:
        p.pop('weeks', None)
        p['hours'] = format(number(p.get('hours', '0')).normalize(), 'f')
    p['rate'] = authorization['rate']
    p['currency'] = authorization['currency']
    p['amount'] = money(Decimal(p['hours']) * Decimal(p['rate']))
    p['reference'] = str(p.get('reference', '')).strip()
    p['description'] = str(p.get('description', '')).strip() or f"Asistencia del {p['start']} al {p['end']}"
    same_fields = ('student', 'authorization', 'term', 'start', 'end', 'date', 'hours', 'reference')
    if any(all(e.get(key) == p.get(key) for key in same_fields) for e in entities(data, 'fundatec_request').values()):
        raise ValueError('Esta asistencia ya está registrada. Revise el historial o indique otra referencia de Fundatec.')
    allocation = p['weeks'] if weekly else [dict(week=p['date'], hours=p['hours'])]
    for entry in allocation:
        if committed_hours(data, p['student'], entry['week']) + Decimal(entry['hours']) > MAX_WEEKLY_HOURS:
            raise ValueError('Se supera el máximo de 20 horas nombradas/pagadas/programadas en una de las semanas de la asistencia.')
    return p
