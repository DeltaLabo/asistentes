"""DeltaLAB: Asistentes."""
from hashlib import sha256
from pathlib import Path

import streamlit as st

from funda.config import source_stamp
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
    vie, fundatec = st.tabs(['VIE', 'FUNDA'], key='assistant_area', on_change='rerun')
    if vie.open:
        with vie:
            vie_workspace(config)
    if fundatec.open:
        with fundatec:
            fundatec_workspace()


if __name__ == '__main__':
    main()
