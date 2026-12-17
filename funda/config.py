import hashlib
import hmac
import os

import streamlit as st
from streamlit.errors import StreamlitSecretNotFoundError


def setting(name, default=''):
    if name in os.environ:
        return os.environ[name]
    try:
        value = st.secrets.get(name, default)
        return value if isinstance(value, str) else default
    except (FileNotFoundError, StreamlitSecretNotFoundError):
        return default


def funda_password():
    return setting('ASSISTANTS_PASSWORD', setting('FUNDA_PASSWORD', setting('FUNDATEC_PASSWORD')))


def staff_token():
    return setting('ASSIST_TOKEN', setting('STAFF_TOKEN'))


def source_stamp():
    names = ['FUNDATEC_ADMIN_PASSWORD', 'FUNDATEC_TOKEN', 'STAFF_LOCAL_PATH', 'FUNDATEC_LOCAL_PATH']
    values = [funda_password(), staff_token(), *(setting(name) for name in names)] + [setting('FUNDATEC_REPOSITORY', 'DeltaLabo/fundatec'),
        setting('FUNDATEC_BRANCH', 'main'), setting('STAFF_REPOSITORY', 'DeltaLabo/staff'), setting('STAFF_BRANCH', 'main')]
    return hashlib.sha256(repr(values).encode()).hexdigest()


def coordinator_authorized():
    password = setting('FUNDATEC_ADMIN_PASSWORD')
    stamp = source_stamp()
    return bool(funda_password().strip() and password.strip()
                and st.session_state.get('auth') == stamp
                and st.session_state.get('coordinator_auth') == stamp)


def require_write_access(payloads):
    if not funda_password().strip() or st.session_state.get('auth') != source_stamp():
        raise ValueError('Inicie sesión antes de guardar cambios.')
    if not payloads:
        raise ValueError('No hay cambios para guardar.')
    from funda.ledger import ASSISTANCE_KINDS, today
    if any(payload.get('kind') not in ASSISTANCE_KINDS for payload in payloads):
        raise ValueError('Asistentes solo permite guardar registros de asistencias.')
    if coordinator_authorized():
        return
    from datetime import date
    for payload in payloads:
        kind = payload.get('kind')
        if kind == 'document':
            continue
        if kind == 'work_revision':
            # Ledger validation constrains target, frozen terms, balances and history.
            continue
        if kind == 'work' and payload.get('quote') and payload.get('agreement_hash'):
            if payload.get('historical') or payload.get('source'):
                raise ValueError('El avance debe registrar horas actuales del trabajo asignado.')
            if 'hours' not in payload:
                raise ValueError('Ingrese las horas realizadas del avance.')
            if date.fromisoformat(payload.get('date') or '') > today():
                raise ValueError('La fecha del avance no puede estar en el futuro.')
            continue
        if kind not in ('expense', 'fundatec_receipt', 'personal_work_payment', 'pay_expense', 'repayment') and not (
                kind == 'payout' and payload.get('installment')):
            raise ValueError('Abra Coordinación e ingrese la segunda contraseña para guardar cambios administrativos.')
        if date.fromisoformat(payload.get('date') or '') > today():
            raise ValueError('La fecha del movimiento no puede estar en el futuro.')


def lock_coordinator():
    retained = {key: st.session_state[key] for key in ('auth', 'snapshot', 'selected_student', 'pending', 'assistant_source', 'assistant_auth', 'assistant_area', 'vie_authenticated_version')
                if key in st.session_state}
    for key in list(st.session_state):
        if key not in retained:
            del st.session_state[key]
    st.session_state['section'] = 'Coordinación'


def coordinator_login():
    if coordinator_authorized():
        st.button('Cerrar Coordinación', on_click=lock_coordinator)
        return True
    st.session_state.pop('coordinator_auth', None)
    password = setting('FUNDATEC_ADMIN_PASSWORD')
    if not password.strip():
        st.info('Configure FUNDATEC_ADMIN_PASSWORD en los secretos de la app para habilitar Coordinación.')
        return False
    st.caption('Solo coordinación: solicitudes, trabajos, movimientos y cambios administrativos.')
    with st.form('coordinator_login'):
        entered = st.text_input('Contraseña de Coordinación', type='password', key='coordinator_password')
        submitted = st.form_submit_button('Entrar a Coordinación')
    if submitted:
        if hmac.compare_digest(entered.encode(), password.encode()):
            st.session_state.pop('coordinator_password', None)
            st.session_state['coordinator_auth'] = source_stamp()
            st.rerun()
        st.error('Contraseña de Coordinación incorrecta.')
    return False


def authenticated():
    password = funda_password()
    if not password.strip():
        st.info('Configure FUNDA_PASSWORD para habilitar el acceso.')
        return False
    # Clear private state on password, token or source changes.
    stamp = source_stamp()
    if st.session_state.get('auth') == stamp:
        if st.session_state.get('assistant_auth') and st.session_state.get('assistant_auth') == st.session_state.get('assistant_source'):
            return True
        if st.sidebar.button('Cerrar sesión'):
            st.session_state.clear()
            st.rerun()
        return True
    with st.form('login'):
        entered = st.text_input('Contraseña', type='password')
        submit = st.form_submit_button('Entrar', type='primary')
    if submit:
        if hmac.compare_digest(entered.encode(), password.encode()):
            st.session_state['auth'] = stamp
            st.rerun()
        st.error('Contraseña incorrecta.')
    return False
