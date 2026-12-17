from datetime import timedelta
import os
import unittest
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from funda.config import require_write_access, source_stamp
from funda.ledger import append_batch, balances, today


def fixture():
    return {'version': 1, 'events': [dict(kind='student', id='student', name='Persona ficticia')]}


class StudentPurchasesTests(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, {'FUNDA_PASSWORD': 'student-fixture', 'FUNDATEC_ADMIN_PASSWORD': 'admin-fixture'})
        env.start()
        self.addCleanup(env.stop)

    def test_student_purchase_and_partial_reimbursement_need_no_appointment(self):
        purchase = dict(kind='expense', student='student', currency='CRC', date=today().isoformat(),
                        amount='5000', description='Materiales ficticios', vendor='', actor='Prueba')
        repayment = dict(purchase, kind='pay_expense', amount='2000', description='Reintegro ficticio')
        with patch('funda.config.st.session_state', {'auth': source_stamp()}):
            require_write_access([purchase])
            data = append_batch(fixture(), [purchase], 'purchase')
            self.assertIs(append_batch(data, [purchase], 'purchase'), data)
            require_write_access([repayment])
            data = append_batch(data, [repayment], 'reimbursement')
            self.assertEqual(balances(data, 'student', 'CRC')['expenses'], 3000)
            with self.assertRaisesRegex(ValueError, 'supera el saldo'):
                append_batch(data, [dict(repayment, amount='3001')], 'overpayment')
            with self.assertRaisesRegex(ValueError, 'futuro'):
                require_write_access([dict(purchase, date=(today() + timedelta(days=1)).isoformat())])

    def test_student_still_cannot_assign_work_or_make_administrative_writes(self):
        with patch('funda.config.st.session_state', {'auth': source_stamp()}):
            for kind in ('quote', 'quote_revision', 'work', 'loan', 'authorization', 'fundatec_request', 'budget_movement'):
                with self.subTest(kind=kind), self.assertRaises(ValueError):
                    require_write_access([dict(kind=kind)])
        with patch('funda.config.st.session_state', {}), self.assertRaisesRegex(ValueError, 'sesión'):
            require_write_access([dict(kind='expense')])

    def test_student_ui_saves_purchase_and_partial_reimbursement(self):
        app = AppTest.from_string('''
import streamlit as st
from test_student_purchases import fixture
from funda.workspace import movements_screen
from funda.ledger import append_batch
from funda.config import source_stamp, require_write_access
st.session_state['auth'] = source_stamp()
if 'data' not in st.session_state:
    st.session_state['data'] = fixture()
def capture(store, data, payloads):
    require_write_access(payloads)
    st.session_state['data'] = append_batch(data, payloads, str(len(data['events'])))
movements_screen(st.session_state['data'], object(), capture, student_mode=True, student='student')
''').run()
        self.assertFalse(app.exception)
        self.assertEqual(app.selectbox[0].value, 'expense')
        self.assertNotIn('Trabajo realizado', app.selectbox[0].options)
        next(x for x in app.text_input if x.label == 'Descripción').set_value('Materiales ficticios')
        next(x for x in app.text_input if x.label == 'Monto').set_value('5000')
        next(x for x in app.text_input if x.label == 'Registrado por').set_value('Prueba')
        next(b for b in app.button if b.label == 'Guardar movimiento').click().run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        self.assertEqual(app.session_state['data']['events'][-1]['kind'], 'expense')
        app.selectbox[0].set_value('pay_expense').run()
        next(x for x in app.text_input if x.label == 'Descripción').set_value('Reintegro ficticio')
        next(x for x in app.text_input if x.label == 'Monto').set_value('2000')
        next(x for x in app.text_input if x.label == 'Registrado por').set_value('Prueba')
        next(b for b in app.button if b.label == 'Guardar movimiento').click().run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        self.assertEqual(balances(app.session_state['data'], 'student', 'CRC')['expenses'], 3000)
