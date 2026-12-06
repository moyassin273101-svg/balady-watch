"""Upload a certificate: preview on one side, extracted fields on the other."""
import uuid
from datetime import date
from pathlib import Path

import streamlit as st

from app import extractor
from app.models import Branch
from app.services.dashboard import LICENSE_TYPE_AR
from app.services.licenses import ExtractionError, create_from_extraction, uncertain_fields
from app.tenancy import current_tenant
from ui_common import db, show_error, show_exception, type_ar

UPLOAD_DIR = Path("uploads")
IMAGE_TYPES = {"png", "jpg", "jpeg", "webp", "gif"}

st.title("رفع شهادة ترخيص")

with db() as s:
    branches = {b.code: f"{b.name} ({b.code}) — {b.city or ''}" for b in
                s.query(Branch).filter_by(tenant_id=current_tenant())
                .order_by(Branch.code).all()}
if not branches:
    st.warning("مفيش فروع — شغّل seed أو import الأول")
    st.stop()

branch_code = st.selectbox("الفرع", list(branches), format_func=branches.get)
uploaded = st.file_uploader("ملف الشهادة (PDF أو صورة)", type=["pdf", *IMAGE_TYPES])

if uploaded and st.button("استخراج البيانات بالذكاء الاصطناعي", type="primary"):
    UPLOAD_DIR.mkdir(exist_ok=True)
    suffix = Path(uploaded.name).suffix.lower()
    saved = UPLOAD_DIR / f"{uuid.uuid4().hex}{suffix}"
    saved.write_bytes(uploaded.getvalue())
    with st.spinner("جاري قراءة الشهادة..."):
        try:
            data = extractor.extract(str(saved))
        except extractor.ExtractorError as e:
            show_error(str(e), e.detail)
            st.stop()
        except Exception as e:
            show_exception("تعذّر قراءة الشهادة — حاول تاني", e)
            st.stop()
    st.session_state["extraction"] = {"data": data, "path": str(saved),
                                      "name": uploaded.name, "branch": branch_code}

ext = st.session_state.get("extraction")
if not ext:
    st.stop()

data: dict = ext["data"]
unsure = uncertain_fields(data)
preview_col, form_col = st.columns(2)

with preview_col:
    st.subheader("الشهادة")
    if Path(ext["path"]).suffix.lower().lstrip(".") in IMAGE_TYPES:
        st.image(ext["path"], width="stretch")
    else:
        st.info(f"📄 {ext['name']} (PDF)")
    st.caption(f"المزوّد: {extractor.current_provider()}")
    conf = data.get("confidence")
    if conf is not None:
        st.caption(f"ثقة الاستخراج: {float(conf):.0%}")


def _date(value: object) -> date | None:
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        return None


def _field(key: str):
    """Wrap uncertain fields in a yellow container."""
    return st.container(key=f"uncertain_{key}") if key in unsure else st.container()


with form_col:
    st.subheader("البيانات المستخرجة")
    if unsure:
        st.caption("🟨 الحقول المظللة بالأصفر غير مؤكدة — راجعها قبل الحفظ")
    types = list(LICENSE_TYPE_AR)
    with _field("type"):
        lic_type = st.selectbox("نوع الترخيص", types, format_func=type_ar,
                                index=types.index(data["type"]) if data.get("type") in types else len(types) - 1)
    with _field("number"):
        number = st.text_input("رقم الترخيص", value=data.get("number") or "")
    with _field("issue_date"):
        issue = st.date_input("تاريخ الإصدار", value=_date(data.get("issue_date")),
                              min_value=date(1990, 1, 1), max_value=date(2100, 1, 1))
    with _field("expiry_date"):
        expiry = st.date_input("تاريخ الانتهاء", value=_date(data.get("expiry_date")),
                               min_value=date(1990, 1, 1), max_value=date(2100, 1, 1))
    st.caption(f"الفرع: {branches.get(ext['branch'], ext['branch'])}")

    if st.button("حفظ الترخيص", type="primary"):
        payload = {
            "type": lic_type,
            "number": number or None,
            "issue_date": issue.isoformat() if issue else None,
            "expiry_date": expiry.isoformat() if expiry else None,
        }
        with db() as s:
            branch = s.query(Branch).filter_by(tenant_id=current_tenant(),
                                               code=ext["branch"]).one()
            try:
                lic = create_from_extraction(s, branch, payload, source_file=ext["path"])
            except ExtractionError as e:
                st.error(str(e))
            else:
                st.success(f"✔ تم حفظ الترخيص — متبقي {lic.days_left()} يوم على الانتهاء")
                del st.session_state["extraction"]
