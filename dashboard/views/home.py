"""Home: KPI cards + today's action list."""
import streamlit as st

from app.services.dashboard import action_items, kpis
from ui_common import LEVEL_COLORS, LEVEL_ICON, STATE_COLORS, card, db, level_ar, ltr, type_ar

st.title("لوحة متابعة التراخيص")

with db() as s:
    k = kpis(s)
    items = action_items(s)

c1, c2, c3, c4 = st.columns(4)
with c1:
    card("إجمالي التراخيص", k.total, "#F3F6F5", "#1B1F1E")
with c2:
    card("منتهية", k.expired, *STATE_COLORS["expired"])
with c3:
    card("تنتهي خلال 30 يوم", k.due_30, *STATE_COLORS["due_30"])
with c4:
    card("تحت التجديد", k.renewing, *STATE_COLORS["due_90"])

st.subheader(f"محتاج تتصرف النهارده ({len(items)})")
if not items:
    st.success("مفيش تراخيص محتاجة تدخل النهارده 👌")
for it in items:
    bg, fg = LEVEL_COLORS[it.level]
    deps = "".join(f"<br><small>⚠ {d}</small>" for d in it.dependency_issues)
    days = f"منتهي منذ {-it.days_left} يوم" if it.days_left < 0 else f"متبقي {it.days_left} يوم"
    st.markdown(
        f'<div class="bw-item" style="background:{bg};color:{fg}">'
        f'{LEVEL_ICON[it.level]} <b>{level_ar(it.level)}</b> — '
        f'<b>{it.branch_name}</b> ({ltr(it.branch_code)} • {it.city}) — {type_ar(it.type)} — {days}'
        f'{deps}</div>',
        unsafe_allow_html=True,
    )
