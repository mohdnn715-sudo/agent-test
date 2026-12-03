from datetime import date, timedelta
import html
import json
import os
import re
import traceback
from urllib.parse import urlparse
import pandas as pd
import streamlit as st

st.set_page_config(
    page_title="وكيل الفرص • Leads Agent",
    page_icon="✦",
    layout="wide",
    initial_sidebar_state="expanded",
)

SOURCES_FILE = "custom_sources.json"

DEFAULT_SOURCES = [
    {
        "id": "general_web",
        "name_ar": "البحث العام في الويب",
        "name_en": "Open Web Search",
        "site_filter": "",
        "keywords_ar": "",
        "keywords_en": "",
        "enabled": True,
    },
    {
        "id": "etimad",
        "name_ar": "منصة اعتماد (etimad.sa)",
        "name_en": "Etimad Platform (etimad.sa)",
        "site_filter": "site:etimad.sa",
        "keywords_ar": "",
        "keywords_en": "",
        "enabled": True,
    },
    {
        "id": "linkedin",
        "name_ar": "لينكدإن (LinkedIn)",
        "name_en": "LinkedIn Posts",
        "site_filter": "site:linkedin.com/posts",
        "keywords_ar": "",
        "keywords_en": "",
        "enabled": True,
    },
    {
        "id": "biz_news",
        "name_ar": "الصحف الاقتصادية",
        "name_en": "Business & Financial News",
        "site_filter": "(site:argaam.com OR site:maaal.com OR site:aleqt.com OR site:meed.com)",
        "keywords_ar": "",
        "keywords_en": "",
        "enabled": True,
    },
]

UI_TEXT = {
    "ar": {
        "eyebrow": "وكيل الفرص • ذكاء الأعمال B2B",
        "hero_title": "اعثر على الفرص والمشاريع وبيانات الشركات بذكاء وسرعة",
        "hero_sub": "مساحة عمل مفتوحة البحث مع وكيل الفرص لاستكشاف المشاريع والمناقصات، فحص مواقع الشركات واستخراج الجوالات والإيميلات، ورصد الفروع عبر خرائط جوجل وتصديرها إلى Excel.",
        "sidebar_title": "إعدادات البحث",
        "sources_sec": "المصادر المستهدفة",
        "search_sec": "معايير البحث المفتوحة",
        "open_query_lbl": "عبارة البحث والقطاعات (اكتب بحرية)",
        "open_query_ph": "اكتب أي مجال أو كلمات مفتاحية، مثال: محطات وقود ومغاسل سيارات أو شواحن كهربائية",
        "keywords_lbl": "الكلمات المفتاحية",
        "keywords_ph": "اكتب كلمة مفتاحية ثم اضغط أوكي",
        "custom_sources_lbl": "المصادر (رابط بوست أو فيديو أو منصة)",
        "custom_sources_ph": "مثال: tiktok.com أو linkedin.com/posts أو رابط محدد",
        "ok_btn": "أوكي",
        "search_scope_lbl": "نطاق البحث",
        "search_scope_opts": ["العنوان والوصف", "النص الكامل", "مطابقة دقيقة"],
        "location_lbl": "النطاق الجغرافي (مدينة أو دولة)",
        "location_ph": "مثال: السعودية، جدة، الرياض",
        "date_from_lbl": "من تاريخ",
        "date_to_lbl": "إلى تاريخ",
        "enrich_sec": "أدوات الإثراء والإرسال",
        "use_web": "فحص مواقع الشركات واستخراج الهواتف والإيميلات",
        "use_maps": "جلب الفروع والمواقع الفعلية من خرائط جوجل",
        "send_mail": "إرسال التقرير بالبريد الإلكتروني بعد الانتهاء",
        "recipient_email_lbl": "البريد الإلكتروني للمستلمين (أكثر من إيميل بفاصلة)",
        "recipient_email_ph": "user1@domain.com, user2@domain.com، user3@domain.com",
        "recipients_count": "عدد المستلمين المعتمدين: {count}",
        "invalid_email_err": "تحقق من صيغة البريد الإلكتروني؛ يوجد إيميل غير صحيح أو لا يوجد بريد صالح.",
        "email_sent_ok": "تم إرسال التقرير إلى {count} بريد إلكتروني: {emails}",
        "email_sent_warn": "تعذر إرسال البريد الإلكتروني؛ تحقق من إعدادات EMAIL_SENDER و EMAIL_APP_PASSWORD في ملف .env أو Secrets.",
        "run_btn": "تشغيل وكيل الفرص",
        "add_src_tab": "إدارة وإضافة المصادر",
        "new_src_name": "اسم المصدر الجديد",
        "new_src_name_ph": "مثال: دليل المقاولات أو بوابة مناقصات",
        "new_src_site": "نطاق الموقع site: (اختياري)",
        "new_src_site_ph": "مثال: site:example.com أو اتركه فارغاً للبحث المفتوح",
        "new_src_kw": "كلمات إضافية للمصدر (اختياري)",
        "new_src_kw_ph": "مثال: مشروع أو مناقصة أو ترسية",
        "save_src_btn": "حفظ المصدر",
        "src_saved": "تم حفظ المصدر الجديد بنجاح.",
        "src_name_err": "يرجى إدخال اسم المصدر أولاً.",
        "delete_src": "حذف",
        "m_total": "إجمالي الفرص المسجلة",
        "m_companies": "شيتات الشركات",
        "m_sources": "المصادر المفعّلة",
        "m_range": "نطاق التاريخ",
        "download_btn": "تحميل ملف Excel",
        "tab_all": "جميع الفرص (All_Leads)",
        "tab_company": "تفاصيل كل شركة",
        "select_comp": "اختر الشركة من القائمة المنسدلة",
        "no_src_err": "اختر مصدراً واحداً على الأقل قبل التشغيل.",
        "no_query_err": "اكتب عبارة بحث أو كلمة مفتاحية واحدة على الأقل.",
        "running": "جاري تشغيل وكيل الفرص والبحث والتحليل...",
        "done_new": "تم استخراج {n} فرصة جديدة. الإجمالي الحالي: {tot}",
        "no_new": "لم يتم العثور على فرص جديدة مطابقة لمعايير البحث والتاريخ المحددة.",
        "excel_locked": "يرجى إغلاق ملف Excel المفتوح في برنامج Excel ثم إعادة المحاولة.",
        "no_excel": "لا توجد بيانات محفوظة لهذه اللغة بعد. حدد معاييرك وشغّل وكيل الفرص.",
        "results_title": "النتائج",
        "empty_title": "لا توجد نتائج بعد",
        "add_new_source": "إضافة مصدر جديد",
        "current_sources": "المصادر الحالية",
        "pills": ["فحص مواقع الشركات", "خرائط جوجل", "تصدير Excel"],
    },
    "en": {
        "eyebrow": "LEADS AGENT • B2B INTELLIGENCE",
        "hero_title": "Discover projects, leads, and verified company contacts faster",
        "hero_sub": "An open-ended workspace powered by Leads Agent to find opportunities, scrape company websites for phones & emails, map branches via Google Maps, and export to Excel.",
        "sidebar_title": "Search Settings",
        "sources_sec": "Target Sources",
        "search_sec": "Open Search Criteria",
        "open_query_lbl": "Search Query & Sectors (Free Text)",
        "open_query_ph": "Type any sector or keywords freely, e.g., fuel stations car wash or EV charging infrastructure",
        "keywords_lbl": "Keywords",
        "keywords_ph": "Type a keyword and press OK",
        "custom_sources_lbl": "Sources (Post/Video URL or Platform)",
        "custom_sources_ph": "e.g. tiktok.com, linkedin.com/posts, or direct URL",
        "ok_btn": "OK",
        "search_scope_lbl": "Search Scope",
        "search_scope_opts": ["Title & Snippet", "Full Content", "Exact Match"],
        "location_lbl": "Location (City or Country)",
        "location_ph": "e.g., Saudi Arabia, Riyadh, Jeddah",
        "date_from_lbl": "From Date",
        "date_to_lbl": "To Date",
        "enrich_sec": "Enrichment & Delivery",
        "use_web": "Scrape company websites for phones & emails",
        "use_maps": "Fetch real branches & locations from Google Maps",
        "send_mail": "Send report via email upon completion",
        "recipient_email_lbl": "Recipient Emails (comma-separated)",
        "recipient_email_ph": "user1@domain.com, user2@domain.com, user3@domain.com",
        "recipients_count": "Valid recipients: {count}",
        "invalid_email_err": "Please check email formatting; one or more addresses are invalid or missing.",
        "email_sent_ok": "Report sent to {count} email(s): {emails}",
        "email_sent_warn": "Could not send email; check EMAIL_SENDER and EMAIL_APP_PASSWORD in .env or Secrets.",
        "run_btn": "Run Leads Agent",
        "add_src_tab": "Manage & Add Sources",
        "new_src_name": "New Source Name",
        "new_src_name_ph": "e.g., Tenders Portal or Industry Directory",
        "new_src_site": "Site Filter site: (optional)",
        "new_src_site_ph": "e.g., site:example.com or leave blank for open web",
        "new_src_kw": "Additional Keywords (optional)",
        "new_src_kw_ph": "e.g., project tender contract",
        "save_src_btn": "Save Source",
        "src_saved": "New source saved successfully.",
        "src_name_err": "Please enter a source name first.",
        "delete_src": "Delete",
        "m_total": "Total Recorded Leads",
        "m_companies": "Company Sheets",
        "m_sources": "Enabled Sources",
        "m_range": "Date Range",
        "download_btn": "Download Excel",
        "tab_all": "All Leads (All_Leads)",
        "tab_company": "Company Deep-Dive",
        "select_comp": "Select a company from the dropdown",
        "no_src_err": "Select at least one source before running.",
        "no_query_err": "Enter at least one search query or keyword.",
        "running": "Running Leads Agent, searching sources & enriching companies...",
        "done_new": "Extracted {n} new leads. Total recorded: {tot}",
        "no_new": "No new leads matched your open search query and date range.",
        "excel_locked": "Please close the open Excel file in Excel and try again.",
        "no_excel": "No Excel dataset exists for this language yet. Configure your search and run Leads Agent.",
        "results_title": "Results",
        "empty_title": "No results yet",
        "add_new_source": "Add a new source",
        "current_sources": "Current sources",
        "pills": ["Website scraping", "Google Maps", "Excel export"],
    },
}

