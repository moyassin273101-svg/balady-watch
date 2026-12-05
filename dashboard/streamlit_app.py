"""Balady Watch dashboard entrypoint.

Run from the repo root:  streamlit run dashboard/streamlit_app.py
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import streamlit as st  # noqa: E402

st.set_page_config(page_title="Balady Watch — مراقب التراخيص", page_icon="🏪", layout="wide")

from ui_common import setup  # noqa: E402

setup()

HERE = Path(__file__).parent
page = st.navigation([
    st.Page(HERE / "views/home.py", title="الرئيسية", icon=":material/home:", default=True),
    st.Page(HERE / "views/licenses.py", title="التراخيص", icon=":material/table:"),
    st.Page(HERE / "views/upload.py", title="رفع شهادة", icon=":material/upload_file:"),
    st.Page(HERE / "views/alerts.py", title="التنبيهات", icon=":material/notifications:"),
])
st.sidebar.caption("Balady Watch — مراقبة تراخيص الفروع")
page.run()
