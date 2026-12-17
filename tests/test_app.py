import base64
import json
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from streamlit.testing.v1 import AppTest

from funda.config import source_stamp, staff_token
from vie.config import settings as vie_settings
from funda.ledger import append_batch
from funda.store import Store
from vie.closures import CLOSURES_PATH
from vie.data import SCHEMAS
from vie.scholarships import SCHOLARSHIP


ROOT = Path(__file__).resolve().parents[1]


def vie_tables():
    tables = {name: (list(fields), []) for name, fields in SCHEMAS.items()}
    tables['projects'][1].append(dict(id='TEST01', tipo='PRI', presupuesto='100000', codigo='00100', titulo='Proyecto ficticio'))
    tables['staff'][1].append(dict(id='TEST', nombre='Persona ficticia', tipo='INV', role='Research assistant'))
    tables['eligibility'][1].append(dict(id_asis='TEST', tipo='INV'))
    tables['hours1'][1].append(dict(id_asis='TEST', id_proy='TEST01', semestre='1', horas='2', sem_ini='-2', sem_fin='4', year='2027'))
    tables['research_budgets'][1].append(dict(id='BUD01', research_project='TEST01', year='2027', category=SCHOLARSHIP,
                                             amount='1000000', source_document='Inventado', source_page='1', notes=''))
    return tables


