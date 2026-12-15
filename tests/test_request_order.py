from datetime import date
from unittest.mock import patch
import unittest

from streamlit.testing.v1 import AppTest
from funda.fundatec_requests import validate_request


def fixture():
    return {'version': 1, 'events': [
        dict(kind='student', id='student', name='Persona ficticia', identity='000000000', reference='TEST000'),
        dict(kind='term', id='term', code='2026-2'),
        dict(kind='authorization', id='approval', student='student', start='2026-12-01', end='2026-12-31',
             currency='CRC', rate='3000', memo='Acuerdo ficticio', file={'sha256': 'fixture'}),
    ]}


class RequestOrderTests(unittest.TestCase):
    def setUp(self):
        for name, value in [('agreement_memo', 'Acuerdo ficticio'), ('agreement_text', 'Referencia ficticia')]:
            mock = patch('funda.admin_screens.' + name, return_value=value)
            mock.start()
            self.addCleanup(mock.stop)

    def test_form_follows_portal_order_and_keeps_payment_date_separate_from_week_allocations(self):
        app = AppTest.from_string('''
import streamlit as st
from unittest.mock import patch
from test_request_order import fixture
from funda.admin_screens import request_screen
def capture(store, data, values):
    st.session_state['captured'] = values
with patch('funda.admin_screens.completeness', return_value=(True, [])), \\
     patch('funda.admin_screens.agreement_memo', return_value='Acuerdo ficticio'), \\
     patch('funda.admin_screens.agreement_text', return_value='Referencia ficticia'):
    request_screen(fixture(), object(), capture)
''').run()
        self.assertFalse(app.exception)
        next(x for x in app.text_input if x.label == 'Horas por semana').set_value('15').run()
        next(x for x in app.date_input if x.label == 'Fecha inicio').set_value(date(2026, 12, 7)).run()
        next(x for x in app.date_input if x.label == 'Fecha final').set_value(date(2026, 12, 18)).run()
        self.assertFalse(app.exception)
        self.assertEqual([(m.label, m.value) for m in app.metric],
                         [('Total de horas', '30'), ('Monto total de la solicitud', 'CRC 90000.00')])
        labels = [getattr(e, 'label', '') or str(getattr(e, 'value', '')) for e in app.main]
        expected = ['**Cédula**', 'Total de horas', 'Monto total de la solicitud', 'Fecha inicio', 'Fecha final',
                    '**Acuerdo de Escuela o Comité Técnico**', '**Justificación del gasto**',
                    '**Declaración jurada**', '**Carné**', '**Tipo de asistencia**', '**Proyecto**',
                    'Fecha de pago indicada en el formulario Fundatec']
        positions = [labels.index(label) for label in expected]
        self.assertEqual(positions, sorted(positions))
        next(x for x in app.date_input if x.label.startswith('Fecha de pago')).set_value(date(2026, 12, 17))
        next(x for x in app.text_input if x.label == 'Registrado por').set_value('Prueba')
        app.checkbox[0].check()
        next(b for b in app.button if b.label.startswith('Registrar como nombrado')).click().run()
        self.assertFalse(app.exception)
        payload = app.session_state['captured'][0]
        self.assertEqual(payload['form_payment_date'], '2026-12-17')
        self.assertEqual(payload['weekly_hours'], '15')
        with patch('funda.eligibility.completeness', return_value=(True, [])):
            saved = validate_request(fixture(), payload)
        self.assertEqual((saved['hours'], saved['amount'], saved['date']), ('30', '90000.00', '2026-12-07'))
        self.assertEqual([w['hours'] for w in saved['weeks']], ['15', '15'])

    def test_optional_form_payment_date_cannot_bypass_appointment_dates(self):
        payload = dict(kind='fundatec_request', student='student', authorization='approval', term='2026-2',
                       start='2026-12-07', end='2026-12-18', weekly_hours='15', form_payment_date='2027-01-01')
        with self.assertRaisesRegex(ValueError, 'fecha de pago'):
            validate_request(fixture(), payload)
