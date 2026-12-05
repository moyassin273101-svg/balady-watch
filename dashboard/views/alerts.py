"""Alerts: run the check, dependency warnings, alert history."""
import pandas as pd
import streamlit as st

from app.services.checks import run_checks
from app.services.dashboard import dependency_warnings, recent_alerts
from ui_common import LEVEL_COLORS, db, level_ar, ltr, type_ar

st.title("التنبيهات")

if st.button("تشغيل الفحص", type="primary"):
    with db() as s:
        new = run_checks(s)
        count = len(new)
    if count:
        st.success(f"تم الفحص — {count} تنبيه جديد")
    else:
        st.info("تم الفحص — مفيش تنبيهات جديدة النهارده")

with db() as s:
    warnings = dependency_warnings(s)
    alerts = recent_alerts(s)

st.subheader(f"تحذيرات الاعتماديات ({len(warnings)})")
st.caption("ترخيص بلدي محتاج شهادة دفاع مدني سارية لا تنتهي قبله")
if not warnings:
    st.success("كل تراخيص بلدي عندها شهادة دفاع مدني سارية")
for w in warnings:
    st.warning(f"**{w.branch_name}** ({ltr(w.branch_code)} • {w.city}) — بلدي ينتهي {ltr(w.balady_expiry.isoformat())}: "
               + " ؛ ".join(w.issues))

st.subheader("سجل التنبيهات")
if not alerts:
    st.info("لسه مفيش تنبيهات — اضغط «تشغيل الفحص»")
    st.stop()

df = pd.DataFrame([{
    "الوقت": a.created_at,
    "المستوى": level_ar(a.level),
    "الفرع": f"{a.branch_name} ({a.branch_code})",
    "النوع": type_ar(a.type),
    "الرسالة": a.message,
    "_level": a.level,
} for a in alerts])


def _color(row: pd.Series) -> list[str]:
    bg, fg = LEVEL_COLORS[row["_level"]]
    return [f"background-color: {bg}; color: {fg}"] * len(row)


# The grid renders left-to-right; reverse columns so it reads right-to-left.
df = df[df.columns[::-1]]
st.dataframe(df.style.apply(_color, axis=1), hide_index=True, width="stretch",
             column_config={"_level": None})
