"""Small UI helpers shared by the pages."""
from __future__ import annotations

import streamlit as st


def flash(message: str) -> None:
    """Queue a success message to show after the next rerun (e.g. after a dialog closes)."""
    st.session_state["flash"] = message


def show_flash() -> None:
    message = st.session_state.pop("flash", None)
    if message:
        st.success(message, icon=":material/check_circle:")


def actions(n: int, labels: list[str]) -> list[list[str]]:
    """Same action menu on every row of a dataframe ButtonColumn."""
    return [list(labels) for _ in range(n)]