BRAND_NAME = {"ar": "وكيل الفرص", "en": "Leads Agent"}

_SVG_OPEN = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'
ICONS = {
    "leads": _SVG_OPEN + '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="4.5"/><circle cx="12" cy="12" r="1" fill="currentColor"/></svg>',
    "companies": _SVG_OPEN + '<rect x="5" y="3" width="14" height="18" rx="2"/><path d="M9 7h2M13 7h2M9 11h2M13 11h2M10 21v-4h4v4"/></svg>',
    "sources": _SVG_OPEN + '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18"/></svg>',
    "calendar": _SVG_OPEN + '<rect x="3.5" y="5" width="17" height="15" rx="2.5"/><path d="M3.5 10h17M8 3v4M16 3v4"/></svg>',
    "search": _SVG_OPEN + '<circle cx="11" cy="11" r="6.5"/><path d="M20 20l-4-4"/></svg>',
}


def kpi_card(icon: str, label: str, value, small: bool = False) -> str:
    value_cls = "kpi-value sm" if small else "kpi-value"
    return (
        f'<div class="kpi"><div class="kpi-icon">{ICONS[icon]}</div>'
        f'<div class="kpi-body"><div class="kpi-label">{html.escape(str(label))}</div>'
        f'<div class="{value_cls}">{html.escape(str(value))}</div></div></div>'
    )


def empty_state(title: str, sub: str) -> str:
    return (
        f'<div class="empty"><div class="empty-icon">{ICONS["search"]}</div>'
        f'<div class="empty-title">{html.escape(str(title))}</div><div class="empty-sub">{html.escape(str(sub))}</div></div>'
    )


def parse_emails(raw_emails: str) -> tuple[list[str], list[str]]:
    raw_items = [p.strip() for p in re.split(r"[,،;\n]+", raw_emails or "") if p.strip()]
    pattern = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    valid: list[str] = []
    invalid: list[str] = []
    for item in raw_items:
        lowered = item.lower()
        if pattern.match(lowered):
            if lowered not in valid:
                valid.append(lowered)
        else:
            invalid.append(item)
    return valid, invalid


def dispatch_custom_email(
    excel_path: str,
    recipients: list[str],
    niche: str,
    location: str,
    lang: str,
    new_count: int,
    total_count: int,
) -> bool:
    if lang == "en":
        subject = f"Leads Agent Report — {niche} ({location})"
        summary = (
            f"Leads Agent discovery completed for ({niche}) in ({location}).\n"
            f"New leads: {new_count} | Total in workbook: {total_count}"
        )
    else:
        subject = f"تقرير وكيل الفرص — {niche} ({location})"
        summary = (
            f"أنهى وكيل الفرص رصد الفرص لمجال ({niche}) في ({location}).\n"
            f"فرص جديدة: {new_count} | الإجمالي في الملف: {total_count}"
        )
    return email_notifier.send_leads_email(
        excel_path=excel_path,
        summary_text=summary,
        recipients=recipients,
        subject=subject,
    )


