"""Fundatec hour disbursements, separate from personal reimbursements/advances."""
from datetime import date, timedelta
from decimal import Decimal

MAX_WEEKLY_HOURS = Decimal('20')


def week(day):
    d = date.fromisoformat(day)
    return (d - timedelta(days=d.weekday())).isoformat()


def committed_hours(data, student, day, skip_installment=None, release_hours=None):
    from funda.settlements import plan_paid
    total = Decimal('0')
    for e in data['events']:
        if e['kind'] not in ('payout', 'installment', 'fundatec_request') or e['student'] != student or not e.get('date'):
            continue
        hours = Decimal(e.get('hours', '0'))
        if e['kind'] == 'installment':
            hours = max(Decimal(0), hours - plan_paid(data, e['id'], 'hours'))
            if e['id'] == skip_installment:
                hours = Decimal(0) if release_hours is None else max(Decimal(0), hours - Decimal(release_hours))
        if e['kind'] == 'fundatec_request' and e.get('weeks'):
            total += sum(Decimal(w['hours']) for w in e['weeks'] if w['week'] == week(day))
            continue
        if week(e['date']) == week(day):
            total += hours
    return total


def validate_project_payment(data, p):
    from funda.ledger import number, money
    from funda.eligibility import eligibility
    p['rate'] = money(p.get('rate', '0'))
    p['hours'] = str(number(p.get('hours', '0')))
    if Decimal(p.get('expense_amount', '0')):
        raise ValueError('Fundatec solo paga horas de asistencia. Registre los reintegros como movimientos personales.')
    expected = money(Decimal(p['hours']) * Decimal(p['rate']))
    if Decimal(expected) != Decimal(p['work_amount']):
        raise ValueError('El pago debe coincidir con las horas de asistencia por la tarifa aprobada.')
    authorization, reason = eligibility(data, p['student'], p['date'], p['currency'], p['rate'],
        require_documents=p['kind']=='payout', term=p.get('term'))
    if reason:
        raise ValueError(reason)
    p['authorization'] = authorization
    if committed_hours(data, p['student'], p['date'], p.get('installment'), p['hours']) + Decimal(p['hours']) > MAX_WEEKLY_HOURS:
        raise ValueError('Se supera el máximo de 20 horas pagadas/programadas en la semana de lunes a domingo.')
    return p