class AssistantsTests(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, dict(VIE_PASSWORD='shared-fixture', ASSISTANTS_PASSWORD='shared-fixture', VIE_TOKEN='', VIE_LOCAL_PATH='fixture',
                                          FUNDATEC_PASSWORD='funda-fixture', FUNDATEC_ADMIN_PASSWORD='coord-fixture',
                                          FUNDATEC_TOKEN=''))
        env.start()
        self.addCleanup(env.stop)

    def open(self):
        return AppTest.from_file(str(ROOT / 'app.py'), default_timeout=15).run()

    def choose(self, app, area):
        app.session_state['assistant_area'] = area
        app.run()

    def click(self, app, label):
        next(item for item in app.button if item.label == label).click().run()
        self.assertFalse(app.exception)

    def login_funda(self, app):
        app.text_input(key='assistant_password').set_value('shared-fixture')
        self.click(app, 'Entrar')

    def test_single_login_blocks_all_reads_and_unlocks_both_areas(self):
        with patch('vie.workspace.load_local', return_value=vie_tables()) as vie, \
             patch('funda.workspace.local_read', return_value={'version': 1, 'events': []}) as funda, \
             patch('funda.workspace.load_references'), patch('funda.workspace.attach_staff', side_effect=lambda data: data):
            app = self.open()
            self.assertFalse(app.tabs)
            self.assertEqual(app.sidebar.text_input[0].label, 'Contraseña de Asistentes')
            vie.assert_not_called()
            funda.assert_not_called()
            app.text_input(key='assistant_password').set_value('wrong')
            self.click(app, 'Entrar')
            self.assertTrue(app.error)
            vie.assert_not_called()
            self.login_funda(app)
            self.assertEqual([tab.label for tab in app.tabs], ['VIE', 'FUNDA'])
            vie.assert_called_once()
            self.choose(app, 'FUNDA')
            funda.assert_called_once()
            self.assertFalse(app.text_input)
            self.click(app, 'Cerrar sesión de Asistentes')
            self.assertFalse(app.tabs)
            self.assertNotIn('snapshot', app.session_state)
            self.assertNotIn('auth', app.session_state)

    def test_blank_shared_password_fails_closed_without_private_reads(self):
        with patch.dict(os.environ, {'ASSISTANTS_PASSWORD': ''}), \
             patch('vie.workspace.load_local') as vie, patch('funda.workspace.local_read') as funda:
            app = self.open()
            self.assertTrue(app.info)
            self.assertFalse(app.tabs)
            vie.assert_not_called()
            funda.assert_not_called()

    def test_password_change_clears_private_and_coordinator_state(self):
        with patch('vie.workspace.load_local', return_value=vie_tables()):
            app = self.open()
            self.login_funda(app)
            app.session_state['coordinator_auth'] = source_stamp()
            app.session_state['snapshot'] = {'private': 'fixture'}
            with patch.dict(os.environ, {'ASSISTANTS_PASSWORD': 'replacement'}):
                app.run()
                self.assertFalse(app.tabs)
                self.assertNotIn('snapshot', app.session_state)
                self.assertNotIn('coordinator_auth', app.session_state)

    def test_vie_keeps_existing_weeks_and_uses_the_annual_budget_in_appointments_and_reports(self):
        with patch('vie.workspace.load_local', return_value=vie_tables()), \
             patch('funda.workspace.local_read', return_value={'version': 1, 'events': []}), \
             patch('funda.workspace.load_references'), patch('funda.workspace.attach_staff', side_effect=lambda data: data):
            app = self.open()
            app.text_input(key='assistant_password').set_value('shared-fixture')
            self.click(app, 'Entrar')
            app.number_input(key='planning_year').set_value(2027).run()
            self.assertFalse(app.exception)
            self.assertEqual(app.dataframe[0].value['Scholarship budget (CRC)'].sum(), 1_000_000)
            self.assertGreater(app.dataframe[0].value['Assigned cost (CRC)'].sum(), 0)
            self.assertEqual(next(r for r in app.radio if r.label == 'Scholarship records').options,
                             ['Assistant assignments', 'Costing categories'])
            next(r for r in app.radio if r.label == 'Action').set_value('Edit').run()
            self.assertFalse(app.exception)
            self.assertEqual(app.number_input(key='editor_sem_ini').value, -2)
            self.assertTrue(next(b for b in app.button if b.label == 'Submit for review').disabled)
            app.radio(key='vie_section').set_value('Reportes').run()
            next(n for n in app.number_input if n.label == 'Report year').set_value(2027).run()
            self.click(app, 'Generate reports')
            self.assertFalse(app.error)
            self.assertEqual(len(app.get('download_button')), 2)
            self.choose(app, 'FUNDA')
            self.assertFalse(app.sidebar.text_input)
            self.choose(app, 'VIE')
            self.assertFalse(app.sidebar.text_input)

    def test_documented_closure_compares_monthly_and_semester_appointment_costs(self):
        tables = vie_tables()
        tables['hours1'][1][0].update(sem_ini='1', sem_fin='4')
        record = dict(project='TEST01', year=2027, currency='CRC', project_codes=['00100'],
                      source={'filename': 'Cierre de prueba'}, budget=22000, executed=22000, available=0,
                      monthly=[0, 9000, 13000, 0, 0, 0, 0, 0, 0, 0, 0, 0], semesters=[22000, 0])
        with TemporaryDirectory() as root, patch.dict(os.environ, {'VIE_LOCAL_PATH': root}), \
             patch('vie.workspace.load_local', return_value=tables):
            source = Path(root) / CLOSURES_PATH
            source.parent.mkdir(parents=True)
            source.write_text(json.dumps({'version': 1, 'closures': [record]}), encoding='utf-8')
            app = self.open()
            app.text_input(key='assistant_password').set_value('shared-fixture')
            self.click(app, 'Entrar')
            app.radio(key='vie_section').set_value('Cierre de ejecución').run()
            self.assertFalse(app.exception)
            self.assertFalse(app.error)
            self.assertEqual(app.dataframe[0].value['Diferencia (₡)'].tolist(), [2800, 0, 2800])
            monthly = app.dataframe[1].value.set_index('Mes')
            self.assertEqual(monthly.loc['Febrero', 'Nombramientos calculados (₡)'], 9600)
            self.assertEqual(monthly.loc['Febrero', 'Diferencia (₡)'], -600)
            self.assertEqual(monthly.loc['Marzo', 'Diferencia (₡)'], 3400)
            self.assertEqual(app.metric[2].value, '₡0')


    def test_funda_keeps_assignment_and_document_workflows_behind_the_right_access(self):
        data = append_batch({'version': 1, 'events': []}, [
            dict(kind='student', name='Persona ficticia', actor='Test'),
            dict(kind='term', code='2026-2', actor='Test'),
        ], 'fixture')
        with patch('funda.workspace.local_read', return_value=data), \
             patch('funda.references.read_reference', return_value={}), \
             patch('funda.staff.load_staff', return_value={'TEST': {'staff_id': 'TEST', 'name': 'Persona ficticia'}}), \
             patch('funda.references.reference', return_value={'fixture-0': 'TEST'}):
            app = self.open()
            self.choose(app, 'FUNDA')
            self.login_funda(app)
            self.assertEqual(app.radio(key='student_section').value, 'Saldos')
            app.radio(key='student_section').set_value('Perfil').run()
            self.assertTrue(app.selectbox(key='profile_student'))
            app.radio(key='student_section').set_value('Documentos').run()
            self.assertEqual(len(app.get('file_uploader')), 2)
            app.radio(key='student_section').set_value('Avances').run()
            self.assertFalse(app.exception)
            self.assertFalse(any(b.label == 'Registrar trabajo asignado' for b in app.button))
            app.radio(key='section').set_value('Coordinación').run()
            self.assertFalse(any(r.key == 'coordination_section' for r in app.radio))
            app.text_input(key='coordinator_password').set_value('coord-fixture')
            self.click(app, 'Entrar a Coordinación')
            sections = app.radio(key='coordination_section')
            self.assertIn('Trabajos asignados', sections.options)
            self.assertNotIn('Presupuesto', sections.options)
            sections.set_value('Trabajos asignados').run()
            self.assertFalse(app.exception)


