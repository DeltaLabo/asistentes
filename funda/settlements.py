"""Exact outstanding amounts for partial work payments and Fundatec deposits."""
from decimal import Decimal


def received(data, request_id):
    return sum((Decimal(e['amount']) for e in data['events']
                if e['kind'] == 'fundatec_receipt' and e.get('request') == request_id), Decimal(0))


def request_remaining(data, request):
    return Decimal(request['amount']) - received(data, request['id'])


def plan_paid(data, plan_id, field='amount'):
    return sum((Decimal(e[field]) for e in data['events']
                if e['kind'] == 'payout' and e.get('installment') == plan_id), Decimal(0))


def plan_remaining(data, plan):
    return Decimal(plan['amount']) - plan_paid(data, plan['id'])


def work_totals(data, student, currency, quote=None):
    earned = paid = Decimal(0)
    for e in data['events']:
        if e.get('student') != student or e.get('currency') != currency or (quote is not None and e.get('quote', '') != quote):
            continue
        if e['kind'] == 'work':
            earned += Decimal(e['amount'])
        elif e['kind'] in ('pay_work', 'personal_work_payment'):
            paid += Decimal(e['amount'])
        elif e['kind'] == 'payout':
            paid += Decimal(e['work_amount'])
        elif e['kind'] == 'account_cut' and quote is None:
            earned -= Decimal(e['closed_work'])
    return earned, paid, earned - paid


def purchase_label(event):
    vendor = event.get('vendor', '')
    text = ' '.join(str(event.get(k, '')) for k in ('vendor','description','notes')).casefold()
    return 'LAIMI' if any(alias in text for alias in ('laimi','limey','laimy')) else vendor or 'Otra compra'
