"""حفظ حالة المتابعة (جديد / تم التواصل / مهتم / مرفوض) وملاحظات كل فرصة في Google Sheets.

الإعداد (مرة واحدة) في Streamlit Secrets:
    GSHEET_ID = "معرّف الجدول من رابطه"
    [gcp_service_account]   # محتوى ملف JSON الخاص بحساب الخدمة
    type = "service_account"
    ...
ثم شارك الجدول مع client_email الموجود في حساب الخدمة بصلاحية Editor.
لا تُحفظ في الجدول سوى المفتاح والحالة والملاحظة والتاريخ، ولا بيانات الشركات.
"""
import hashlib
import os
from datetime import datetime, timedelta, timezone

SHEET_TAB = "Leads_Status"
HEADER = ["key", "status", "note", "updated"]
STATUSES = ["new", "contacted", "interested", "rejected"]


def lead_key(url, project) -> str:
    raw = f"{str(url or '').strip()}|{str(project or '').strip()}"
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:12]


def _config():
    sheet_id = os.getenv("GSHEET_ID", "")
    info = None
    try:
        import streamlit as st

        sheet_id = sheet_id or str(st.secrets.get("GSHEET_ID", ""))
        if "gcp_service_account" in st.secrets:
            info = dict(st.secrets["gcp_service_account"])
    except Exception:
        pass
    return sheet_id.strip(), info


def is_configured() -> bool:
    sheet_id, info = _config()
    return bool(sheet_id and info and info.get("client_email") and info.get("private_key"))


def _worksheet():
    import gspread
    from google.oauth2.service_account import Credentials

    sheet_id, info = _config()
    creds = Credentials.from_service_account_info(
        info, scopes=["https://www.googleapis.com/auth/spreadsheets"]
    )
    book = gspread.authorize(creds).open_by_key(sheet_id)
    try:
        ws = book.worksheet(SHEET_TAB)
    except gspread.WorksheetNotFound:
        ws = book.add_worksheet(SHEET_TAB, rows=1000, cols=len(HEADER))
        ws.update([HEADER], "A1")
    return ws


def load_status(ws=None) -> dict:
    """{key: {status, note, updated}}"""
    ws = ws or _worksheet()
    out = {}
    for row in ws.get_all_records():
        k = str(row.get("key", "")).strip()
        if k:
            out[k] = {
                "status": str(row.get("status", "new")) or "new",
                "note": str(row.get("note", "")),
                "updated": str(row.get("updated", "")),
            }
    return out


def save_status(updates: dict, ws=None) -> int:
    """يحدّث/يضيف الصفوف المتغيرة فقط. updates: {key: {status, note}}. يرجع عدد الصفوف المحفوظة."""
    if not updates:
        return 0
    ws = ws or _worksheet()
    now = datetime.now(timezone(timedelta(hours=3))).strftime("%Y-%m-%d %H:%M")
    values = ws.get_all_values()
    index = {r[0]: i + 1 for i, r in enumerate(values) if r and i > 0}
    new_rows, batch = [], []
    for key, v in updates.items():
        row = [key, v.get("status", "new"), v.get("note", ""), now]
        if key in index:
            batch.append({"range": f"A{index[key]}:D{index[key]}", "values": [row]})
        else:
            new_rows.append(row)
    if batch:
        ws.batch_update(batch)
    if new_rows:
        ws.append_rows(new_rows, value_input_option="RAW")
    return len(updates)