def load_sources() -> list[dict]:
    if os.path.exists(SOURCES_FILE):
        try:
            with open(SOURCES_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, list) and data:
                    return data
        except Exception:
            pass
    save_sources(DEFAULT_SOURCES)
    return list(DEFAULT_SOURCES)


def save_sources(sources: list[dict]) -> None:
    with open(SOURCES_FILE, "w", encoding="utf-8") as f:
        json.dump(sources, f, ensure_ascii=False, indent=2)


def _normalize_source_filter(raw_src: str) -> str:
    val = (raw_src or "").strip()
    if not val:
        return ""
    if val.lower().startswith("site:"):
        return val
    if val.startswith("http://") or val.startswith("https://"):
        parsed = urlparse(val)
        if parsed.netloc and parsed.path and parsed.path not in ("", "/"):
            return f'"{val}"'
        if parsed.netloc:
            return f"site:{parsed.netloc.lower().removeprefix('www.')}"
    cleaned_domain = val.lower().removeprefix("www.").strip("/")
    return f"site:{cleaned_domain}"


def _build_effective_query(base_query: str, keywords: list[str], scope_choice: str) -> str:
    parts = [p.strip() for p in [base_query] if p and p.strip()]
    for kw in keywords:
        k = kw.strip()
        if not k:
            continue
        if "دقيقة" in scope_choice or "Exact" in scope_choice:
            parts.append(f'"{k}"')
        else:
            parts.append(k)
    return " ".join(parts).strip()


try:
    from main import run_lead_generation, get_excel_path_for_lang
    import email_notifier
except Exception as imp_err:
    st.error("تعذر تحميل وحدات التشغيل الأساسية (main / email_notifier).")
    st.exception(imp_err)
    st.stop()

if "ui_lang" not in st.session_state:
    st.session_state.ui_lang = "ar"
if "open_search_query" not in st.session_state:
    st.session_state.open_search_query = "محطات الطاقة والوقود ومراكز الصيانة والمغاسل الأوتوماتيكية"
if "keywords_chips" not in st.session_state:
    st.session_state.keywords_chips = []
if "sources_chips" not in st.session_state:
    st.session_state.sources_chips = []
if "search_scope_val" not in st.session_state:
    st.session_state.search_scope_val = "العنوان والوصف"
if "recipient_email_input" not in st.session_state:
    st.session_state.recipient_email_input = ""


def _add_chip(state_key: str, input_key: str) -> None:
    val = (st.session_state.get(input_key) or "").strip()
    if val and val not in st.session_state[state_key]:
        st.session_state[state_key].append(val)
    st.session_state[input_key] = ""


def _remove_chip(state_key: str, item: str) -> None:
    if item in st.session_state[state_key]:
        st.session_state[state_key].remove(item)


lang = st.session_state.ui_lang
t = UI_TEXT[lang]
is_rtl = lang == "ar"

BASE_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Cairo:wght@400;500;600;700;800&family=Poppins:wght@400;500;600;700;800&display=swap');

:root {
  --bg: #fdf2f8;
  --sidebar-bg: #fdf2f8;
  --surface: #ffffff;
  --surface-2: #fbe1ec;
  --border: #f3cfe0;
  --border-strong: #e8b0cc;
  --text: #2b1a25;
  --text-2: #62495a;
  --muted: #86677a;
  --primary: #be185d;
  --primary-600: #be185d;
  --primary-700: #9d174d;
  --primary-800: #831843;
  --primary-100: #fce7f3;
  --primary-50: #fff1f7;
  --accent-line: #ec8fb9;
  --ring: rgba(190, 24, 93, 0.2);
  --radius-sm: 10px;
  --radius-md: 14px;
  --radius-lg: 22px;
  --shadow-sm: 0 1px 2px rgba(90, 20, 55, 0.05), 0 1px 3px rgba(90, 20, 55, 0.06);
  --shadow-md: 0 8px 18px rgba(90, 20, 55, 0.09);
  --shadow-lg: 0 6px 16px rgba(90, 20, 55, 0.10);
  --ls-tight: __LS_TIGHT__;
  --ls-wide: __LS_WIDE__;
}

html, body, .stApp {
  direction: __DIR__;
  text-align: __ALIGN__;
  font-family: __FONT__;
  background-color: var(--bg) !important;
  max-width: 100vw !important;
  overflow-x: hidden !important;
}
.stApp {
  background: var(--bg) !important;
  color: var(--text);
}
.stApp :where(p, label, li, h1, h2, h3, h4, h5, h6, th, td, button, input, textarea, a) {
  font-family: __FONT__;
}
.stApp :where(p, label, li, h1, h2, h3, h4, h5, h6, th, td) { color: var(--text); }
.stApp a { color: var(--primary-700); }
.stApp hr { border-color: var(--border) !important; margin: 1.1rem 0 !important; }
.stApp input, .stApp textarea { caret-color: var(--primary); }
::selection { background: var(--primary-100); color: var(--primary-700); }

