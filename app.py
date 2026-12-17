"""DeltaLAB: Asistentes."""
from hashlib import sha256
import hmac
from pathlib import Path

import streamlit as st

from funda.config import source_stamp, funda_password
from funda.workspace import workspace as fundatec_workspace
from scripts.ui import app_header
from vie.config import settings as vie_settings
from vie.workspace import workspace as vie_workspace


ROOT = Path(__file__).resolve().parent


def main():
    st.set_page_config(page_title='DeltaLAB: Asistentes', layout='wide')
    config = vie_settings()
    source = sha256(repr((config, source_stamp())).encode()).hexdigest()
    if st.session_state.get('assistant_source') != source:
        st.session_state.clear()
        st.session_state['assistant_source'] = source
    app_header('DeltaLAB: Asistentes', ROOT / 'assets/images/logo.svg')
    st.sidebar.header('Autenticación')
    password = config['password']
    if not password.strip() or not hmac.compare_digest(password.encode(), funda_password().encode()):
        st.sidebar.info('Configure ASSISTANTS_PASSWORD como contraseña de entrada, o use el mismo valor en VIE_PASSWORD y FUNDA_PASSWORD.')
        return
    if st.session_state.get('assistant_auth') != source:
        with st.sidebar.form('assistant_login'):
            entered = st.text_input('Contraseña de Asistentes', type='password', key='assistant_password')
            login = st.form_submit_button('Entrar', type='primary')
        if login:
            if hmac.compare_digest(entered.encode(), password.encode()):
                st.session_state.pop('assistant_password', None)
                st.session_state['assistant_auth'] = source
                st.session_state['auth'] = source_stamp()
                st.session_state['vie_authenticated_version'] = sha256(password.encode()).hexdigest()
                st.rerun()
            st.sidebar.error('Contraseña incorrecta.')
        return
    if st.sidebar.button('Cerrar sesión de Asistentes'):
        st.session_state.clear()
        st.rerun()
    vie, fundatec = st.tabs(['VIE', 'FUNDA'], key='assistant_area', on_change='rerun')
    if vie.open:
        with vie:
            vie_workspace(config)
    if fundatec.open:
        with fundatec:
            fundatec_workspace()


if __name__ == '__main__':
    main()
