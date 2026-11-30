"""Opening balances and per-assignment progress for the FUNDA work register."""
from decimal import Decimal

from funda.ledger import entities, money, number
from funda.settlements import work_totals


def validate_opening(data, payload):
    from funda.account_reconciliation import account_version

    student, currency = payload.get('student'), payload.get('currency')
    if student not in entities(data, 'student') or currency not in ('CRC', 'USD'):
        raise ValueError('Seleccione un estudiante y una moneda para el saldo inicial.')
    if payload.get('expected_hash') != account_version(data, student):
        raise ValueError('La cuenta cambió. Revise el saldo inicial contra el historial actual.')
    if not payload.get('source') or not payload['notes']:
        raise ValueError('Indique la fuente y cómo se conciliaron los trabajos anteriores.')
    if any(e['kind'] == 'work_opening' and (e['student'], e['currency']) == (student, currency) for e in data['events']):
        raise ValueError('La cuenta ya tiene un saldo inicial de trabajo.')
    rows = payload.get('rows')
    if not isinstance(rows, list) or not rows:
        raise ValueError('Ingrese al menos un trabajo en el saldo inicial.')
    assignments = entities(data, 'quote')
    normalized = []
    seen = set()
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError('Indique los datos de cada trabajo del saldo inicial.')
        title = str(row.get('description', '')).strip()
        unit = str(row.get('unit', '')).strip()
        reference = str(row.get('reference', '')).strip()
        if not title or not unit or not reference or reference in seen:
            raise ValueError('Cada fila debe identificar el trabajo, su unidad y una referencia de origen única.')
        seen.add(reference)
        quantity = number(row.get('quantity'))
        hours_per_unit = number(row.get('hours_per_unit'))
        rate = money(row.get('rate'))
        hours = quantity * hours_per_unit
        amount = money(hours * Decimal(rate))
        paid = money(row.get('paid'), allow_zero=True)
        if Decimal(paid) > Decimal(amount):
            raise ValueError('El pago inicial supera el monto realizado.')
        quote = row.get('quote', '')
        if quote:
            agreement = assignments.get(quote)
            if (not agreement or (agreement['student'], agreement['currency']) != (student, currency)
                    or any(item['quote'] == quote for item in normalized)):
                raise ValueError('Vincule cada saldo inicial a un trabajo distinto de la misma cuenta.')
            if any(e.get('quote') == quote and e['kind'] in ('work', 'pay_work', 'personal_work_payment', 'payout')
                   for e in data['events']):
                raise ValueError('El trabajo vinculado ya tiene movimientos. Concilie antes de cargar el saldo inicial.')
            if (hours > Decimal(agreement['hours']) or Decimal(rate) != Decimal(agreement['rate'])
                    or ('hours_per_unit' in agreement and hours_per_unit != Decimal(agreement['hours_per_unit']))):
                raise ValueError('El saldo inicial supera las horas acordadas o difiere de la tarifa del trabajo.')
        elif paid != amount:
            raise ValueError('Vincule cada trabajo con saldo abierto a una asignación vigente.')
        normalized.append(dict(description=title, unit=unit, reference=reference, quote=quote, quantity=str(quantity),
                               hours_per_unit=str(hours_per_unit), hours=str(hours), rate=rate, amount=amount, paid=paid))
    return {**payload, 'rows': normalized}


def opening_rows(data, student, currency):
    return [row for event in data['events'] if event['kind'] == 'work_opening'
            and (event['student'], event['currency']) == (student, currency) for row in event['rows']]


def assignment_progress(data, quote):
    student, currency, identifier = quote['student'], quote['currency'], quote['id']
    opening = [row for row in opening_rows(data, student, currency) if row['quote'] == identifier]
    entries = opening + [e for e in data['events'] if e['kind'] == 'work' and e.get('quote') == identifier]
    hours = sum((Decimal(e['hours']) for e in entries), Decimal(0))
    agreed_hours = Decimal(quote['hours'])
    # Units from historic work may use direct hours or an older work rate.
    hours_per_unit = Decimal(quote.get('hours_per_unit', '1'))
    quantity = sum((Decimal(e['quantity']) for e in entries), Decimal(0)) if all(
        e.get('unit', quote.get('unit', 'horas')) == quote.get('unit', 'horas')
        and 'quantity' in e and Decimal(e.get('hours_per_unit', '1')) == hours_per_unit for e in entries) else None
    earned, paid, balance = work_totals(data, student, currency, identifier)
    return dict(hours=hours, available=agreed_hours - hours, quantity=quantity, earned=earned, paid=paid, balance=balance)