* { scrollbar-width: thin; scrollbar-color: #f0b6d0 transparent; box-sizing: border-box; }
*::-webkit-scrollbar { width: 10px; height: 10px; }
*::-webkit-scrollbar-thumb {
  background: #f0b6d0; border-radius: 999px;
  border: 2px solid transparent; background-clip: content-box;
}

.block-container {
  padding-top: 2.2rem !important;
  padding-bottom: 4rem !important;
  max-width: 1360px;
}

header[data-testid="stHeader"] {
  background: transparent !important;
}
[data-testid="stToolbar"],
[data-testid="stAppToolbar"],
[data-testid="stHeaderActionElements"],
[data-testid="stDeployButton"],
[data-testid="stMainMenu"],
.stDeployButton,
#MainMenu,
footer,
.hero h1 a {
  display: none !important;
  visibility: hidden !important;
}

.stApp h1, .stApp h2, .stApp h3, .stApp h4, .hero h1, .hero p {
  font-family: __FONT__ !important;
}

/* Desktop sidebar layout */
@media (min-width: 769px) {
  section[data-testid="stSidebar"] {
    display: block !important;
    visibility: visible !important;
    background-color: var(--sidebar-bg) !important;
    background-image: none !important;
    border-inline-end: 1px solid var(--border) !important;
    min-width: 330px !important;
    max-width: 370px !important;
    overflow-x: hidden !important;
  }
}

section[data-testid="stSidebar"] > div,
section[data-testid="stSidebar"] div[data-testid="stVerticalBlock"] {
  background: transparent !important;
  gap: 0.75rem;
  min-width: 0 !important;
}
section[data-testid="stSidebar"] [data-testid="stHorizontalBlock"] {
  flex-wrap: wrap !important;
  gap: 0.5rem !important;
}
section[data-testid="stSidebar"] [data-testid="column"] {
  min-width: 0 !important;
  flex: 1 1 auto !important;
}
section[data-testid="stSidebar"] :where(p, label, span, div) {
  min-width: 0 !important;
  overflow-wrap: anywhere !important;
  word-break: break-word !important;
}
section[data-testid="stSidebar"] .stRadio > div {
  flex-wrap: wrap !important;
  gap: 6px !important;
}
section[data-testid="stSidebar"] .stRadio label,
section[data-testid="stSidebar"] .stCheckbox label {
  display: flex !important;
  align-items: center !important;
  gap: 8px !important;
  padding: 6px 10px !important;
  border-radius: 10px !important;
  background: transparent !important;
  transition: background-color 0.18s ease, color 0.18s ease, transform 0.18s ease !important;
  width: 100% !important;
}
section[data-testid="stSidebar"] .stRadio > div[role="radiogroup"] label {
  width: auto !important;
}
section[data-testid="stSidebar"] .stRadio label:hover,
section[data-testid="stSidebar"] .stCheckbox label:hover {
  background-color: var(--primary-100) !important;
}
section[data-testid="stSidebar"] .stRadio label:hover *,
section[data-testid="stSidebar"] .stCheckbox label:hover * {
  color: var(--primary-700) !important;
}

.brand { display: flex; align-items: center; gap: 11px; padding: 4px 0 14px; }
.brand-mark {
  flex: none; display: block;
  width: 36px; height: 36px; border-radius: 8px;
  background: var(--primary);
}
.brand-name { font-weight: 800; font-size: 1.15rem; letter-spacing: var(--ls-tight); color: var(--primary-700); }
.side-title { font-weight: 800; font-size: 1.12rem; margin: 4px 0 2px; color: var(--text); }
.side-label {
  display: flex; align-items: center; gap: 8px;
  font-size: 0.76rem; font-weight: 700; letter-spacing: var(--ls-wide);
  text-transform: uppercase; color: var(--primary-700) !important; margin: 6px 0 2px;
}
.side-label::after { content: ""; flex: 1; height: 1px; background: var(--border-strong); }
section[data-testid="stSidebar"] .stButton > button[kind^="primary"],
section[data-testid="stSidebar"] .stButton > button[data-testid^="stBaseButton-primary"] {
  min-height: 50px; font-size: 1.02rem; margin-top: 6px;
}
section[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] { text-align: __ALIGN__ !important; }
.side-title { display: block; width: 100%; text-align: __ALIGN__ !important; }

.hero {
  position: relative; overflow: hidden;
  background: var(--primary);
  border: none; border-radius: var(--radius-lg);
  padding: 36px 40px 32px; margin-bottom: 22px;
}
.eyebrow {
  position: relative; display: inline-flex; align-items: center; gap: 8px;
  background: rgba(255, 255, 255, 0.18); color: #ffffff !important;
  border: 1px solid rgba(255, 255, 255, 0.38); border-radius: 999px;
  font-size: 0.74rem; font-weight: 700; letter-spacing: var(--ls-wide);
  padding: 5px 13px; margin-bottom: 16px;
}
.eyebrow::before { content: ""; width: 6px; height: 6px; border-radius: 50%; background: #ffffff; }
.hero h1 {
  position: relative; margin: 0 0 12px; padding: 0;
  font-size: 2rem; font-weight: 800; line-height: 1.5;
  letter-spacing: var(--ls-tight);
  color: #ffffff !important; max-width: 780px;
}
.hero p {
  position: relative; margin: 0; font-size: 1rem; line-height: 1.9;
  color: rgba(255, 255, 255, 0.93) !important; max-width: 800px;
}
.pills { position: relative; display: flex; flex-wrap: wrap; gap: 8px; margin-top: 22px; }
.pill {
  display: inline-flex; align-items: center; gap: 7px;
  background: rgba(255, 255, 255, 0.18); border: 1px solid rgba(255, 255, 255, 0.38);
  border-radius: 999px; padding: 6px 14px;
  font-size: 0.8rem; font-weight: 600; color: #ffffff !important;
}
.pill::before { content: ""; width: 6px; height: 6px; border-radius: 50%; background: #ffffff; }

.kpi {
  position: relative; display: flex; align-items: center; gap: 14px;
  min-height: 84px; padding: 16px 18px;
  background: #ffffff;
  border: 1px solid var(--border);
  border-radius: var(--radius-md); box-shadow: var(--shadow-sm);
  transition: border-color 0.2s ease, box-shadow 0.2s ease, transform 0.2s ease;
}
.kpi:hover { border-color: var(--accent-line); box-shadow: var(--shadow-lg); transform: translateY(-2px); }
.kpi-icon {
  flex: none; width: 46px; height: 46px; border-radius: 14px;
  display: grid; place-items: center;
  background: var(--primary);
  color: #ffffff;
}
.kpi-icon svg { width: 21px; height: 21px; }
.kpi-label { font-size: 0.8rem; font-weight: 600; color: var(--muted) !important; margin-bottom: 3px; }
.kpi-value { font-size: 1.65rem; font-weight: 800; line-height: 1.25; color: var(--primary-700) !important; }
.kpi-value.sm { font-size: 0.95rem; font-weight: 700; direction: ltr; display: inline-block; color: var(--text) !important; }

.section-head { display: flex; align-items: center; gap: 10px; min-height: 40px; margin-top: 6px; }
.section-title { display: inline-flex; align-items: center; gap: 10px; font-size: 1.22rem; font-weight: 800; color: var(--text) !important; }
.section-title::before {
  content: ""; width: 5px; height: 1.2em; border-radius: 999px;
  background: var(--primary);
}
.section-title.sm { font-size: 1rem; }
.sub-head { margin: 24px 0 10px; }
.chip {
  display: inline-block; unicode-bidi: plaintext;
  background: var(--primary-100); color: var(--primary-700) !important;
  border: 1px solid #fbcfe8; border-radius: 999px;
  padding: 2px 11px; font-size: 0.74rem; font-weight: 600;
}

.stButton > button,
.stDownloadButton > button,
.stFormSubmitButton > button {
  min-height: 40px; border-radius: var(--radius-sm); font-weight: 600;
  background: #ffffff; color: var(--primary-700);
  border: 1px solid var(--accent-line); box-shadow: var(--shadow-sm);
  transition: all 0.18s ease;
}
.stButton > button p,
.stDownloadButton > button p,
.stFormSubmitButton > button p { color: inherit !important; font-weight: 600; }
.stButton > button:hover,
.stFormSubmitButton > button:hover {
  background: var(--primary-100); color: var(--primary-700);
  border-color: var(--accent-line); box-shadow: var(--shadow-md);
}
.stButton > button:focus-visible,
.stDownloadButton > button:focus-visible,
.stFormSubmitButton > button:focus-visible {
  outline: none; box-shadow: 0 0 0 3px var(--ring);
}

.stButton > button[kind^="primary"],
.stButton > button[data-testid^="stBaseButton-primary"],
.stFormSubmitButton > button[kind^="primary"],
.stFormSubmitButton > button[data-testid^="stBaseButton-primary"],
.stDownloadButton > button {
  background: var(--primary); color: #ffffff;
  border: 1px solid var(--primary);
}
.stButton > button[kind^="primary"]:hover,
.stButton > button[data-testid^="stBaseButton-primary"]:hover,
.stFormSubmitButton > button[kind^="primary"]:hover,
.stFormSubmitButton > button[data-testid^="stBaseButton-primary"]:hover,
.stDownloadButton > button:hover {
  background: var(--primary-800); color: #ffffff;
  border-color: var(--primary-800); transform: translateY(-1px);
}

div[data-baseweb="input"],
div[data-baseweb="textarea"],
div[data-baseweb="select"] > div {
  background-color: var(--surface) !important;
  border: 1px solid var(--border-strong) !important;
  border-radius: var(--radius-sm) !important;
  transition: border-color 0.18s ease, box-shadow 0.18s ease;
}
div[data-baseweb="input"] > div,
div[data-baseweb="input"] input,
div[data-baseweb="textarea"] > div,
div[data-baseweb="textarea"] textarea {
  background-color: transparent !important;
  border: none !important;
  color: var(--text) !important;
}
div[data-baseweb="input"]:hover,
div[data-baseweb="textarea"]:hover,
div[data-baseweb="select"] > div:hover { border-color: var(--accent-line) !important; }
div[data-baseweb="input"]:focus-within,
div[data-baseweb="textarea"]:focus-within,
div[data-baseweb="select"] > div:focus-within {
  border-color: var(--primary) !important;
  box-shadow: 0 0 0 3px var(--ring) !important;
}
.stApp label p { font-size: 0.86rem; font-weight: 600; color: var(--text-2) !important; }
div[data-testid="stCheckbox"] label p { font-size: 0.92rem; font-weight: 500; color: var(--text) !important; }

label[data-baseweb="checkbox"] > span:first-child {
  border-color: var(--border-strong) !important; border-radius: 6px !important;
}
label[data-baseweb="checkbox"]:has(input:checked) > span:first-child {
  background-color: var(--primary) !important; border-color: var(--primary) !important;
}
label[data-baseweb="radio"]:has(input:checked) > div:first-child {
  background-color: var(--primary) !important; border-color: var(--primary) !important;
}

div[data-baseweb="popover"] { font-family: __FONT__; }
div[data-baseweb="popover"] > div {
  border: 1px solid var(--border); border-radius: var(--radius-md);
  box-shadow: var(--shadow-md);
}
div[data-baseweb="popover"] li[role="option"] { margin: 2px 6px; border-radius: 10px !important; }
div[data-baseweb="popover"] li[aria-selected="true"] {
  background-color: var(--primary-100) !important; color: var(--primary-700) !important;
}
div[data-baseweb="popover"] li[aria-selected="true"] * { color: var(--primary-700) !important; }
div[data-baseweb="popover"] li[role="option"]:hover,
div[data-baseweb="popover"] li[role="option"]:hover * {
  background-color: var(--primary) !important; color: #ffffff !important;
}
div[data-baseweb="calendar"] { font-family: __FONT__; }
div[data-baseweb="calendar"] [aria-selected="true"] {
  background-color: var(--primary) !important; color: #ffffff !important;
}

[data-baseweb="tab-list"] {
  gap: 6px !important; padding: 5px !important;
  width: fit-content; max-width: 100%;
  background: var(--surface-2) !important;
  border-radius: 14px !important; border-bottom: none !important;
}
[data-baseweb="tab-highlight"],
[data-baseweb="tab-border"] { display: none !important; }
button[role="tab"] {
  height: auto !important; padding: 9px 18px !important;
  border: none !important; border-radius: 10px !important;
  background: transparent !important; color: var(--text-2) !important;
  transition: background-color 0.15s ease !important;
}
button[role="tab"] p,
button[role="tab"] div,
button[role="tab"] span { color: inherit !important; font-weight: 600; }
button[role="tab"][aria-selected="true"] {
  background: var(--primary) !important; color: #ffffff !important;
}
button[role="tab"]:hover,
button[role="tab"][aria-selected="true"]:hover {
  background: var(--primary-700) !important; color: #ffffff !important;
  border-radius: 10px !important;
}
[data-baseweb="tab-panel"] { padding-top: 18px !important; }

div[data-testid="stDataFrame"] {
  border: 1px solid var(--border-strong); border-radius: var(--radius-md);
  overflow: hidden; box-shadow: var(--shadow-sm);
  max-width: 100% !important;
}
div[data-testid="stAlert"] { border-radius: var(--radius-sm); }
div[data-testid="stAlert"]:has([data-testid="stAlertContentInfo"]) div[data-baseweb="notification"],
div[data-testid="stAlert"]:has([data-testid="stAlertContentSuccess"]) div[data-baseweb="notification"] {
  background-color: var(--primary-50) !important; border: 1px solid #fbcfe8 !important;
}
div[data-testid="stStatus"], details[data-testid="stExpander"] {
  background: var(--surface); border: 1px solid var(--border);
  border-radius: var(--radius-md);
}
div[data-testid="stForm"] {
  background: var(--surface); border: 1px solid var(--border);
  border-radius: var(--radius-md); padding: 22px;
  box-shadow: var(--shadow-sm);
}

.empty {
  text-align: center;
  background: #ffffff;
  border: 1px dashed #efb0cb; border-radius: var(--radius-lg);
  padding: 54px 24px;
}
.empty-icon {
  width: 58px; height: 58px; margin: 0 auto 14px; border-radius: 18px;
  display: grid; place-items: center;
  background: var(--primary); color: #ffffff;
}
.empty-icon svg { width: 26px; height: 26px; }
.empty-title { font-weight: 700; font-size: 1.08rem; margin-bottom: 6px; color: var(--text) !important; }
.empty-sub { max-width: 460px; margin: 0 auto; font-size: 0.92rem; line-height: 1.85; color: var(--muted) !important; }

.src-row {
  display: flex; align-items: center; justify-content: space-between; gap: 10px;
  min-height: 38px; padding: 6px 12px; margin-bottom: 4px;
  background: var(--primary-50); border: 1px solid var(--border-strong);
  border-radius: var(--radius-sm); box-shadow: var(--shadow-sm);
  transition: border-color 0.18s ease;
}
.src-row:hover { border-color: var(--accent-line); }
.src-name { font-weight: 600; font-size: 0.88rem; color: var(--text) !important; word-break: break-word; }

/* Mobile-only layout refinements */
@media (max-width: 768px) {
  html, body, .stApp, .main, [data-testid="stAppViewContainer"], [data-testid="stMain"], [data-testid="stHorizontalBlock"] {
    background-color: #fdf2f8 !important;
    background: #fdf2f8 !important;
    max-width: 100vw !important;
    overflow-x: hidden !important;
  }
  .block-container {
    padding: 1rem 0.85rem 3rem !important;
    max-width: 100% !important;
    width: 100% !important;
  }
  [data-testid="stHorizontalBlock"] {
    flex-wrap: wrap !important;
    gap: 0.65rem !important;
  }
  [data-testid="column"] {
    width: 100% !important;
    flex: 1 1 100% !important;
    min-width: 0 !important;
  }
  .hero {
    padding: 22px 18px 20px;
    border-radius: 18px;
    margin-bottom: 16px;
  }
  .hero h1 { font-size: 1.42rem; line-height: 1.45; }
  .hero p { font-size: 0.92rem; line-height: 1.75; }
  .pills { gap: 6px; margin-top: 14px; }
  .pill { font-size: 0.75rem; padding: 5px 11px; }
  .kpi { min-height: 74px; padding: 13px 14px; gap: 11px; }
  .kpi-icon { width: 40px; height: 40px; border-radius: 12px; }
  .kpi-value { font-size: 1.32rem; }
  .kpi-value.sm { font-size: 0.86rem; }
  .empty { padding: 34px 16px; border-radius: 18px; }
  .src-row { flex-wrap: wrap; padding: 10px 12px; }
  [data-baseweb="tab-list"] {
    width: 100% !important;
    display: flex !important;
    flex-wrap: nowrap !important;
    overflow-x: auto !important;
    -webkit-overflow-scrolling: touch;
  }
  button[role="tab"] {
    white-space: nowrap !important;
    padding: 8px 13px !important;
    font-size: 0.84rem !important;
  }
}
</style>
"""

try:
    from main import run_lead_generation, get_excel_path_for_lang
    import email_notifier
except Exception as imp_err:
    st.error("تعذر تحميل وحدات التشغيل الأساسية (main / email_notifier).")
    st.exception(imp_err)
    st.stop()

if "ui_lang" not in st.session_state:
    st.session_state.ui_lang = "ar"
if "open_search_query" not in st.session_state:
    st.session_state.open_search_query = "محطات الطاقة والوقود ومراكز الصيانة والمغاسل الأوتوماتيكية"
if "keywords_chips" not in st.session_state:
    st.session_state.keywords_chips = []
if "sources_chips" not in st.session_state:
    st.session_state.sources_chips = []
if "search_scope_val" not in st.session_state:
    st.session_state.search_scope_val = "العنوان والوصف"
if "recipient_email_input" not in st.session_state:
    st.session_state.recipient_email_input = ""


def _add_chip(state_key: str, input_key: str) -> None:
    val = (st.session_state.get(input_key) or "").strip()
    if val and val not in st.session_state[state_key]:
        st.session_state[state_key].append(val)
    st.session_state[input_key] = ""


def _remove_chip(state_key: str, item: str) -> None:
    if item in st.session_state[state_key]:
        st.session_state[state_key].remove(item)


lang = st.session_state.ui_lang
t = UI_TEXT[lang]
is_rtl = lang == "ar"

font_stack = "'Cairo', 'Poppins', sans-serif" if is_rtl else "'Poppins', 'Cairo', sans-serif"
css = (
    BASE_CSS.replace("__FONT__", font_stack)
    .replace("__DIR__", "rtl" if is_rtl else "ltr")
    .replace("__ALIGN__", "right" if is_rtl else "left")
    .replace("__LS_TIGHT__", "0" if is_rtl else "-0.02em")
    .replace("__LS_WIDE__", "0" if is_rtl else "0.08em")
)
st.markdown(css, unsafe_allow_html=True)

brand_slot = st.sidebar.empty()

lang_choice = st.sidebar.radio(
    "Language / اللغة",
    options=["العربية", "English"],
    index=0 if st.session_state.ui_lang == "ar" else 1,
    horizontal=True,
)
prev_lang = st.session_state.ui_lang
new_lang = "ar" if lang_choice == "العربية" else "en"
if new_lang != prev_lang:
    st.session_state.ui_lang = new_lang
    if new_lang == "en" and st.session_state.open_search_query == "محطات الطاقة والوقود ومراكز الصيانة والمغاسل الأوتوماتيكية":
        st.session_state.open_search_query = "fuel stations auto service centers automated car wash"
    elif new_lang == "ar" and st.session_state.open_search_query == "fuel stations auto service centers automated car wash":
        st.session_state.open_search_query = "محطات الطاقة والوقود ومراكز الصيانة والمغاسل الأوتوماتيكية"
    st.rerun()

lang = st.session_state.ui_lang
t = UI_TEXT[lang]
is_rtl = lang == "ar"
brand_slot.markdown(
    f'<div class="brand"><div class="brand-mark"></div><div class="brand-name">{BRAND_NAME[lang]}</div></div>',
    unsafe_allow_html=True,
)

excel_file = get_excel_path_for_lang(lang)
sources_list = load_sources()

pills_html = "".join(f'<span class="pill">{html.escape(p)}</span>' for p in t["pills"])
st.markdown(
    f'<div class="hero"><span class="eyebrow">{html.escape(t["eyebrow"])}</span>'
    f'<h1>{html.escape(t["hero_title"])}</h1><p>{html.escape(t["hero_sub"])}</p>'
    f'<div class="pills">{pills_html}</div></div>',
    unsafe_allow_html=True,
)

with st.sidebar:
    st.markdown(f'<div class="side-title">{html.escape(t["sidebar_title"])}</div>', unsafe_allow_html=True)

    st.markdown(f'<div class="side-label">{html.escape(t["sources_sec"])}</div>', unsafe_allow_html=True)
    active_sources = []
    for idx, src in enumerate(sources_list):
        src_title = src.get("name_ar") if lang == "ar" else src.get("name_en", src.get("name_ar"))
        checked = st.checkbox(
            src_title,
            value=bool(src.get("enabled", True)),
            key=f"src_chk_{src.get('id', idx)}_{lang}",
        )
        src["enabled"] = checked
        if checked:
            active_sources.append(src)

    st.divider()

    st.markdown(f'<div class="side-label">{html.escape(t["search_sec"])}</div>', unsafe_allow_html=True)
    st.session_state.open_search_query = st.text_area(
        t["open_query_lbl"],
        value=st.session_state.open_search_query,
        placeholder=t["open_query_ph"],
        height=90,
    )

    # Keywords: open input + OK button -> separate boxes below
    st.markdown(f"**{html.escape(t['keywords_lbl'])}**")
    kw_c1, kw_c2 = st.columns([3.4, 1.3])
    with kw_c1:
        st.text_input(
            t["keywords_lbl"],
            key="kw_open_input",
            label_visibility="collapsed",
            placeholder=t["keywords_ph"],
            on_change=_add_chip,
            args=("keywords_chips", "kw_open_input"),
        )
    with kw_c2:
        st.button(
            t["ok_btn"],
            key="kw_ok_btn",
            on_click=_add_chip,
            args=("keywords_chips", "kw_open_input"),
            use_container_width=True,
        )
    for idx, kw in enumerate(st.session_state.keywords_chips):
        r1, r2 = st.columns([5.2, 1])
        r1.markdown(
            f'<div class="src-row"><span class="src-name">{html.escape(kw)}</span></div>',
            unsafe_allow_html=True,
        )
        r2.button(
            "✕",
            key=f"del_kw_{idx}_{kw}",
            on_click=_remove_chip,
            args=("keywords_chips", kw),
        )

    # Sources: open input + OK button -> separate boxes below (e.g. specific post/video URL or platform)
    st.markdown(f"**{html.escape(t['custom_sources_lbl'])}**")
    src_c1, src_c2 = st.columns([3.4, 1.3])
    with src_c1:
        st.text_input(
            t["custom_sources_lbl"],
            key="src_open_input",
            label_visibility="collapsed",
            placeholder=t["custom_sources_ph"],
            on_change=_add_chip,
            args=("sources_chips", "src_open_input"),
        )
    with src_c2:
        st.button(
            t["ok_btn"],
            key="src_ok_btn",
            on_click=_add_chip,
            args=("sources_chips", "src_open_input"),
            use_container_width=True,
        )
    for idx, s_item in enumerate(st.session_state.sources_chips):
        r1, r2 = st.columns([5.2, 1])
        r1.markdown(
            f'<div class="src-row"><span class="src-name">{html.escape(s_item)}</span></div>',
            unsafe_allow_html=True,
        )
        r2.button(
            "✕",
            key=f"del_src_chip_{idx}_{s_item}",
            on_click=_remove_chip,
            args=("sources_chips", s_item),
        )

    scope_opts = t["search_scope_opts"]
    scope_idx = scope_opts.index(st.session_state.search_scope_val) if st.session_state.search_scope_val in scope_opts else 0
    st.session_state.search_scope_val = st.selectbox(
        t["search_scope_lbl"],
        options=scope_opts,
        index=scope_idx,
    )

    location = st.text_input(
        t["location_lbl"],
        value="السعودية" if lang == "ar" else "Saudi Arabia",
        placeholder=t["location_ph"],
    )

    today = date.today()
    d_col1, d_col2 = st.columns(2)
    date_from = d_col1.date_input(
        t["date_from_lbl"],
        value=today - timedelta(days=30),
        max_value=today,
    )
    date_to = d_col2.date_input(
        t["date_to_lbl"],
        value=today,
        min_value=date_from,
        max_value=today,
    )

    st.divider()

    st.markdown(f'<div class="side-label">{html.escape(t["enrich_sec"])}</div>', unsafe_allow_html=True)
    use_website = st.checkbox(t["use_web"], value=True)
    use_maps = st.checkbox(t["use_maps"], value=True)
    send_email_opt = st.checkbox(t["send_mail"], value=False)
    valid_recipients: list[str] = []
    invalid_recipients: list[str] = []
    if send_email_opt:
        st.session_state.recipient_email_input = st.text_input(
            t["recipient_email_lbl"],
            value=st.session_state.recipient_email_input,
            placeholder=t["recipient_email_ph"],
        )
        valid_recipients, invalid_recipients = parse_emails(st.session_state.recipient_email_input)
        if valid_recipients:
            st.caption(t["recipients_count"].format(count=len(valid_recipients)))

    run_clicked = st.button(t["run_btn"], type="primary", use_container_width=True)

for idx, custom_s in enumerate(st.session_state.sources_chips):
    s_filter = _normalize_source_filter(custom_s)
    if s_filter:
        active_sources.append({
            "id": f"chip_src_{idx}",
            "name_ar": custom_s,
            "name_en": custom_s,
            "site_filter": s_filter,
            "keywords_ar": "",
            "keywords_en": "",
            "enabled": True,
        })

final_niche = _build_effective_query(
    base_query=st.session_state.open_search_query,
    keywords=st.session_state.keywords_chips,
    scope_choice=st.session_state.search_scope_val,
)

if run_clicked:
    if not active_sources:
        st.error(t["no_src_err"])
    elif not final_niche:
        st.error(t["no_query_err"])
    elif send_email_opt and (invalid_recipients or not valid_recipients):
        st.error(t["invalid_email_err"])
    else:
        save_sources(sources_list)
        target_loc = location.strip() or ("السعودية" if lang == "ar" else "Saudi Arabia")
        with st.status(t["running"], expanded=True) as status:
            try:
                new_df, combined_df = run_lead_generation(
                    niche=final_niche,
                    location=target_loc,
                    active_sources=active_sources,
                    date_from=date_from,
                    date_to=date_to,
                    language=lang,
                    use_website_scraper=use_website,
                    use_google_maps=use_maps,
                    send_email=False,
                )
                new_cnt = len(new_df) if new_df is not None else 0
                tot_cnt = len(combined_df) if combined_df is not None else 0

                if send_email_opt and valid_recipients and os.path.exists(excel_file):
                    sent = dispatch_custom_email(
                        excel_path=excel_file,
                        recipients=valid_recipients,
                        niche=final_niche,
                        location=target_loc,
                        lang=lang,
                        new_count=new_cnt,
                        total_count=tot_cnt,
                    )
                    if sent:
                        st.success(
                            t["email_sent_ok"].format(
                                count=len(valid_recipients),
                                emails=", ".join(valid_recipients),
                            )
                        )
                    else:
                        st.warning(t["email_sent_warn"])

                if new_cnt > 0:
                    status.update(label=t["done_new"].format(n=new_cnt, tot=tot_cnt), state="complete")
                else:
                    status.update(label=t["no_new"], state="complete")
            except PermissionError:
                status.update(state="error")
                st.error(t["excel_locked"])
            except Exception as e:
                status.update(state="error")
                st.error("حدث خطأ أثناء تشغيل وكيل الفرص:")
                st.exception(e)
                st.code(traceback.format_exc())

st.markdown(f'<div class="section-head"><div class="section-title">{html.escape(t["results_title"])}</div></div>', unsafe_allow_html=True)

if os.path.exists(excel_file):
    try:
        xl = pd.ExcelFile(excel_file)
        all_df = pd.read_excel(excel_file, sheet_name="All_Leads") if "All_Leads" in xl.sheet_names else pd.DataFrame()
        company_sheets = [s for s in xl.sheet_names if s != "All_Leads"]

        k1, k2, k3, k4 = st.columns(4)
        with k1:
            st.markdown(kpi_card("leads", t["m_total"], len(all_df)), unsafe_allow_html=True)
        with k2:
            st.markdown(kpi_card("companies", t["m_companies"], len(company_sheets)), unsafe_allow_html=True)
        with k3:
            st.markdown(kpi_card("sources", t["m_sources"], len(active_sources)), unsafe_allow_html=True)
        with k4:
            st.markdown(
                kpi_card("calendar", t["m_range"], f"{date_from} -> {date_to}", small=True),
                unsafe_allow_html=True,
            )

        with open(excel_file, "rb") as f:
            st.download_button(
                label=t["download_btn"],
                data=f.read(),
                file_name=os.path.basename(excel_file),
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )

        tab_all, tab_comp, tab_src = st.tabs([t["tab_all"], t["tab_company"], t["add_src_tab"]])

        with tab_all:
            if not all_df.empty:
                url_col = "Source URL" if lang == "en" else "رابط المصدر"
                col_cfg = {}
                if url_col in all_df.columns:
                    col_cfg[url_col] = st.column_config.LinkColumn(url_col)
                st.dataframe(all_df, use_container_width=True, hide_index=True, column_config=col_cfg)
            else:
                st.markdown(empty_state(t["empty_title"], t["no_new"]), unsafe_allow_html=True)

        with tab_comp:
            if company_sheets:
                selected_comp = st.selectbox(t["select_comp"], options=company_sheets)
                if selected_comp:
                    comp_df = pd.read_excel(excel_file, sheet_name=selected_comp)
                    st.dataframe(comp_df, use_container_width=True, hide_index=True)
            else:
                st.markdown(empty_state(t["empty_title"], t["no_excel"]), unsafe_allow_html=True)

        with tab_src:
            st.markdown(f'<div class="section-head"><div class="section-title sm">{html.escape(t["add_new_source"])}</div></div>', unsafe_allow_html=True)
            with st.form("add_source_form", clear_on_submit=True):
                n_name = st.text_input(t["new_src_name"], placeholder=t["new_src_name_ph"])
                n_site = st.text_input(t["new_src_site"], placeholder=t["new_src_site_ph"])
                n_kw = st.text_input(t["new_src_kw"], placeholder=t["new_src_kw_ph"])
                submitted = st.form_submit_button(t["save_src_btn"], type="primary")
                if submitted:
                    if not n_name.strip():
                        st.error(t["src_name_err"])
                    else:
                        new_id = f"custom_{len(sources_list) + 1}_{int(date.today().toordinal())}"
                        sources_list.append(
                            {
                                "id": new_id,
                                "name_ar": n_name.strip(),
                                "name_en": n_name.strip(),
                                "site_filter": n_site.strip(),
                                "keywords_ar": n_kw.strip(),
                                "keywords_en": n_kw.strip(),
                                "enabled": True,
                            }
                        )
                        save_sources(sources_list)
                        st.success(t["src_saved"])
                        st.rerun()

            st.markdown(f'<div class="section-head sub-head"><div class="section-title sm">{html.escape(t["current_sources"])}</div></div>', unsafe_allow_html=True)
            for idx, src in enumerate(list(sources_list)):
                s_title = src.get("name_ar") if lang == "ar" else src.get("name_en", src.get("name_ar"))
                s_site = src.get("site_filter") or "Open Web"
                c_info, c_del = st.columns([5, 1])
                with c_info:
                    st.markdown(
                        f'<div class="src-row"><span class="src-name">{html.escape(s_title)}</span>'
                        f'<span class="chip">{html.escape(s_site)}</span></div>',
                        unsafe_allow_html=True,
                    )
                with c_del:
                    if st.button(t["delete_src"], key=f"del_src_{src.get('id', idx)}_{idx}", use_container_width=True):
                        sources_list.pop(idx)
                        save_sources(sources_list)
                        st.rerun()
    except Exception as e:
        st.error("تعذر قراءة ملف Excel أو عرض النتائج:")
        st.exception(e)
        st.code(traceback.format_exc())
else:
    st.markdown(empty_state(t["empty_title"], t["no_excel"]), unsafe_allow_html=True)
    _, tab_src_only = st.tabs([t["tab_all"], t["add_src_tab"]])
    with tab_src_only:
        with st.form("add_source_form_empty", clear_on_submit=True):
            n_name = st.text_input(t["new_src_name"], placeholder=t["new_src_name_ph"])
            n_site = st.text_input(t["new_src_site"], placeholder=t["new_src_site_ph"])
            n_kw = st.text_input(t["new_src_kw"], placeholder=t["new_src_kw_ph"])
            submitted = st.form_submit_button(t["save_src_btn"], type="primary")
            if submitted:
                if not n_name.strip():
                    st.error(t["src_name_err"])
                else:
                    new_id = f"custom_{len(sources_list) + 1}_{int(date.today().toordinal())}"
                    sources_list.append(
                        {
                            "id": new_id,
                            "name_ar": n_name.strip(),
                            "name_en": n_name.strip(),
                            "site_filter": n_site.strip(),
                            "keywords_ar": n_kw.strip(),
                            "keywords_en": n_kw.strip(),
                            "enabled": True,
                        }
                    )
                    save_sources(sources_list)
                    st.success(t["src_saved"])
                    st.rerun()
