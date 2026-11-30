"""Read-only student balances; institutional requests remain separate from debt."""
from decimal import Decimal

import streamlit as st

from funda.ledger import balances, entities
from funda.settlements import received, request_remaining
from funda.account_reconciliation import funding_comparison, current_period


def student_summary(data, student):
    b = balances(data, student, 'CRC')
    amount = lambda value: f'₡{value:,.2f}'
    period = current_period(data, student, 'CRC')
    st.subheader('Mi resumen de saldos')
    if period['cut']:
        st.caption('Cuenta actual desde el corte del ' + period['cut']['date'] + '. Los importes anteriores están en el historial.')
        st.metric('Pendiente de recibir de FUNDATEC', amount(period['pending']))
    else:
        st.caption('Saldos acumulados en colones de todos los períodos registrados para este perfil.')
        st.metric('Total por cobrar por trabajo y compras', amount(b['work'] + b['expenses']))
    work, purchases, advances = st.columns(3)
    work.metric('Trabajo realizado por cobrar', amount(b['work']))
    purchases.metric('Compras pendientes de reintegro', amount(b['expenses']))
    advances.metric('Adelantos que debo devolver', amount(b['loans']))
    st.caption('Para registrar un adelanto devuelto: Registros > Movimientos > Devolución de adelanto personal. Indique la fecha real de la devolución.')
    st.caption('El total por cobrar suma trabajo realizado y compras pendientes. Los adelantos se devuelven por separado y no se descuentan automáticamente.')
    with st.expander('Ver cómo se calcula lo que me deben'):
        st.table([
            {'Concepto': 'Trabajo realizado', 'Monto registrado': amount(b['work'] + b['paid_work'] + b.get('closed_work', 0)),
             'Pagos recibidos': amount(b['paid_work']), 'Cerrado por corte': amount(b.get('closed_work', 0)), 'Pendiente': amount(b['work'])},
            {'Concepto': 'Compras pagadas por mí', 'Monto registrado': amount(b['expenses'] + b['paid_expenses']),
             'Pagos recibidos': amount(b['paid_expenses']), 'Cerrado por corte': amount(0), 'Pendiente': amount(b['expenses'])},
        ])
        st.caption('Los trabajos asignados aún no realizados no generan deuda. Los pagos parciales registrados ya están descontados.')
    st.markdown('**Mis solicitudes de pago en FUNDATEC**')
    requested, paid, pending = st.columns(3)
    requested.metric('Monto solicitado' if not period['cut'] else 'Monto de la cuenta actual', amount(period['named']))
    paid.metric('Depósitos recibidos' if not period['cut'] else 'Recibido en la cuenta actual', amount(period['received']))
    pending.metric('Pendiente de depósito', amount(period['pending']))
    st.caption('Estas solicitudes se muestran por separado: no se suman al total por cobrar ni sus depósitos cancelan automáticamente el saldo de trabajo, compras o adelantos.')
    comparison = funding_comparison(data, student, 'CRC')
    st.markdown('**Trabajos acordados y cobertura de fondos**')
    agreed, covered, deficit = st.columns(3)
    agreed.metric('Trabajo acordado', amount(comparison['agreed']))
    covered.metric('Cobertura nominal', amount(comparison['covered']))
    deficit.metric('Déficit por cubrir', amount(comparison['deficit']))
    if comparison['unmatched']:
        st.warning('Fondos sin trabajo asignado por conciliar: ' + amount(comparison['unmatched']))
    st.caption('Comparación de totales por persona, no una vinculación automática por trabajo. La cobertura nominal no es dinero recibido ni deuda por trabajo realizado.')
    cuts = [e for e in data['events'] if e['kind'] == 'account_cut' and e['student'] == student and e['currency'] == 'CRC']
    if cuts:
        with st.expander('Historial anterior al corte'):
            st.write('Solicitado acumulado original: ' + amount(b['named']))
            st.write('Depósitos acumulados originales: ' + amount(b['named_paid']))
            st.write('Depósitos atribuidos al trabajo anterior: ' + amount(comparison['historical_received']))
            st.dataframe([{'Fecha': e['date'], 'Saldo de trabajo cerrado': amount(Decimal(e['closed_work'])),
                'Registrado por': e['actor'], 'Motivo': e['notes']} for e in cuts], hide_index=True, width='stretch')
    requests = [e for e in entities(data, 'fundatec_request').values()
                if e['student'] == student and e['currency'] == 'CRC']
    if not requests:
        st.info('Todavía no hay solicitudes de pago registradas en FUNDATEC para este perfil.')
    else:
        with st.expander('Ver solicitudes originales (incluye historial anterior al corte)' if period['cut'] else 'Ver mis solicitudes y depósitos'):
            st.dataframe([{'Inicio': e['start'], 'Final': e['end'],
                'Solicitado': amount(Decimal(e['amount'])), 'Recibido': amount(received(data, e['id'])),
                'Pendiente': amount(request_remaining(data, e)),
                'Estado': 'Pagado' if request_remaining(data, e) == 0 else 'Pago parcial' if received(data, e['id']) else 'Pendiente'}
                for e in requests], hide_index=True, width='stretch')
