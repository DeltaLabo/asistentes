"""Explicit personal-account cuts and nominal work/funding comparisons."""

from datetime import date
from decimal import Decimal

from funda.ledger import balances, digest, entities, money, today


def account_version(data, student):
    return digest([event for event in data['events'] if event.get('student') == student
                   or (event['kind'] == 'student' and event['id'] == student)])


def validate_cut(data, payload):
    student = payload.get('student')
    if student not in entities(data, 'student') or payload.get('currency') not in ('CRC', 'USD'):
        raise ValueError('Seleccione una persona y moneda válidas para el corte.')
    if payload.get('expected_hash') != account_version(data, student):
        raise ValueError('La cuenta cambió. Revise los saldos antes de aplicar el corte.')
    if not payload['notes']:
        raise ValueError('Indique el motivo del corte y la confirmación de los saldos.')
    if date.fromisoformat(payload.get('date', '')) > today():
        raise ValueError('El corte no puede tener una fecha futura.')
    current = balances(data, student, payload['currency'])
    if current['work'] < 0:
        raise ValueError('Revise el saldo negativo antes de cerrar la cuenta.')
    historical = money(payload.get('historical_received', '0'), allow_zero=True)
    if Decimal(historical) > current['named_paid']:
        raise ValueError('El monto histórico no puede superar los depósitos FUNDATEC registrados.')
    return dict(kind='account_cut', student=student, currency=payload['currency'], date=payload['date'],
                expected_hash=payload['expected_hash'], closed_work=money(current['work'], allow_zero=True),
                historical_received=historical, actor=payload['actor'], notes=payload['notes'])


def funding_comparison(data, student, currency):
    b = balances(data, student, currency)
    cuts = [event for event in data['events'] if event['kind'] == 'account_cut'
            and event['student'] == student and event['currency'] == currency]
    historical = Decimal(cuts[-1]['historical_received']) if cuts else Decimal(0)
    agreed = sum((Decimal(quote['amount']) for quote in entities(data, 'quote').values()
                  if quote['student'] == student and quote['currency'] == currency), Decimal(0))
    current_named = b['named'] - historical
    return dict(agreed=agreed, historical_received=historical, current_named=current_named,
                covered=min(agreed, current_named), deficit=max(Decimal(0), agreed-current_named),
                unmatched=max(Decimal(0), current_named-agreed))


def current_period(data, student, currency):
    """Exclude explicitly closed historical funding from current-screen totals."""
    b = balances(data, student, currency)
    cuts = [e for e in data['events'] if e['kind'] == 'account_cut'
            and e['student'] == student and e['currency'] == currency]
    cut = cuts[-1] if cuts else None
    historical = Decimal(cut['historical_received']) if cut else Decimal(0)
    return dict(cut=cut, named=b['named'] - historical,
                received=b['named_paid'] - historical, pending=b['named_pending'])
