"""Append-only corrections; original progress and actual payments stay intact."""
from datetime import date
from decimal import Decimal

from funda.ledger import balances, digest, entities, money, number, today


def effective_events(data):
    from funda.record_reassignments import project_records
    data = project_records(data)
    works = entities(data, 'work')
    return [works[e['id']] if e['kind'] == 'work' else e for e in data['events']]


def validate_correction(data, payload):
    from funda.account_reconciliation import account_version
    from funda.settlements import work_totals

    current = entities(data, 'work').get(payload.get('work'))
    if not current or not current.get('quote'):
        raise ValueError('Seleccione un avance de un trabajo asignado.')
    if payload.get('student') != current['student']:
        raise ValueError('El avance debe corresponder al estudiante seleccionado.')
    if (payload.get('expected_hash') != digest(current)
            or payload.get('account_hash') != account_version(data, current['student'])):
        raise ValueError('El avance o la cuenta cambió. Actualice antes de corregirlo.')
    original_index = next(i for i, e in enumerate(data['events']) if e['id'] == current['id'])
    if any(e['kind'] == 'account_cut' and e['student'] == current['student']
           and e['currency'] == current['currency'] for e in data['events'][original_index + 1:]):
        raise ValueError('Este avance pertenece a un corte anterior; requiere conciliación de Coordinación.')
    if not payload['notes']:
        raise ValueError('Indique el motivo de la corrección.')
    day = date.fromisoformat(payload.get('date', ''))
    if day > today():
        raise ValueError('La fecha del avance no puede estar en el futuro.')
    if day.isoformat() != current['date']:
        from funda.eligibility import eligibility
        _, reason = eligibility(data, current['student'], day.isoformat(), current['currency'],
                                current['rate'], require_documents=False)
        if reason:
            raise ValueError(reason)
    hours = number(payload.get('hours'), allow_zero=True)
    fields = dict(date=day.isoformat(), hours=str(hours),
                  quantity=str(hours / number(current.get('hours_per_unit', '1'))),
                  amount=money(hours * Decimal(current['rate']), allow_zero=True))
    if all(current.get(k) == v for k, v in fields.items()):
        raise ValueError('No hay cambios en el avance.')
    delta = Decimal(fields['amount']) - Decimal(current['amount'])
    if (balances(data, current['student'], current['currency'])['work'] + delta < 0
            or work_totals(data, current['student'], current['currency'], current['quote'])[2] + delta < 0):
        raise ValueError('La corrección dejaría pagos por encima del trabajo realizado. Concilie los pagos en Coordinación.')
    quote = entities(data, 'quote').get(current['quote'])
    from funda.work_control import assignment_progress
    total = assignment_progress(data, quote)['hours'] - Decimal(current['hours']) + hours
    if total > Decimal(quote['hours']):
        raise ValueError('Las horas realizadas superan las horas acordadas.')
    return dict(kind='work_revision', work=current['id'], student=current['student'],
                currency=current['currency'], quote=current['quote'], fields=fields,
                expected_hash=payload['expected_hash'], account_hash=payload['account_hash'],
                actor=payload['actor'], notes=payload['notes'])
