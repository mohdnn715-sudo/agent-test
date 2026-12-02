from datetime import date, timedelta
import html
import json
import os
import re
import pandas as pd
import streamlit as st
from main import run_lead_generation, get_excel_path_for_lang
import email_notifier

# ملاحظة: لأفضل نتيجة أنشئ الملف .streamlit/config.toml بجانب المشروع:
#   [theme]
#   base = "light"
#   primaryColor = "#be185d"
#   backgroundColor = "#fdf2f8"
#   secondaryBackgroundColor = "#fbe1ec"
#   textColor = "#2b1a25"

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
        "quick_add_lbl": "إدراج كلمة سريعة",
        "quick_add_btn": "إدراج",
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
        "no_query_err": "اكتب عبارة بحث واحدة على الأقل في حقل البحث المفتوح.",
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
        "quick_add_lbl": "Quick Keyword Insert",
        "quick_add_btn": "Insert",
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
        "no_query_err": "Enter at least one search query in the open search field.",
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
    pattern = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+\$")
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


if "ui_lang" not in st.session_state:
    st.session_state.ui_lang = "ar"
if "open_search_query" not in st.session_state:
    st.session_state.open_search_query = "محطات الطاقة والوقود ومراكز الصيانة والمغاسل الأوتوماتيكية"
if "recipient_email_input" not in st.session_state:
    st.session_state.recipient_email_input = ""

st.set_page_config(
    page_title="Leads Agent",
    page_icon="✦",
    layout="wide",
    initial_sidebar_state="expanded",
)

lang = st.session_state.ui_lang
t = UI_TEXT[lang]
is_rtl = lang == "ar"
