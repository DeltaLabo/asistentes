import copy
import os
import unittest
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from funda.account_reconciliation import account_version
from funda.config import require_write_access, source_stamp
from funda.ledger import append_batch, balances, digest, entities
from funda.work_control import assignment_progress


def fixture():
    data = {'version': 1, 'events': [dict(kind='student', id='student', name='Persona ficticia')]}
    return append_batch(data, [dict(kind='quote', student='student', currency='CRC',
        description='Trabajo ficticio', date='2026-11-01', quantity='12', unit='horas',
        hours_per_unit='6', rate='3000', actor='Test')], 'agreement')


def erroneous_fixture():
    data = fixture()
    # Historical bad input is retained unchanged, as on the previous UI.
    data['events'].append(dict(kind='work', id='bad', student='student', currency='CRC',
        description='Trabajo ficticio', date='2026-11-10', quote='agreement-0', quantity='72',
        hours_per_unit='6', hours='432', unit='horas', rate='3000.00', amount='1296000.00'))
    return data


def correction(data, hours='72'):
    return dict(kind='work_revision', work='bad', student='student', hours=hours, date='2026-11-10',
        expected_hash=digest(entities(data, 'work')['bad']), account_hash=account_version(data, 'student'),
        notes='Corregir horas confundidas con unidades', actor='Test')


class ProgressTests(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, {'FUNDA_PASSWORD': 'fixture'})
        env.start()
        self.addCleanup(env.stop)

    def test_72_hours_are_never_multiplied_by_six_and_overrun_is_rejected(self):
        data = fixture()
        payload = dict(kind='work', student='student', currency='CRC', quote='agreement-0',
            agreement_hash=digest(entities(data, 'quote')['agreement-0']), description='Trabajo ficticio',
            date='2026-11-10', hours='72', actor='Test')
        with patch('funda.eligibility.eligibility', return_value=('auth', '')):
            updated = append_batch(data, [payload], 'progress')
            self.assertEqual(updated['events'][-1]['hours'], '72')
            self.assertEqual(updated['events'][-1]['quantity'], '12')
            self.assertEqual(balances(updated, 'student', 'CRC')['work'], 216000)
            with self.assertRaisesRegex(ValueError, 'superan'):
                append_batch(updated, [dict(payload, hours='1')], 'extra')

    def test_correction_is_append_only_recoverable_and_updates_every_balance(self):
        data = erroneous_fixture()
        original = copy.deepcopy(data)
        payload = correction(data)
        updated = append_batch(data, [payload], 'fix')
        self.assertEqual(data, original)
        self.assertEqual(updated['events'][:-1], data['events'])
        self.assertIs(append_batch(updated, [payload], 'fix'), updated)
        self.assertEqual(entities(updated, 'work')['bad']['hours'], '72')
        self.assertEqual(assignment_progress(updated, entities(updated, 'quote')['agreement-0'])['hours'], 72)
        self.assertEqual(balances(updated, 'student', 'CRC')['work'], 216000)
        with self.assertRaisesRegex(ValueError, 'cambió'):
            append_batch(updated, [dict(payload, hours='71')], 'stale')
        with self.assertRaisesRegex(ValueError, 'corresponder'):
            append_batch(data, [dict(payload, student='other')], 'foreign')
        with self.assertRaisesRegex(ValueError, 'motivo'):
            append_batch(data, [dict(payload, notes='')], 'no-reason')

    def test_correction_cannot_undo_paid_work_or_pre_cut_work(self):
        data = erroneous_fixture()
        data['events'].append(dict(kind='personal_work_payment', id='paid', student='student',
            currency='CRC', quote='agreement-0', amount='300000.00'))
        with self.assertRaisesRegex(ValueError, 'pagos por encima'):
            append_batch(data, [correction(data)], 'overpaid')
        data = erroneous_fixture()
        data['events'].append(dict(kind='account_cut', id='cut', student='student', currency='CRC',
                                   closed_work='1296000.00'))
        with self.assertRaisesRegex(ValueError, 'corte anterior'):
            append_batch(data, [correction(data)], 'cut')

    def test_student_can_only_report_frozen_assignment_progress(self):
        with patch.dict(os.environ, {'FUNDA_PASSWORD': 'fixture'}), \
             patch('funda.config.st.session_state', {}) as state:
            state['auth'] = source_stamp()
            require_write_access([dict(kind='work', quote='agreement', agreement_hash='hash',
                                       hours='72', date='2026-11-10')])
            require_write_access([dict(kind='work_revision')])
            for payload in (dict(kind='quote'), dict(kind='quote_revision'), dict(kind='work'),
                            dict(kind='work', quote='q', agreement_hash='x', hours='72', source='fake')):
                with self.assertRaises(ValueError):
                    require_write_access([payload])

    def test_student_progress_and_correction_forms_save_direct_hours(self):
        app = AppTest.from_string('''
import streamlit as st
from test_progress_corrections import fixture
from funda.assigned_work_ui import record_progress, correct_progress
from funda.ledger import append_batch
from funda.config import require_write_access, source_stamp
st.session_state['auth'] = source_stamp()
if 'data' not in st.session_state: st.session_state['data'] = fixture()
def save(store, data, payloads):
    require_write_access(payloads)
    st.session_state['data'] = append_batch(data, payloads, str(len(data['events'])))
mode=st.radio('Modo', ['Registrar', 'Corregir'])
if mode=='Registrar': record_progress(st.session_state['data'], object(), 'student', save)
else: correct_progress(st.session_state['data'], object(), 'student', save)
''').run()
        next(x for x in app.text_input if x.label == 'Horas realizadas en este avance').set_value('72')
        next(x for x in app.text_input if x.label == 'Registrado por').set_value('Test')
        with patch('funda.eligibility.eligibility', return_value=('auth', '')):
            next(b for b in app.button if b.label == 'Guardar avance').click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.session_state['data']['events'][-1]['hours'], '72')
        app.radio[0].set_value('Corregir').run()
        next(x for x in app.text_input if x.label == 'Horas correctas de este avance').set_value('60')
        next(x for x in app.text_input if x.label == 'Motivo de la corrección').set_value('Prueba de corrección')
        next(x for x in app.text_input if x.label == 'Registrado por').set_value('Test')
        next(b for b in app.button if b.label == 'Guardar corrección del avance').click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.session_state['data']['events'][-1]['fields']['hours'], '60')
