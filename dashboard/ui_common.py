"""Shared Streamlit helpers: RTL styling, DB session, labels and colors."""
import logging
import traceback
from collections.abc import Iterator
from contextlib import contextmanager

import streamlit as st
from sqlalchemy.orm import Session

from app.models import SessionLocal, init_db
from app.services.dashboard import LEVEL_AR, LICENSE_TYPE_AR, STATE_AR, STATUS_AR

# Background / text colors per display state and alert level (WCAG AA on text).
STATE_COLORS: dict[str, tuple[str, str]] = {
    "expired": ("#FADBD8", "#7B1A12"),
    "critical": ("#FDE3CF", "#7A3A06"),
    "due_30": ("#FFF1B8", "#5C4400"),
    "due_90": ("#DCEBFA", "#123F6B"),
    "ok": ("#DFF2E7", "#14532D"),
}
LEVEL_COLORS: dict[str, tuple[str, str]] = {
    "critical": STATE_COLORS["expired"],
    "escalate": STATE_COLORS["critical"],
    "warn": STATE_COLORS["due_30"],
    "info": STATE_COLORS["due_90"],
}
LEVEL_ICON: dict[str, str] = {"critical": "🔴", "escalate": "🟠", "warn": "🟡", "info": "🔵"}

_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Sans+Arabic:wght@400;600;700&display=swap');
html, body, .stApp, .stMarkdown, button, input, textarea, select, label {
  font-family: 'IBM Plex Sans Arabic', Tahoma, 'Segoe UI', sans-serif;
}
.stApp, section[data-testid="stSidebar"] { direction: rtl; text-align: right; }
[class*="st-key-uncertain_"] {
  background: #FFF1B8; border: 1px solid #E0B400; border-radius: 8px; padding: 6px 10px;
}
.bw-card { border-radius: 12px; padding: 16px 18px; border: 1px solid #E3E8E6; }
.bw-card .v { font-size: 2.2rem; font-weight: 700; line-height: 1.1; }
.bw-card .l { font-size: 0.95rem; }
.bw-item { border-radius: 10px; padding: 10px 14px; margin-bottom: 8px; }
.bw-item small { opacity: .9; }
</style>
"""


def setup() -> None:
    """Call once per run from the entrypoint."""
    if not logging.getLogger().handlers:
        logging.basicConfig(level=logging.INFO,
                            format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    st.markdown(_CSS, unsafe_allow_html=True)
    init_db()


def show_error(message: str, detail: str = "") -> None:
    """Arabic error plus a collapsible technical detail block."""
    st.error(message)
    if detail:
        with st.expander("تفاصيل تقنية"):
            st.code(detail, language=None)


def show_exception(message: str, exc: BaseException) -> None:
    """For unexpected errors: log the traceback and show it under the message."""
    logging.getLogger("balady_watch.dashboard").exception(message)
    show_error(message, "".join(traceback.format_exception(exc)))


@contextmanager
def db() -> Iterator[Session]:
    s = SessionLocal()
    try:
        yield s
    finally:
        s.close()


def ltr(text: object) -> str:
    """Isolate LTR text (dates, codes) so RTL bidi doesn't reorder it."""
    return f"⁦{text}⁩"


def type_ar(t: str) -> str:
    return LICENSE_TYPE_AR.get(t, t)


def state_ar(s: str) -> str:
    return STATE_AR.get(s, s)


def level_ar(level: str) -> str:
    return LEVEL_AR.get(level, level)


def status_ar(s: str) -> str:
    return STATUS_AR.get(s, s)


def card(label: str, value: int, bg: str, fg: str) -> None:
    st.markdown(
        f'<div class="bw-card" style="background:{bg};color:{fg}">'
        f'<div class="v">{value}</div><div class="l">{label}</div></div>',
        unsafe_allow_html=True,
    )
