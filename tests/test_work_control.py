import unittest
from decimal import Decimal
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from funda.account_reconciliation import account_version
from funda.ledger import append_batch, balances, digest, entities
from funda.work_control import assignment_progress


def fixture():
    data = {'version': 1, 'events': [
        dict(kind='student', id='student', name='Persona ficticia'),
        dict(kind='student', id='other', name='Otra persona ficticia'),
        dict(kind='fundatec_request', id='request', student='student', currency='CRC',
             authorization='mock-auth', term='2026-2', rate='100.00', hours='10',
             start='2026-11-01', end='2026-11-10', amount='1000.00', description='Solicitud ficticia'),
    ]}
    data = append_batch(data, [
        dict(kind='quote', student='student', currency='CRC', date='2026-11-01', actor='Test',
             description='Gabinetes', quantity='2', unit='gabinetes', hours_per_unit='4', rate='100'),
    ], 'quote')
    opening = dict(kind='work_opening', student='student', currency='CRC', actor='Test',
                   expected_hash=account_version(data, 'student'), source='fixture-sheet', notes='Conciliación ficticia',
                   rows=[
                       dict(description='Trabajo previo', unit='piezas', reference='Work!A2:H2',
                            quantity='3', hours_per_unit='2', rate='10', paid='60'),
                       dict(description='Gabinetes', unit='gabinetes', reference='Work!A3:H3',
                            quantity='2', hours_per_unit='4', rate='100', paid='300', quote='quote-0'),
                   ])
    return data, opening


class WorkControlTests(unittest.TestCase):
    def test_opening_carries_active_balance_once_and_keeps_closed_rows_as_reference(self):
        source, opening = fixture()
        data = append_batch(source, [opening], 'opening')
        self.assertIs(append_batch(data, [opening], 'opening'), data)
        self.assertEqual(balances(data, 'student', 'CRC')['work'], 500)
        self.assertEqual(balances(data, 'student', 'CRC')['paid_work'], 300)
        self.assertEqual(balances(data, 'student', 'CRC')['named_paid'], 0)
        chart = assignment_progress(data, entities(data, 'quote')['quote-0'])
        self.assertEqual((chart['quantity'], chart['hours'], chart['earned'], chart['paid'], chart['balance']),
                         (2, 8, 800, 300, 500))
        with self.assertRaisesRegex(ValueError, 'origen ya fue importado'):
            append_batch(data, [opening], 'repeated')

    def test_opening_requires_current_account_version_and_matching_assigned_work(self):
        data, opening = fixture()
        with self.assertRaisesRegex(ValueError, 'cuenta cambió'):
            append_batch(data, [dict(opening, expected_hash='stale')], 'opening')
        opening['rows'][-1]['quote'] = 'missing'
        with self.assertRaisesRegex(ValueError, 'misma cuenta'):
            append_batch(data, [opening], 'opening')

    def test_confirmed_deposit_can_pay_part_of_a_job_without_creating_another_payment(self):
        source, opening = fixture()
        data = append_batch(source, [opening], 'opening')
        receipt = dict(kind='fundatec_receipt', student='student', request='request', quote='quote-0',
                       date='2026-11-10', received_amount='200', work_applied='150', actor='Test')
        with self.assertRaisesRegex(ValueError, 'abono'):
            append_batch(data, [dict(receipt, work_applied='250')], 'oversized')
        data = append_batch(data, [receipt], 'receipt')
        state = balances(data, 'student', 'CRC')
        self.assertEqual((state['named_paid'], state['named_pending'], state['work']), (200, 800, 350))
        self.assertEqual(assignment_progress(data, entities(data, 'quote')['quote-0'])['paid'], 450)
        self.assertEqual(data['events'][-1]['kind'], 'fundatec_receipt')
        self.assertEqual(len([e for e in data['events'] if e['kind'] == 'fundatec_receipt']), 1)

    def test_registry_progress_uses_frozen_agreement_and_retains_prior_amounts(self):
        source, opening = fixture()
        data = append_batch(source, [opening], 'opening')
        quote = entities(data, 'quote')['quote-0']
        progress = dict(kind='work', student='student', currency='CRC', quote='quote-0', date='2026-11-10',
                        description='Gabinetes', quantity='1', agreement_hash=digest(quote), actor='Test')
        with self.assertRaisesRegex(ValueError, 'condiciones del trabajo cambiaron'):
            append_batch(data, [dict(progress, agreement_hash='stale')], 'progress')
        with patch('funda.eligibility.eligibility', return_value=('mock-auth', '')):
            data = append_batch(data, [progress], 'progress')
        self.assertEqual(data['events'][-1]['rate'], '100.00')
        self.assertEqual(data['events'][-1]['hours'], '4')
        self.assertEqual(assignment_progress(data, quote)['balance'], Decimal('900.00'))

    def test_student_sees_assigned_and_historical_rows_in_their_own_summary(self):
        source, opening = fixture()
        data = append_batch(source, [opening], 'opening')
        app = AppTest.from_string("""
from funda.student_summary import student_summary
from test_work_control import fixture
from funda.ledger import append_batch
data, opening = fixture()
student_summary(append_batch(data, [opening], 'opening'), 'student')
""").run()
        self.assertFalse(app.exception)
        self.assertEqual(app.dataframe[0].value['Pendiente'].tolist(), [500.0])
        self.assertEqual(app.dataframe[1].value['Trabajo'].tolist(), ['Trabajo previo'])


if __name__ == '__main__':
    unittest.main()