class SharedLedgerTests(unittest.TestCase):
    def test_both_tabs_use_the_configured_assist_token(self):
        with patch.dict(os.environ, {'ASSIST_TOKEN': 'current-fixture', 'STAFF_TOKEN': 'old-fixture'}):
            self.assertEqual(staff_token(), 'current-fixture')
            self.assertEqual(vie_settings()['staff_token'], 'current-fixture')
            stamp = source_stamp()
            with patch.dict(os.environ, {'ASSIST_TOKEN': 'replacement-fixture'}):
                self.assertNotEqual(stamp, source_stamp())

    def test_funda_write_preserves_finance_events_and_reloads_staff_links(self):
        data = append_batch({'version': 1, 'events': []}, [
            dict(kind='student', name='Persona ficticia', actor='Test'),
        ], 'fixture')
        finance = dict(kind='budget_movement', id='budget-fixture', amount='125.00')
        data['events'].append(finance)
        store = Store('fixture-token')
        store.read = Mock(return_value=(data, 'fixture-sha'))
        store.request = Mock(return_value=Mock(ok=True))
        directory = {'TEST': {'staff_id': 'TEST', 'name': 'Persona ficticia'}}
        with patch.dict(os.environ, {'FUNDATEC_PASSWORD': 'base-fixture', 'FUNDATEC_ADMIN_PASSWORD': 'admin-fixture'}), \
             patch('funda.config.st.session_state', {}) as state, \
             patch('funda.staff.load_staff', return_value=directory), \
             patch('funda.references.read_reference', return_value={'fixture-0': 'TEST'}) as links:
            state['auth'] = state['coordinator_auth'] = source_stamp()
            with self.assertRaisesRegex(ValueError, 'asistencias'):
                store.save([{'kind': 'budget_movement'}], 'denied-fixture')
            store.read.assert_not_called()
            store.save([dict(kind='loan', student='fixture-0', currency='CRC', date='2026-06-01',
                             amount='50', description='Adelanto ficticio', actor='Test')], 'new-fixture')
        links.assert_called_once_with('data/staff_links.json', store)
        params = store.request.call_args.kwargs['json']
        self.assertEqual(params['sha'], 'fixture-sha')
        written = json.loads(base64.b64decode(params['content']))
        self.assertEqual(written['events'][:-1], data['events'])
        self.assertEqual(written['events'][-1]['kind'], 'loan')
        self.assertNotIn('_staff', written)


if __name__ == '__main__':
    unittest.main()
