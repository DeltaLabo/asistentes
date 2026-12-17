"""Append-only student accounts. Money uses decimal strings, never floats."""
import copy
import hashlib
import json
from datetime import date, datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from zoneinfo import ZoneInfo

KINDS = {
    'work': 'Trabajo realizado', 'expense': 'Compra pagada por estudiante',
    'personal_work_payment': 'Pago personal por trabajo (total o parcial)',
    'pay_work': 'Pago histórico de trabajo', 'pay_expense': 'Reintegro de compras',
    'loan': 'Adelanto personal entregado', 'repayment': 'Devolución de adelanto personal',
    'payout': 'Pago Fundatec de asistencia',
    'fundatec_request': 'Asistencia nombrada en Fundatec',
    'fundatec_receipt': 'Pago recibido de Fundatec',
}

ASSISTANCE_KINDS = {
    'student', 'student_profile', 'student_status', 'quote', 'quote_revision', 'account_cut',
    'installment', 'term', 'authorization', 'document', 'proposal', 'revoke_authorization',
    'work_opening', 'work_revision', *KINDS,
}

PROFILE_FIELDS = {
    'name': 'Nombre completo', 'identity': 'Cédula', 'email': 'Correo',
    'phone': 'Teléfono', 'iban': 'Cuenta IBAN', 'bank': 'Nombre del Banco',
    'reference': 'Carné',
}


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def today():
    return datetime.now(ZoneInfo('America/Costa_Rica')).date()


def number(value, allow_zero=False):
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise ValueError('Use números con punto decimal y sin separadores de miles.') from None
    if not result.is_finite() or result < 0 or (not allow_zero and result == 0) or result > Decimal('1000000000000'):
        raise ValueError('El valor debe ser positivo y finito (máximo 1 billón).')
    return result


def money(value, allow_zero=False):
    result = number(value, allow_zero).quantize(Decimal('.01'), rounding=ROUND_HALF_UP)
    if not allow_zero and result == 0:
        raise ValueError('El monto debe ser al menos 0.01.')
    return str(result)


def entities(data, kind):
    from funda.record_reassignments import project_records
    data = project_records(data)
    result = {e['id']: e for e in data['events'] if e['kind'] == kind}
    if kind == 'work':
        for event in data['events']:
            if event['kind'] == 'work_revision' and event['work'] in result:
                result[event['work']] = dict(result[event['work']], **event['fields'])
    if kind == 'quote':
        for event in data['events']:
            if event['kind'] == 'quote_revision' and event['quote'] in result:
                result[event['quote']] = dict(result[event['quote']], **event['fields'])
    if kind == 'student':
        for e in data['events']:
            if e['kind'] == 'student_profile' and e['student'] in result:
                result[e['student']] = dict(result[e['student']], **e['fields'])
            elif e['kind'] == 'student_status' and e['student'] in result:
                result[e['student']] = dict(result[e['student']], archived=e['archived'])
        if "_staff" in data:
            for sid in result:
                result[sid] = result[sid] | data["_staff"][sid] | {"id": sid}
    return result


def active_students(data):
    return {sid: person for sid, person in entities(data, 'student').items() if not person.get('archived', False)}


def balances(data, student, currency):
    from funda.work_corrections import effective_events
    totals = {key: Decimal(0) for key in KINDS}
    closed_work = Decimal(0)
    for event in effective_events(data):
        if event['kind'] == 'account_cut' and event['student'] == student and event['currency'] == currency:
            closed_work += Decimal(event['closed_work'])
        if event['kind'] in totals and event['student'] == student and event['currency'] == currency:
            if event['kind'] == 'payout':
                totals['pay_work'] += Decimal(event['work_amount'])
                totals['pay_expense'] += Decimal(event['expense_amount'])
            else:
                totals[event['kind']] += Decimal(event['amount'])
                if event['kind'] == 'fundatec_receipt':
                    totals['pay_work'] += Decimal(event.get('work_applied', '0'))
    from funda.work_control import opening_rows
    for row in opening_rows(data, student, currency):
        if row['quote']:
            totals['work'] += Decimal(row['amount'])
            totals['pay_work'] += Decimal(row['paid'])
    totals['pay_work'] += totals['personal_work_payment']
    work = totals['work'] - totals['pay_work'] - closed_work
    expenses = totals['expense'] - totals['pay_expense']
    loans = totals['loan'] - totals['repayment']
    result = dict(work=work, expenses=expenses, loans=loans, net=work + expenses - loans,
                named=totals['fundatec_request'], named_paid=totals['fundatec_receipt'],
                named_pending=totals['fundatec_request'] - totals['fundatec_receipt'],
                paid_work=totals['pay_work'], paid_expenses=totals['pay_expense'])
    if closed_work:
        result['closed_work'] = closed_work
    return result


