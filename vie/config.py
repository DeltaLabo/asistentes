"""Read deployment settings without printing credentials."""

import os

import streamlit as st
from streamlit.errors import StreamlitSecretNotFoundError


def settings():
    def get(name, default=""):
        if name in os.environ:
            return os.environ[name]
        try:
            return str(st.secrets.get(name, default))
        except (FileNotFoundError, StreamlitSecretNotFoundError):
            return default
    return {"token": get("VIE_TOKEN"),
            "password": get("ASSISTANTS_PASSWORD", get("VIE_PASSWORD")),
            "repository": get("VIE_REPOSITORY", "DeltaLabo/vie"),
            "branch": get("VIE_BRANCH", "main"),
            "staff_token": get("ASSIST_TOKEN", get("STAFF_TOKEN")),
            "staff_repository": get("STAFF_REPOSITORY", "DeltaLabo/staff"),
            "staff_branch": get("STAFF_BRANCH", "main"),
            "local_path": get("VIE_LOCAL_PATH"),
            "staff_local_path": get("STAFF_LOCAL_PATH")}
