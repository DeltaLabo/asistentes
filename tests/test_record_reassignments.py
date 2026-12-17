import copy
import unittest

from funda.ledger import append_batch, balances, entities
from funda.record_reassignments import project_records, unproject_records
from funda.staff import stored_ledger
from funda.work_control import assignment_progress


def fixture():
    events = [dict(kind='student', id=sid, name=sid) for sid in ('source', 'destination')]
    events += [
        dict(kind='document', id='source-document', student='source'),
        dict(kind='quote', id='quote', student='source', currency='CRC', description='Ficticio',
             hours='72', amount='216000', rate='3000', quantity='12', hours_per_unit='6', unit='horas'),
        dict(kind='fundatec_request', id='request', student='source', currency='CRC', amount='180000'),
        dict(kind='work', id='work', student='source', currency='CRC', quote='quote',
             amount='1296000', hours='432', quantity='72', hours_per_unit='6', unit='horas'),
        dict(kind='work_revision', id='revision', student='source', work='work',
             fields=dict(hours='72', quantity='12', amount='216000')),
        dict(kind='fundatec_receipt', id='receipt', student='source', currency='CRC',
             request='request', quote='quote', amount='180000', work_applied='180000', authorization='source-auth'),
    ]
    changes = [dict(event=e['id'], fields=dict(student='destination', **(
        dict(authorization='destination-auth') if e.get('authorization') else {})))
        for e in events if e['id'] in ('quote', 'request', 'work', 'revision', 'receipt')]
    events.append(dict(kind='record_reassignment', id='transfer', source_student='source',
                       destination_student='destination', changes=changes))
    return dict(version=1, events=events)


class ReassignmentTests(unittest.TestCase):
    def test_linked_records_and_corrected_progress_move_once_without_moving_documents(self):
        data = fixture()
        original = copy.deepcopy(data)
        view = project_records(data)
        self.assertEqual(data, original)
        self.assertEqual(entities(view, 'document')['source-document']['student'], 'source')
        self.assertEqual(entities(view, 'fundatec_receipt')['receipt']['authorization'], 'destination-auth')
        self.assertEqual(entities(view, 'fundatec_receipt')['receipt']['request'], 'request')
        self.assertEqual(balances(data, 'source', 'CRC')['net'], 0)
        self.assertEqual(balances(data, 'destination', 'CRC')['work'], 36000)
        self.assertEqual(balances(view, 'destination', 'CRC')['named_paid'], 180000)
        quote = entities(view, 'quote')['quote']
        self.assertEqual(assignment_progress(view, quote)['hours'], 72)
        self.assertEqual(project_records(view), view)
        self.assertEqual(unproject_records(view), data)

    def test_later_save_keeps_original_events_and_transfer_receipt_byte_equivalent(self):
        data = fixture()
        view = project_records(data)
        updated = append_batch(view, [dict(kind='expense', student='destination', currency='CRC',
            date='2026-12-16', description='Material ficticio', amount='100', actor='Test')], 'new')
        raw = stored_ledger(updated)
        self.assertEqual(raw['events'][:-1], data['events'])
        self.assertNotIn('_reassigned_originals', raw)
        self.assertEqual(balances(project_records(raw), 'destination', 'CRC')['expenses'], 100)
        self.assertEqual(balances(project_records(raw), 'source', 'CRC')['net'], 0)