def validate(data, payload):
    p = copy.deepcopy(payload)
    kind = p.get('kind')
    if kind not in ASSISTANCE_KINDS:
        raise ValueError('Tipo de registro no reconocido.')
    p['actor'] = str(p.get('actor', '')).strip()
    if not p['actor']:
        raise ValueError('Indique quién registra el movimiento.')
    p['notes'] = str(p.get('notes', '')).strip()
    if kind == 'student' and '_staff_directory' in data:
        code = str(p.get('staff_id', ''))
        if code not in data['_staff_directory']:
            raise ValueError('Seleccione una persona del directorio de Staff.')
        if any(person.get('staff_id') == code for person in entities(data, 'student').values()):
            raise ValueError('Esta persona de Staff ya está vinculada a Fundatec.')
        return {key:p[key] for key in ('kind', 'staff_id', 'actor', 'notes') if key in p}
    if kind == 'student_profile' and '_staff' in data:
        raise ValueError('Los datos personales se modifican únicamente en Staff.')
    if kind == 'student':
        p['name'] = str(p.get('name', '')).strip()
        if not p['name']:
            raise ValueError('Indique el nombre del estudiante.')
        if any(e['name'].casefold() == p['name'].casefold() for e in entities(data, 'student').values()):
            raise ValueError('Ya existe un estudiante con ese nombre.')
        p['identity'] = str(p.get('identity', '')).strip()
        p['reference'] = str(p.get('reference', '')).strip()
        for field in ('email', 'phone', 'iban', 'bank'):
            if field in p:
                p[field] = str(p[field]).strip()
        if p['identity'] and any(e.get('identity') == p['identity'] for e in entities(data, 'student').values()):
            raise ValueError('Ya existe un estudiante con esa cédula.')
        return p
    if kind == 'student_status':
        current = entities(data, 'student').get(p.get('student'))
        if not current or p.get('expected_hash') != digest(current):
            raise ValueError('El perfil cambió. Actualice los datos antes de eliminarlo o recuperarlo.')
        if type(p.get('archived')) is not bool:
            raise ValueError('Indique si desea eliminar o recuperar al asistente.')
        if bool(current.get('archived', False)) == p['archived']:
            raise ValueError('El asistente ya tiene ese estado. Actualice los datos.')
        if not p['notes']:
            raise ValueError('Indique el motivo de la eliminación o recuperación.')
        return p
    if p.get('student') and entities(data, 'student').get(p['student'], {}).get('archived', False):
        raise ValueError('El asistente está retirado. Recupérelo en las herramientas de coordinación de Perfiles antes de registrar cambios.')
    if kind == 'quote_revision':
        from funda.assigned_work import validate_revision
        return validate_revision(data, p)
    if kind == 'work_revision':
        from funda.work_corrections import validate_correction
        return validate_correction(data, p)
    if kind == 'work_opening':
        from funda.work_control import validate_opening
        return validate_opening(data, p)
    if kind == 'account_cut':
        from funda.account_reconciliation import validate_cut
        return validate_cut(data, p)
    if kind in ('fundatec_request', 'fundatec_receipt'):
        from funda.fundatec_requests import validate_request
        return validate_request(data, p)
    if kind == 'student_profile':
        current = entities(data, 'student').get(p.get('student'))
        if not current or p.get('expected_hash') != digest(current):
            raise ValueError('El perfil cambió. Actualice los datos antes de editarlo.')
        if set(p.get('fields', {})) - PROFILE_FIELDS.keys():
            raise ValueError('Campos de perfil no reconocidos.')
        p['fields'] = {k: str(v).strip() for k, v in p['fields'].items()}
        if 'name' in p['fields']:
            if not p['fields']['name']:
                raise ValueError('Indique el nombre del estudiante.')
            if any(e['name'].casefold() == p['fields']['name'].casefold()
                   for sid, e in entities(data, 'student').items() if sid != p['student']):
                raise ValueError('Ya existe un estudiante con ese nombre.')
        if p['fields'].get('identity') and any(e.get('identity') == p['fields']['identity'] for id,e in entities(data,'student').items() if id != p['student']):
            raise ValueError('Ya existe un estudiante con esa cédula.')
        return p
    from funda.eligibility import validate_admin, eligibility
    admin = validate_admin(data, p)
    if admin is not None:
        return admin
    if p.get('currency') not in ('CRC', 'USD'):
        raise ValueError('Seleccione CRC o USD.')
    if p.get('student') not in entities(data, 'student'):
        raise ValueError('Seleccione un estudiante registrado.')
    if p.get('date'):
        date.fromisoformat(p['date'])
    elif not p.get('source'):
        raise ValueError('Indique la fecha.')
    if kind == 'quote':
        for field in ('code', 'client', 'description'):
            p[field] = str(p.get(field, '')).strip()
        p['context'] = str(p.get('context', '')).strip()
        if not p['description']:
            raise ValueError('Describa el trabajo negociado con el estudiante.')
        if p['code'] and any(e.get('code', '').casefold() == p['code'].casefold() and e['student'] == p['student']
                            and e['description'].casefold() == p['description'].casefold() and e.get('date') == p.get('date')
                            for e in entities(data, 'quote').values()):
            raise ValueError('Ya existe esta asignación de trabajo, referencia y fecha para el estudiante.')
        if 'quantity' in p:
            p['quantity'] = str(number(p['quantity']))
            p['hours_per_unit'] = str(number(p.get('hours_per_unit', '0')))
            p['unit'] = str(p.get('unit', '')).strip()
            if not p['unit']:
                raise ValueError('Indique la unidad del trabajo acordado, por ejemplo cajas.')
            p['hours'] = str(Decimal(p['quantity']) * Decimal(p['hours_per_unit']))
        else:
            p['hours'] = str(number(p['hours']))
        p['rate'] = money(p['rate'])
        p['amount'] = money(Decimal(p['hours']) * Decimal(p['rate']))
        return p
    p['description'] = str(p.get('description', '')).strip()
    if not p['description']:
        raise ValueError('Describa el movimiento.')
    if kind in ('payout', 'installment'):
        p['work_amount'] = money(p.get('work_amount', '0'), allow_zero=True)
        p['expense_amount'] = money(p.get('expense_amount', '0'), allow_zero=True)
        p['amount'] = money(Decimal(p['work_amount']) + Decimal(p['expense_amount']))
    elif kind == 'work':
        if p.get('agreement_hash'):
            quote = entities(data, 'quote').get(p.get('quote'))
            if not quote or digest(quote) != p['agreement_hash']:
                raise ValueError('Las condiciones del trabajo cambiaron. Actualice la asignación antes de registrar el avance.')
            if date.fromisoformat(p['date']) > today():
                raise ValueError('La fecha del avance no puede estar en el futuro.')
            p['unit'] = quote.get('unit', 'horas')
            p['hours_per_unit'] = quote.get('hours_per_unit', '1')
            p['rate'] = quote['rate']
        p['hours_per_unit'] = str(number(p['hours_per_unit']))
        if p.get('agreement_hash') and 'hours' in p:
            p['hours'] = str(number(p['hours']))
            p['quantity'] = str(Decimal(p['hours']) / Decimal(p['hours_per_unit']))
        else:
            p['quantity'] = str(number(p['quantity']))
            p['hours'] = str(Decimal(p['quantity']) * Decimal(p['hours_per_unit']))
        if p.get('agreement_hash'):
            from funda.work_control import assignment_progress
            if Decimal(p['hours']) > assignment_progress(data, quote)['available']:
                raise ValueError('Las horas del avance superan las horas acordadas pendientes.')
        p['rate'] = money(p['rate'])
        p['amount'] = money(Decimal(p['hours']) * Decimal(p['rate']))
    else:
        p['amount'] = money(p['amount'])
    if kind in ('payout', 'installment'):
        from funda.payment_rules import validate_project_payment
        p = validate_project_payment(data, p)
    if kind == 'pay_work':
        if not p.get('date') and p.get('source') and p.get('historical'):
            p['eligibility'] = 'historical_unverified'
        else:
            authorization, reason = eligibility(data, p['student'], p['date'], p['currency'], term=p.get('term'))
            if reason:
                raise ValueError(reason)
            p['authorization'] = authorization
    if kind == 'work' and not (p.get('historical') and p.get('source') and not p.get('date')):
        authorization, reason = eligibility(data, p['student'], p['date'], p['currency'], p['rate'], require_documents=False)
        if reason:
            raise ValueError(reason)
        p['authorization'] = authorization
    if p.get('quote'):
        quote = entities(data, 'quote').get(p['quote'])
        if not quote or (quote['student'], quote['currency']) != (p['student'], p['currency']):
            raise ValueError('El trabajo asignado debe corresponder al estudiante y la moneda.')
    b = balances(data, p['student'], p['currency'])
    if kind == 'payout':
        if Decimal(p['work_amount']) > b['work'] or Decimal(p['expense_amount']) > b['expenses']:
            raise ValueError('La distribución del pago supera el trabajo o reintegro pendiente.')
        if p.get('installment'):
            planned = entities(data, 'installment').get(p['installment'])
            from funda.settlements import plan_remaining
            if not planned or any(planned.get(k) != p.get(k) for k in ('student', 'currency', 'rate')) or Decimal(p['expense_amount']):
                raise ValueError('El pago no coincide con la cuota programada.')
            remaining = plan_remaining(data, planned)
            if remaining <= 0:
                raise ValueError('Esta cuota ya fue pagada.')
            if Decimal(p['amount']) > remaining:
                raise ValueError('El abono supera el saldo pendiente de la cuota.')
            if any(e['kind'] == 'payout' and e.get('installment') == p['installment']
                   and all(e.get(k, '') == p.get(k, '') for k in ('date', 'amount', 'reference')) for e in data['events']):
                raise ValueError('Este abono ya está registrado. Use una referencia distinta para otro depósito.')
    for event_kind, bucket in [('pay_work', 'work'), ('personal_work_payment', 'work'), ('pay_expense', 'expenses'), ('repayment', 'loans')]:
        if kind == event_kind and Decimal(p['amount']) > b[bucket]:
            raise ValueError('El pago supera el saldo pendiente de esta categoría. Registre un préstamo o adelanto por separado.')
    if kind == 'personal_work_payment' and p.get('quote'):
        from funda.settlements import work_totals
        if Decimal(p['amount']) > work_totals(data, p['student'], p['currency'], p['quote'])[2]:
            raise ValueError('El abono supera el trabajo realizado pendiente de esta asignación.')
    return p


def append_batch(data, payloads, operation_id):
    """One atomic operation; replay of the same ID cannot duplicate its entries."""
    from funda.record_reassignments import project_records
    data = project_records(data)
    old = [e for e in data['events'] if e.get('operation') == operation_id]
    fingerprint = digest(payloads)
    if old:
        if any(e.get('fingerprint') != fingerprint for e in old):
            raise ValueError('Este intento ya guardó información diferente.')
        return data
    updated = copy.deepcopy(data)
    for index, payload in enumerate(payloads):
        if payload.get('source') and any(e.get('source') == payload['source'] for e in updated['events']):
            raise ValueError('Este registro de origen ya fue importado.')
        p = validate(updated, payload)
        p.update(id=f'{operation_id}-{index}', operation=operation_id, fingerprint=fingerprint,
                 recorded_at=datetime.now(ZoneInfo('America/Costa_Rica')).isoformat())
        updated['events'].append(p)
        if p['kind'] == 'student' and '_staff_directory' in updated:
            updated['_staff'][p['id']] = updated['_staff_directory'][p['staff_id']]
    return updated
