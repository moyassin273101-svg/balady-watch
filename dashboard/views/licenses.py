"""Licenses table, colored by state, filterable by city / type / state."""
import pandas as pd
import streamlit as st

from app.services.dashboard import LICENSE_TYPE_AR, STATE_AR, cities, license_rows
from ui_common import STATE_COLORS, db, state_ar, status_ar, type_ar

st.title("جدول التراخيص")

with db() as s:
    city_options = cities(s)

f1, f2, f3 = st.columns(3)
ALL = "الكل"
city = f1.selectbox("المدينة", [ALL, *city_options])
type_ = f2.selectbox("نوع الترخيص", [ALL, *LICENSE_TYPE_AR], format_func=lambda t: t if t == ALL else type_ar(t))
state = f3.selectbox("الحالة", [ALL, *STATE_AR], format_func=lambda x: x if x == ALL else state_ar(x))

with db() as s:
    rows = license_rows(
        s,
        city=None if city == ALL else city,
        type_=None if type_ == ALL else type_,
        state=None if state == ALL else state,
    )

st.caption(f"{len(rows)} ترخيص")
if not rows:
    st.info("مفيش تراخيص مطابقة للفلتر")
    st.stop()

df = pd.DataFrame([{
    "الفرع": r.branch_name,
    "الكود": r.branch_code,
    "المدينة": r.city,
    "النوع": type_ar(r.type),
    "الرقم": r.number,
    "تاريخ الانتهاء": r.expiry_date.isoformat(),
    "متبقي (يوم)": r.days_left,
    "الحالة": state_ar(r.state),
    "سير العمل": status_ar(r.status),
    "_state": r.state,
} for r in rows])


def _color(row: pd.Series) -> list[str]:
    bg, fg = STATE_COLORS[row["_state"]]
    return [f"background-color: {bg}; color: {fg}"] * len(row)


# The grid renders left-to-right; reverse columns so it reads right-to-left.
df = df[df.columns[::-1]]
st.dataframe(df.style.apply(_color, axis=1), hide_index=True, width="stretch",
             height=min(38 * (len(df) + 1), 700), column_config={"_state": None})
