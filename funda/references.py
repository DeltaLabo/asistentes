"""Read institutional references and legacy links from the private Fundatec source."""
import json
from pathlib import Path

import streamlit as st

from funda.config import setting
from funda.store import StoreError


REFERENCE_PATHS = (
    'data/staff_links.json',
    'assets/agreement-references.json',
    'assets/document-names.json',
    'assets/calendar-2026.json',
    'assets/proposal-template.json',
)


def local_root():
    path = setting('FUNDATEC_LOCAL_PATH').strip()
    if not path:
        raise StoreError('Configure FUNDATEC_TOKEN para acceder al registro privado de Fundatec.')
    return Path(path)


def local_json(path):
    try:
        result = json.loads((local_root() / path).read_text(encoding='utf-8'))
        if not isinstance(result, dict):
            raise ValueError
        return result
    except (OSError, ValueError):
        raise StoreError('No se pudo leer el archivo privado local de Fundatec.') from None


def read_reference(path, store):
    if path not in REFERENCE_PATHS:
        raise ValueError('Referencia de Fundatec desconocida.')
    if store is None:
        return local_json(path)
    response = store.request('GET', path=path, params={'ref': store.branch},
                             headers={'Accept': 'application/vnd.github.raw+json'})
    if not response.ok:
        raise StoreError('No se pudo leer una referencia privada de Fundatec.')
    try:
        result = json.loads(response.content)
        if not isinstance(result, dict):
            raise ValueError
        return result
    except ValueError:
        raise StoreError('Una referencia de Fundatec no tiene un formato válido.') from None


def load_references(store):
    if 'funda_references' not in st.session_state:
        st.session_state['funda_references'] = {path: read_reference(path, store) for path in REFERENCE_PATHS}


def reference(path):
    return st.session_state['funda_references'][path]
