from datetime import date, timedelta
import html
import io
import json
import os
import re
import time
import traceback
import pandas as pd
import streamlit as st

# يتطلب Streamlit 1.41 أو أحدث (st.container(key=...)):  pip install -U streamlit

st.set_page_config(
    page_title="وكيل الفرص • Leads Agent",
    page_icon="✦",
    layout="wide",
    initial_sidebar_state="collapsed",
)

def _password_gate() -> None:
    """بوابة كلمة مرور اختيارية: تعمل فقط إذا ضُبط APP_PASSWORD في Secrets أو البيئة."""
    pw = os.getenv("APP_PASSWORD", "")
    if not pw:
        try:
            pw = str(st.secrets.get("APP_PASSWORD", ""))
        except Exception:
            pw = ""
    if not pw or st.session_state.get("authed"):
        return
    st.markdown("### 🔒 وكيل الفرص • Leads Agent")
    entered = st.text_input("كلمة المرور / Password", type="password")
    if entered:
        if entered == pw:
            st.session_state["authed"] = True
            st.rerun()
        st.error("كلمة المرور غير صحيحة / Wrong password")
    st.stop()


_password_gate()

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

DEFAULT_KEYWORDS = {
    "ar": ["محطات الطاقة والوقود", "مراكز الصيانة", "المغاسل الأوتوماتيكية"],
    "en": ["fuel stations", "auto service centers", "automated car wash"],
}

# منصات معروفة: يكتب المستخدم اسمها فقط (مثل: تيك توك) ويُحوَّل تلقائياً إلى فلتر site:
PLATFORMS = {
    "tiktok": ("TikTok", "تيك توك", "site:tiktok.com"),
    "instagram": ("Instagram", "إنستغرام", "site:instagram.com"),
    "x": ("X (Twitter)", "إكس (تويتر)", "(site:x.com OR site:twitter.com)"),
    "facebook": ("Facebook", "فيسبوك", "site:facebook.com"),
    "youtube": ("YouTube", "يوتيوب", "site:youtube.com"),
    "snapchat": ("Snapchat", "سناب شات", "site:snapchat.com"),
    "linkedin": ("LinkedIn Posts", "لينكدإن (LinkedIn)", "site:linkedin.com/posts"),
}
PLATFORM_ALIASES = {
    "tiktok": "tiktok", "tik tok": "tiktok", "تيك توك": "tiktok", "تيكتوك": "tiktok", "تك توك": "tiktok",
    "instagram": "instagram", "insta": "instagram", "انستقرام": "instagram", "انستجرام": "instagram",
    "انستغرام": "instagram", "إنستغرام": "instagram", "إنستجرام": "instagram",
    "x": "x", "twitter": "x", "تويتر": "x", "اكس": "x", "إكس": "x",
    "facebook": "facebook", "fb": "facebook", "فيسبوك": "facebook", "فيس بوك": "facebook",
    "youtube": "youtube", "يوتيوب": "youtube",
    "snapchat": "snapchat", "snap": "snapchat", "سناب": "snapchat", "سناب شات": "snapchat", "سناب تشات": "snapchat",
    "linkedin": "linkedin", "لينكدان": "linkedin", "لينكدإن": "linkedin", "لينكد ان": "linkedin", "لينكد إن": "linkedin",
}
DOMAIN_RE = re.compile(r"^(?:https?://)?(?:www\.)?((?:[a-z0-9-]+\.)+[a-z]{2,})(?:[/?#].*)?$", re.I)

UI_TEXT = {
    "ar": {
        "eyebrow": "وكيل الفرص • ذكاء الأعمال B2B",
        "hero_title": "اعثر على الفرص والمشاريع وبيانات الشركات بذكاء وسرعة",
        "hero_sub": "مساحة عمل مفتوحة البحث مع وكيل الفرص لاستكشاف المشاريع والمناقصات، فحص مواقع الشركات واستخراج الجوالات والإيميلات، ورصد الفروع عبر خرائط جوجل وتصديرها إلى Excel.",
        "menu_btn": "☰  تخصيص البحث",
        "close_menu_btn": "✕  إغلاق التخصيص",
        "sidebar_title": "تخصيص إعدادات البحث",
        "kw_sec": "الكلمات المفتاحية",
        "kw_help": "اكتب كلمة أو عبارة ثم اضغط Enter. يبحث الوكيل عن أيٍّ منها.",
        "kw_ph": "مثال: مغاسل سيارات",
        "kw_empty": "لم تُضف كلمات بعد.",
        "sources_sec": "المصادر المستهدفة",
        "src_help": "اكتب اسم منصة (مثل: تيك توك) أو رابط موقع ثم اضغط Enter.",
        "src_ph": "مثال: تيك توك أو example.com",
        "src_empty": "لا توجد مصادر. أضف مصدراً أو استعد الافتراضية.",
        "src_dup": "هذا المصدر موجود مسبقاً.",
        "restore_src": "استعادة المصادر الافتراضية",
        "add_btn": "إضافة",
        "view_last": "آخر تشغيل",
        "view_all": "السجل الكامل",
        "m_last": "فرص آخر تشغيل",
        "run_info": "كلمات البحث: {kw}  •  وقت التشغيل: {tm}",
        "legacy_note": "الملف الحالي لا يحتوي بيانات الجولات، فيُعرض السجل الكامل حتى تشغّل بحثاً جديداً.",
        "src_pin_btn": "تنزيل المصادر للتثبيت",
        "src_pin_help": "لتثبيت المصادر على Cloud: نزّل الملف وارفعه إلى GitHub بدل custom_sources.json.",
        "temp_note": "نزّل الملف بعد كل تشغيل: على Streamlit Cloud يُحذف عند إعادة تشغيل التطبيق.",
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
        "m_total": "إجمالي الفرص المسجلة",
        "m_companies": "شيتات الشركات",
        "m_sources": "المصادر المفعّلة",
        "m_range": "نطاق التاريخ",
        "download_btn": "تحميل ملف Excel",
        "tab_all": "جميع الفرص (All_Leads)",
        "tab_company": "تفاصيل كل شركة",
        "select_comp": "اختر الشركة من القائمة المنسدلة",
        "no_src_err": "أضف مصدراً واحداً على الأقل قبل التشغيل.",
        "no_query_err": "أضف كلمة مفتاحية واحدة على الأقل قبل التشغيل.",
        "running": "جاري تشغيل وكيل الفرص والبحث والتحليل...",
        "done_new": "تم استخراج {n} فرصة جديدة. الإجمالي الحالي: {tot}",
        "no_new": "لم يتم العثور على فرص جديدة مطابقة لمعايير البحث والتاريخ المحددة.",
        "excel_locked": "يرجى إغلاق ملف Excel المفتوح في برنامج Excel ثم إعادة المحاولة.",
        "no_excel": "حدّد الكلمات والمصادر من لوحة التخصيص ثم شغّل وكيل الفرص.",
        "results_title": "النتائج",
        "empty_title": "لا توجد نتائج بعد",
        "pills": ["فحص مواقع الشركات", "خرائط جوجل", "تصدير Excel"],
    },
    "en": {
        "eyebrow": "LEADS AGENT • B2B INTELLIGENCE",
        "hero_title": "Discover projects, leads, and verified company contacts faster",
        "hero_sub": "An open-ended workspace powered by Leads Agent to find opportunities, scrape company websites for phones & emails, map branches via Google Maps, and export to Excel.",
        "menu_btn": "☰  Customize Search",
        "close_menu_btn": "✕  Close Settings",
        "sidebar_title": "Customize Search Settings",
        "kw_sec": "Keywords",
        "kw_help": "Type a word or phrase and press Enter. The agent searches for any of them.",
        "kw_ph": "e.g., car wash",
        "kw_empty": "No keywords added yet.",
        "sources_sec": "Target Sources",
        "src_help": "Type a platform name (e.g., TikTok) or a website address, then press Enter.",
        "src_ph": "e.g., TikTok or example.com",
        "src_empty": "No sources. Add one or restore the defaults.",
        "src_dup": "This source already exists.",
        "restore_src": "Restore default sources",
        "add_btn": "Add",
        "view_last": "Last run",
        "view_all": "Full history",
        "m_last": "Last Run Leads",
        "run_info": "Keywords: {kw}  •  Run time: {tm}",
        "legacy_note": "The current file has no run data, so the full history is shown until you run a new search.",
        "src_pin_btn": "Download sources to pin",
        "src_pin_help": "To keep sources on Cloud: download the file and upload it to GitHub in place of custom_sources.json.",
        "temp_note": "Download the file after each run: on Streamlit Cloud it is deleted when the app restarts.",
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
        "m_total": "Total Recorded Leads",
        "m_companies": "Company Sheets",
        "m_sources": "Enabled Sources",
        "m_range": "Date Range",
        "download_btn": "Download Excel",
        "tab_all": "All Leads (All_Leads)",
        "tab_company": "Company Deep-Dive",
        "select_comp": "Select a company from the dropdown",
        "no_src_err": "Add at least one source before running.",
        "no_query_err": "Add at least one keyword before running.",
        "running": "Running Leads Agent, searching sources & enriching companies...",
        "done_new": "Extracted {n} new leads. Total recorded: {tot}",
        "no_new": "No new leads matched your keywords and date range.",
        "excel_locked": "Please close the open Excel file in Excel and try again.",
        "no_excel": "Choose keywords and sources in the settings panel, then run Leads Agent.",
        "results_title": "Results",
        "empty_title": "No results yet",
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
    value_html = html.escape(str(value)).replace("\n", "<br>")
    return (
        f'<div class="kpi"><div class="kpi-icon">{ICONS[icon]}</div>'
        f'<div class="kpi-body"><div class="kpi-label">{html.escape(str(label))}</div>'
        f'<div class="{value_cls}">{value_html}</div></div></div>'
    )


def empty_state(title: str, sub: str) -> str:
    return (
        f'<div class="empty"><div class="empty-icon">{ICONS["search"]}</div>'
        f'<div class="empty-title">{html.escape(str(title))}</div><div class="empty-sub">{html.escape(str(sub))}</div></div>'
    )


def md_escape(text: str) -> str:
    """يمنع Streamlit من تفسير رموز الماركداون داخل نص الأزرار."""
    return re.sub(r"([\\`*_~$:\[\]<>])", r"\\\1", str(text))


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


def parse_keywords(raw: str) -> list[str]:
    items = [p.strip().replace('"', "") for p in re.split(r"[,،;\n]+", raw or "")]
    return [p for p in items if p]


def build_niche(keywords: list[str]) -> str:
    """كل كلمة بين علامتي تنصيص، والفاصل OR: يطابق البحث أيّاً منها."""
    return " OR ".join(f'"{k}"' for k in keywords)


def build_source_from_text(raw: str, existing: list[dict]) -> dict | str | None:
    """يحوّل ما كتبه المستخدم إلى مصدر: منصة معروفة أو نطاق موقع أو اسم حر. يرجع "dup" إن كان مكرراً."""
    text = (raw or "").strip()
    if not text:
        return None
    low = text.lower()
    key = PLATFORM_ALIASES.get(low)
    keywords = ""
    if key:
        name_en, name_ar, site = PLATFORMS[key]
        slug = key
    elif low.startswith("site:") or low.startswith("("):
        name_en = name_ar = text
        site = text
        slug = "site"
    else:
        m = DOMAIN_RE.match(low)
        if m:
            domain = m.group(1)
            name_en = name_ar = domain
            site = f"site:{domain}"
            slug = re.sub(r"[^a-z0-9]+", "_", domain).strip("_")
        else:
            name_en = name_ar = text
            site = ""
            keywords = text
            slug = "open"

    for s in existing:
        same_site = site and (s.get("site_filter", "").lower() == site.lower())
        same_name = (not site) and (s.get("name_ar", "").lower() == name_ar.lower())
        if same_site or same_name:
            return "dup"

    return {
        "id": f"{slug}_{int(time.time() * 1000) % 10**9}",
        "name_ar": name_ar,
        "name_en": name_en,
        "site_filter": site,
        "keywords_ar": keywords,
        "keywords_en": keywords,
        "enabled": True,
    }


def source_label(src: dict, lang: str) -> str:
    title = src.get("name_ar") if lang == "ar" else src.get("name_en", src.get("name_ar"))
    title = str(title or "")
    sites = re.findall(r"site:([^\s)]+)", src.get("site_filter") or "")
    if len(sites) == 1 and sites[0].lower() not in title.lower():
        return f"{title}  ·  {sites[0]}"
    return title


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
                if isinstance(data, list):
                    return data
        except Exception:
            pass
    save_sources(DEFAULT_SOURCES)
    return [dict(s) for s in DEFAULT_SOURCES]


def save_sources(sources: list[dict]) -> None:
    with open(SOURCES_FILE, "w", encoding="utf-8") as f:
        json.dump(sources, f, ensure_ascii=False, indent=2)


try:
    from main import run_lead_generation, get_excel_path_for_lang, build_workbook_bytes, latest_run_rows, RUN_COLS, SCORE_COL
    import email_notifier
except Exception as imp_err:
    st.error("تعذر تحميل وحدات التشغيل الأساسية (main / email_notifier).")
    st.exception(imp_err)
    st.stop()

if "ui_lang" not in st.session_state:
    st.session_state.ui_lang = "ar"
if "keywords" not in st.session_state:
    st.session_state.keywords = list(DEFAULT_KEYWORDS["ar"])
if "recipient_email_input" not in st.session_state:
    st.session_state.recipient_email_input = ""
if "menu_open" not in st.session_state:
    st.session_state.menu_open = False
if "location_val" not in st.session_state:
    st.session_state.location_val = "السعودية"
if "date_from_val" not in st.session_state:
    st.session_state.date_from_val = date.today() - timedelta(days=30)
if "date_to_val" not in st.session_state:
    st.session_state.date_to_val = date.today()
if "use_website_val" not in st.session_state:
    st.session_state.use_website_val = True
if "use_maps_val" not in st.session_state:
    st.session_state.use_maps_val = True
if "send_email_val" not in st.session_state:
    st.session_state.send_email_val = False

lang = st.session_state.ui_lang
t = UI_TEXT[lang]
is_rtl = lang == "ar"

BASE_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Cairo:wght@400;500;600;700;800&family=Poppins:wght@400;500;600;700;800&display=swap');

:root {
  --bg: #fdf2f8;
  --surface: #ffffff;
  --surface-2: #fbe1ec;
  --border: #f3cfe0;
  --border-strong: #e8b0cc;
  --text: #2b1a25;
  --text-2: #62495a;
  --muted: #86677a;
  --primary: #be185d;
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
  --panel-w: 372px;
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
.stApp { background: var(--bg) !important; color: var(--text); }
.stApp :where(p, label, li, h1, h2, h3, h4, h5, h6, th, td, button, input, textarea, a) { font-family: __FONT__; }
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

.block-container { padding-top: 1.2rem !important; padding-bottom: 4rem !important; max-width: 1200px; }

section[data-testid="stSidebar"],
[data-testid="stSidebarCollapsedControl"],
[data-testid="collapsedControl"],
header[data-testid="stHeader"],
[data-testid="stDeployButton"],
[data-testid="stMainMenu"],
.stDeployButton,
#MainMenu,
footer,
.hero h1 a {
  display: none !important;
  visibility: hidden !important;
}

.stApp h1, .stApp h2, .stApp h3, .stApp h4, .hero h1, .hero p { font-family: __FONT__ !important; }

/* ---------- العلامة ---------- */
.brand { display: flex; align-items: center; gap: 10px; padding: 4px 0; }
.brand-mark { flex: none; display: block; width: 32px; height: 32px; border-radius: 8px; background: var(--primary); }
.brand-name { font-weight: 800; font-size: 1.12rem; letter-spacing: var(--ls-tight); color: var(--primary-700); }
.menu-open, .menu-closed { display: none; }

/* ---------- لوحة التخصيص (حاوية حقيقية بمفتاح) ---------- */
.st-key-settings_panel {
  background: #ffffff;
  border: 1px solid var(--border-strong);
  border-radius: var(--radius-lg);
  padding: 20px 20px 0;
  gap: 0.7rem !important;
}
.st-key-settings_panel .side-title { font-weight: 800; font-size: 1.15rem; margin: 0 0 4px; color: var(--primary-700); }
.side-label {
  display: flex; align-items: center; gap: 8px;
  font-size: 0.78rem; font-weight: 700; letter-spacing: var(--ls-wide);
  text-transform: uppercase; color: var(--primary-700) !important; margin: 14px 0 0;
}
.side-label::after { content: ""; flex: 1; height: 1px; background: var(--border-strong); }
.help { font-size: 0.8rem; line-height: 1.6; color: var(--muted) !important; margin: 2px 0 6px; }
.hint-empty { font-size: 0.84rem; color: var(--muted) !important; padding: 4px 2px; }

.st-key-settings_panel [data-testid="stMarkdownContainer"] { width: 100%; text-align: __ALIGN__ !important; }
.st-key-settings_panel .side-title, .st-key-settings_panel .help, .st-key-settings_panel .hint-empty { display: block; width: 100%; text-align: __ALIGN__ !important; }

/* ثبات صفوف الأعمدة داخل اللوحة على كل العروض */
.st-key-settings_panel [data-testid="stHorizontalBlock"],
.st-key-topbar [data-testid="stHorizontalBlock"] { flex-wrap: nowrap !important; align-items: center; gap: 0.5rem; }
.st-key-settings_panel [data-testid="stColumn"] { min-width: 0 !important; width: auto !important; }

/* نماذج الإضافة بلا إطار ولا تلميح Enter */
.st-key-settings_panel div[data-testid="stForm"] { border: none !important; padding: 0 !important; background: transparent !important; }
[data-testid="InputInstructions"] { display: none !important; }

/* ---------- مستطيلات الكلمات والمصادر ---------- */
.st-key-kw_list, .st-key-src_list { gap: 6px !important; }
.st-key-kw_list .stButton > button,
.st-key-src_list .stButton > button {
  width: 100%; min-height: 42px; padding: 6px 14px;
  justify-content: space-between !important; text-align: start;
  background: var(--primary-50); color: var(--primary-700);
  border: 1px solid var(--border-strong); border-radius: var(--radius-sm);
  box-shadow: none; transform: none;
}
.st-key-kw_list .stButton > button > div,
.st-key-src_list .stButton > button > div { flex: 1 1 auto !important; justify-content: flex-start !important; text-align: start !important; width: auto; }
.st-key-kw_list .stButton > button p,
.st-key-src_list .stButton > button p { text-align: start !important; font-weight: 600; word-break: break-word; }
.st-key-kw_list .stButton > button::after,
.st-key-src_list .stButton > button::after {
  content: "\\2715"; flex: none; margin-inline-start: 12px; font-size: 0.78rem; opacity: 0.75;
}
.st-key-kw_list .stButton > button:hover,
.st-key-src_list .stButton > button:hover {
  background: var(--primary) !important; color: #ffffff !important; border-color: var(--primary) !important;
  border-radius: var(--radius-sm) !important; transform: none !important;
}
.st-key-kw_list .stButton > button:hover p,
.st-key-src_list .stButton > button:hover p { color: #ffffff !important; }

.st-key-restore_src_btn .stButton > button, .st-key-restore_src_btn button {
  background: transparent !important; border: none !important; box-shadow: none !important;
  min-height: auto; padding: 0; font-size: 0.82rem; text-decoration: underline; color: var(--primary-700) !important;
  justify-content: flex-start !important;
}

.st-key-dl_sources button { background: #ffffff !important; color: var(--primary-700) !important; border: 1px solid var(--accent-line) !important; box-shadow: none !important; transform: none !important; }
.st-key-dl_sources button:hover { background: var(--primary) !important; color: #ffffff !important; border-color: var(--primary) !important; }

/* زر التشغيل ثابت أسفل اللوحة */
.st-key-run_btn { position: sticky; bottom: 0; z-index: 3; background: #ffffff; padding: 12px 0 18px; margin-top: 6px; border-top: 1px solid var(--border); }
.st-key-run_btn button { min-height: 48px; font-size: 1rem; }

/* تعليقات النتائج تتبع اتجاه اللغة */
[data-testid="stCaptionContainer"] { width: 100%; text-align: __ALIGN__ !important; }

/* ---------- Hero ---------- */
.hero {
  position: relative; overflow: hidden;
  background: var(--primary);
  border: none; border-radius: var(--radius-lg);
  padding: 32px 36px 28px; margin-bottom: 22px;
}
.eyebrow {
  position: relative; display: inline-flex; align-items: center; gap: 8px;
  background: rgba(255, 255, 255, 0.18); color: #ffffff !important;
  border: 1px solid rgba(255, 255, 255, 0.38); border-radius: 999px;
  font-size: 0.74rem; font-weight: 700; letter-spacing: var(--ls-wide);
  padding: 5px 13px; margin-bottom: 14px;
}
.eyebrow::before { content: ""; width: 6px; height: 6px; border-radius: 50%; background: #ffffff; }
.hero h1 {
  position: relative; margin: 0 0 12px; padding: 0;
  font-size: 1.9rem; font-weight: 800; line-height: 1.5;
  letter-spacing: var(--ls-tight);
  color: #ffffff !important; max-width: 780px;
}
.hero p { position: relative; margin: 0; font-size: 0.98rem; line-height: 1.85; color: rgba(255, 255, 255, 0.93) !important; max-width: 800px; }
.pills { position: relative; display: flex; flex-wrap: wrap; gap: 8px; margin-top: 20px; }
.pill {
  display: inline-flex; align-items: center; gap: 7px;
  background: rgba(255, 255, 255, 0.18); border: 1px solid rgba(255, 255, 255, 0.38);
  border-radius: 999px; padding: 6px 14px;
  font-size: 0.8rem; font-weight: 600; color: #ffffff !important;
}
.pill::before { content: ""; width: 6px; height: 6px; border-radius: 50%; background: #ffffff; }

/* ---------- المؤشرات ---------- */
.kpi {
  position: relative; display: flex; align-items: center; gap: 14px;
  min-height: 84px; padding: 16px 18px;
  background: #ffffff; border: 1px solid var(--border);
  border-radius: var(--radius-md); box-shadow: var(--shadow-sm);
  transition: border-color 0.2s ease, box-shadow 0.2s ease, transform 0.2s ease;
}
.kpi:hover { border-color: var(--accent-line); box-shadow: var(--shadow-lg); transform: translateY(-2px); }
.kpi-icon { flex: none; width: 46px; height: 46px; border-radius: 14px; display: grid; place-items: center; background: var(--primary); color: #ffffff; }
.kpi-icon svg { width: 21px; height: 21px; }
.kpi-body { min-width: 0; }
.kpi-label { font-size: 0.8rem; font-weight: 600; color: var(--muted) !important; margin-bottom: 3px; }
.kpi-value { font-size: 1.65rem; font-weight: 800; line-height: 1.25; color: var(--primary-700) !important; }
.kpi-value.sm { font-size: 0.9rem; font-weight: 700; line-height: 1.55; direction: ltr; display: inline-block; text-align: start; color: var(--text) !important; }

.section-head { display: flex; align-items: center; gap: 10px; min-height: 40px; margin-top: 6px; }
.section-title { display: inline-flex; align-items: center; gap: 10px; font-size: 1.22rem; font-weight: 800; color: var(--text) !important; }
.section-title::before { content: ""; width: 5px; height: 1.2em; border-radius: 999px; background: var(--primary); }

/* ---------- الأزرار ---------- */
.stButton > button,
.stDownloadButton > button,
.stFormSubmitButton > button {
  min-height: 40px; border-radius: var(--radius-sm); font-weight: 700;
  background: #ffffff; color: var(--primary-700);
  border: 1px solid var(--accent-line); box-shadow: var(--shadow-sm);
  transition: all 0.18s ease;
}
.stButton > button p, .stDownloadButton > button p, .stFormSubmitButton > button p { color: inherit !important; font-weight: 700; }
.stButton > button:hover, .stFormSubmitButton > button:hover { background: var(--primary-100); color: var(--primary-700); border-color: var(--accent-line); box-shadow: var(--shadow-md); }

.st-key-menu_toggle button {
  background: var(--primary) !important; color: #ffffff !important; border: 1px solid var(--primary) !important;
  width: auto !important; min-width: fit-content !important; padding: 6px 16px !important; border-radius: 10px !important;
}
.st-key-menu_toggle button:hover { background: var(--primary-800) !important; border-color: var(--primary-800) !important; color: #ffffff !important; }

.stButton > button[kind^="primary"],
.stButton > button[data-testid^="stBaseButton-primary"],
.stFormSubmitButton > button[kind^="primary"],
.stFormSubmitButton > button[data-testid^="stBaseButton-primary"],
.stDownloadButton > button { background: var(--primary); color: #ffffff; border: 1px solid var(--primary); }
.stButton > button[kind^="primary"]:hover,
.stButton > button[data-testid^="stBaseButton-primary"]:hover,
.stFormSubmitButton > button[kind^="primary"]:hover,
.stFormSubmitButton > button[data-testid^="stBaseButton-primary"]:hover,
.stDownloadButton > button:hover { background: var(--primary-800); color: #ffffff; border-color: var(--primary-800); transform: translateY(-1px); }

/* ---------- الحقول ---------- */
div[data-baseweb="input"], div[data-baseweb="textarea"], div[data-baseweb="select"] > div {
  background-color: var(--surface) !important;
  border: 1px solid var(--border-strong) !important;
  border-radius: var(--radius-sm) !important;
  transition: border-color 0.18s ease, box-shadow 0.18s ease;
}
div[data-baseweb="input"] > div, div[data-baseweb="input"] input,
div[data-baseweb="textarea"] > div, div[data-baseweb="textarea"] textarea {
  background-color: transparent !important; border: none !important; color: var(--text) !important;
}
div[data-baseweb="input"]:hover, div[data-baseweb="select"] > div:hover { border-color: var(--accent-line) !important; }
div[data-baseweb="input"]:focus-within, div[data-baseweb="textarea"]:focus-within, div[data-baseweb="select"] > div:focus-within {
  border-color: var(--primary) !important; box-shadow: 0 0 0 3px var(--ring) !important;
}
.stApp label p { font-size: 0.88rem; font-weight: 600; color: var(--text-2) !important; }
div[data-testid="stCheckbox"] label p { font-size: 0.94rem; font-weight: 500; color: var(--text) !important; }

label[data-baseweb="checkbox"] > span:first-child { border-color: var(--border-strong) !important; border-radius: 6px !important; }
label[data-baseweb="checkbox"]:has(input:checked) > span:first-child { background-color: var(--primary) !important; border-color: var(--primary) !important; }
label[data-baseweb="radio"]:has(input:checked) > div:first-child { background-color: var(--primary) !important; border-color: var(--primary) !important; }

/* القوائم المنسدلة: هوفر دائري ونص أبيض فوري */
div[data-baseweb="popover"] { font-family: __FONT__; }
div[data-baseweb="popover"] > div { border: 1px solid var(--border); border-radius: var(--radius-md); box-shadow: var(--shadow-md); }
div[data-baseweb="popover"] li[role="option"] { margin: 2px 6px; border-radius: 10px !important; }
div[data-baseweb="popover"] li[aria-selected="true"] { background-color: var(--primary-100) !important; }
div[data-baseweb="popover"] li[aria-selected="true"] * { color: var(--primary-700) !important; }
div[data-baseweb="popover"] li[role="option"]:hover,
div[data-baseweb="popover"] li[role="option"]:hover * { background-color: var(--primary) !important; color: #ffffff !important; }
div[data-baseweb="calendar"] [aria-selected="true"] { background-color: var(--primary) !important; color: #ffffff !important; }

/* ---------- التبويبات ---------- */
[role="tablist"] {
  gap: 6px !important; padding: 5px !important; width: fit-content; max-width: 100%;
  background: var(--surface-2) !important; border-radius: 14px !important; border-bottom: none !important;
}
[data-baseweb="tab-highlight"], [data-baseweb="tab-border"], .react-aria-SelectionIndicator { display: none !important; }
[role="tab"] {
  height: auto !important; padding: 9px 18px !important; border: none !important; border-radius: 10px !important;
  background: transparent !important; color: var(--text-2) !important; transition: none !important; cursor: pointer; display: flex; align-items: center;
}
[role="tab"] p, [role="tab"] div, [role="tab"] span { color: inherit !important; font-weight: 600; }
[role="tab"][aria-selected="true"] { background: var(--primary) !important; color: #ffffff !important; }
[role="tab"]:hover, [role="tab"][aria-selected="true"]:hover {
  background: var(--primary-700) !important; color: #ffffff !important; border-radius: 10px !important;
}
[role="tabpanel"] { padding-top: 18px !important; }

div[data-testid="stDataFrame"] { border: 1px solid var(--border-strong); border-radius: var(--radius-md); overflow: hidden; box-shadow: var(--shadow-sm); max-width: 100% !important; }

.empty { text-align: center; background: #ffffff; border: 1px dashed #efb0cb; border-radius: var(--radius-lg); padding: 50px 24px; }
.empty-icon { width: 58px; height: 58px; margin: 0 auto 14px; border-radius: 18px; display: grid; place-items: center; background: var(--primary); color: #ffffff; }
.empty-icon svg { width: 26px; height: 26px; }
.empty-title { font-weight: 700; font-size: 1.08rem; margin-bottom: 6px; color: var(--text) !important; }
.empty-sub { max-width: 460px; margin: 0 auto; font-size: 0.92rem; line-height: 1.85; color: var(--muted) !important; }

/* ============ الكمبيوتر: عمود جانبي ثابت ============ */
@media (min-width: 992px) {
  .block-container {
    margin-inline-start: var(--panel-w) !important;
    width: calc(100% - var(--panel-w)) !important;
    max-width: none !important;
    padding: 28px 36px 64px !important;
  }
  .block-container > div[data-testid="stVerticalBlock"] { max-width: 1180px; margin-inline: auto; }
  .st-key-topbar { display: none !important; }
  .st-key-settings_panel {
    position: fixed; inset-block: 0; inset-inline-start: 0; z-index: 50;
    width: var(--panel-w); height: 100vh; overflow-y: auto;
    border-radius: 0; border-width: 0; border-inline-end: 1px solid var(--border-strong);
    padding: 22px 20px 0;
  }
}

/* ============ الجوال والتابلت: درج قابل للفتح ============ */
@media (max-width: 991.98px) {
  .panel-brand { display: none !important; }
  .st-key-settings_panel { margin: 2px 0 18px; padding: 18px 16px 0; box-shadow: var(--shadow-md); }
  .stApp:has(.menu-closed) .st-key-settings_panel { display: none !important; }
  .st-key-topbar [data-testid="stColumn"] { min-width: 0 !important; width: auto !important; }
  .st-key-topbar [data-testid="stColumn"]:first-child { flex: 0 0 auto !important; }
  .st-key-topbar [data-testid="stColumn"]:last-child { flex: 1 1 0 !important; }
  .st-key-topbar .brand { justify-content: flex-end; }
  .block-container { padding: 0.85rem 0.85rem 3rem !important; max-width: 100% !important; }
  .hero { padding: 22px 18px 20px; border-radius: 18px; margin-bottom: 16px; }
  .hero h1 { font-size: 1.42rem; line-height: 1.45; }
  .hero p { font-size: 0.92rem; line-height: 1.75; }
  .pills { gap: 6px; margin-top: 14px; }
  .pill { font-size: 0.75rem; padding: 5px 11px; }
  .kpi { min-height: 74px; padding: 13px 14px; gap: 11px; }
  .kpi-icon { width: 40px; height: 40px; border-radius: 12px; }
  .kpi-value { font-size: 1.32rem; }
  .kpi-value.sm { font-size: 0.86rem; }
  .empty { padding: 34px 16px; border-radius: 18px; }
  [role="tablist"] { width: 100% !important; overflow-x: auto !important; -webkit-overflow-scrolling: touch; }
  [role="tab"] { white-space: nowrap !important; padding: 8px 13px !important; font-size: 0.84rem !important; }
}
</style>
"""

font_stack = "'Cairo', 'Poppins', sans-serif" if is_rtl else "'Poppins', 'Cairo', sans-serif"
css = (
    BASE_CSS.replace("__FONT__", font_stack)
    .replace("__DIR__", "rtl" if is_rtl else "ltr")
    .replace("__ALIGN__", "right" if is_rtl else "left")
    .replace("__LS_TIGHT__", "0" if is_rtl else "-0.02em")
    .replace("__LS_WIDE__", "0" if is_rtl else "0.08em")
)
st.markdown(css, unsafe_allow_html=True)

sources_list = load_sources()


def _toggle_menu() -> None:
    st.session_state.menu_open = not st.session_state.menu_open


def _on_run() -> None:
    # يُغلق الدرج على الجوال فوراً ليظهر التقدم والنتائج دون تمرير
    st.session_state.menu_open = False
    st.session_state.run_requested = True


# ---------- شريط الجوال العلوي (مخفي على الكمبيوتر) ----------
with st.container(key="topbar"):
    c_btn, c_brand = st.columns([1.4, 2.6])
    with c_btn:
        st.button(
            t["close_menu_btn"] if st.session_state.menu_open else t["menu_btn"],
            key="menu_toggle",
            on_click=_toggle_menu,
        )
    with c_brand:
        marker = "menu-open" if st.session_state.menu_open else "menu-closed"
        st.markdown(
            f'<div class="brand"><span class="{marker}"></span>'
            f'<div class="brand-mark"></div><div class="brand-name">{BRAND_NAME[lang]}</div></div>',
            unsafe_allow_html=True,
        )

# ---------- لوحة التخصيص: عمود جانبي على الكمبيوتر / درج على الجوال ----------
with st.container(key="settings_panel"):
    st.markdown(
        f'<div class="panel-brand brand"><div class="brand-mark"></div>'
        f'<div class="brand-name">{BRAND_NAME[lang]}</div></div>',
        unsafe_allow_html=True,
    )
    st.markdown(f'<div class="side-title">{html.escape(t["sidebar_title"])}</div>', unsafe_allow_html=True)

    lang_choice = st.radio(
        "Language / اللغة",
        options=["العربية", "English"],
        index=0 if st.session_state.ui_lang == "ar" else 1,
        horizontal=True,
        key="drawer_lang_radio",
    )
    new_lang = "ar" if lang_choice == "العربية" else "en"
    if new_lang != st.session_state.ui_lang:
        st.session_state.ui_lang = new_lang
        other = "ar" if new_lang == "en" else "en"
        if st.session_state.keywords == DEFAULT_KEYWORDS[other]:
            st.session_state.keywords = list(DEFAULT_KEYWORDS[new_lang])
        if new_lang == "en" and st.session_state.location_val == "السعودية":
            st.session_state.location_val = "Saudi Arabia"
        elif new_lang == "ar" and st.session_state.location_val == "Saudi Arabia":
            st.session_state.location_val = "السعودية"
        st.rerun()

    # ----- الكلمات المفتاحية -----
    st.markdown(f'<div class="side-label">{html.escape(t["kw_sec"])}</div>', unsafe_allow_html=True)
    st.markdown(f'<div class="help">{html.escape(t["kw_help"])}</div>', unsafe_allow_html=True)
    with st.form("kw_form", clear_on_submit=True):
        k_in, k_ok = st.columns([3.4, 1.3])
        kw_raw = k_in.text_input(t["kw_sec"], placeholder=t["kw_ph"], label_visibility="collapsed")
        kw_submit = k_ok.form_submit_button(t["add_btn"], use_container_width=True)
    if kw_submit:
        for kw in parse_keywords(kw_raw):
            if kw not in st.session_state.keywords:
                st.session_state.keywords.append(kw)
    with st.container(key="kw_list"):
        if not st.session_state.keywords:
            st.markdown(f'<div class="hint-empty">{html.escape(t["kw_empty"])}</div>', unsafe_allow_html=True)
        for i, kw in enumerate(list(st.session_state.keywords)):
            if st.button(md_escape(kw), key=f"kw_del_{i}", use_container_width=True):
                st.session_state.keywords.pop(i)
                st.rerun()

    # ----- المصادر -----
    st.markdown(f'<div class="side-label">{html.escape(t["sources_sec"])}</div>', unsafe_allow_html=True)
    st.markdown(f'<div class="help">{html.escape(t["src_help"])}</div>', unsafe_allow_html=True)
    with st.form("src_form", clear_on_submit=True):
        s_in, s_ok = st.columns([3.4, 1.3])
        src_raw = s_in.text_input(t["sources_sec"], placeholder=t["src_ph"], label_visibility="collapsed")
        src_submit = s_ok.form_submit_button(t["add_btn"], use_container_width=True)
    if src_submit:
        new_src = build_source_from_text(src_raw, sources_list)
        if new_src == "dup":
            st.warning(t["src_dup"])
        elif new_src:
            sources_list.append(new_src)
            save_sources(sources_list)
    with st.container(key="src_list"):
        if not sources_list:
            st.markdown(f'<div class="hint-empty">{html.escape(t["src_empty"])}</div>', unsafe_allow_html=True)
        for i, src in enumerate(list(sources_list)):
            if st.button(md_escape(source_label(src, lang)), key=f"src_del_{src.get('id', i)}_{i}", use_container_width=True):
                sources_list.pop(i)
                save_sources(sources_list)
                st.rerun()
    present_ids = {s.get("id") for s in sources_list}
    if any(d["id"] not in present_ids for d in DEFAULT_SOURCES):
        if st.button(t["restore_src"], key="restore_src_btn"):
            for d in DEFAULT_SOURCES:
                if d["id"] not in present_ids:
                    sources_list.append(dict(d))
            save_sources(sources_list)
            st.rerun()

    st.download_button(
        t["src_pin_btn"],
        data=json.dumps(sources_list, ensure_ascii=False, indent=2),
        file_name="custom_sources.json",
        mime="application/json",
        key="dl_sources",
        use_container_width=True,
    )
    st.markdown(f'<div class="help">{html.escape(t["src_pin_help"])}</div>', unsafe_allow_html=True)

    # ----- النطاق والتاريخ -----
    st.markdown('<div class="side-label">&nbsp;</div>', unsafe_allow_html=True)
    st.session_state.location_val = st.text_input(
        t["location_lbl"],
        value=st.session_state.location_val,
        placeholder=t["location_ph"],
        key="drawer_loc_input",
    )

    today = date.today()
    d_col1, d_col2 = st.columns(2)
    st.session_state.date_from_val = d_col1.date_input(
        t["date_from_lbl"],
        value=min(st.session_state.date_from_val, today),
        max_value=today,
        key="drawer_dfrom",
    )
    st.session_state.date_to_val = d_col2.date_input(
        t["date_to_lbl"],
        value=min(max(st.session_state.date_to_val, st.session_state.date_from_val), today),
        min_value=st.session_state.date_from_val,
        max_value=today,
        key="drawer_dto",
    )

    # ----- الإثراء والإرسال -----
    st.markdown(f'<div class="side-label">{html.escape(t["enrich_sec"])}</div>', unsafe_allow_html=True)
    st.session_state.use_website_val = st.checkbox(t["use_web"], value=st.session_state.use_website_val, key="drawer_web")
    st.session_state.use_maps_val = st.checkbox(t["use_maps"], value=st.session_state.use_maps_val, key="drawer_maps")
    st.session_state.send_email_val = st.checkbox(t["send_mail"], value=st.session_state.send_email_val, key="drawer_mail")

    if st.session_state.send_email_val:
        st.session_state.recipient_email_input = st.text_input(
            t["recipient_email_lbl"],
            value=st.session_state.recipient_email_input,
            placeholder=t["recipient_email_ph"],
            key="drawer_rec_input",
        )
        v_rec, _ = parse_emails(st.session_state.recipient_email_input)
        if v_rec:
            st.caption(t["recipients_count"].format(count=len(v_rec)))

    st.button(t["run_btn"], type="primary", key="run_btn", use_container_width=True, on_click=_on_run)

run_clicked = st.session_state.pop("run_requested", False)

active_sources = [s for s in sources_list if s.get("enabled", True)]
excel_file = get_excel_path_for_lang(lang)
date_from = st.session_state.date_from_val
date_to = st.session_state.date_to_val
location = st.session_state.location_val
use_website = st.session_state.use_website_val
use_maps = st.session_state.use_maps_val
send_email_opt = st.session_state.send_email_val
valid_recipients, invalid_recipients = parse_emails(st.session_state.recipient_email_input)

pills_html = "".join(f'<span class="pill">{html.escape(p)}</span>' for p in t["pills"])
st.markdown(
    f'<div class="hero"><span class="eyebrow">{html.escape(t["eyebrow"])}</span>'
    f'<h1>{html.escape(t["hero_title"])}</h1><p>{html.escape(t["hero_sub"])}</p>'
    f'<div class="pills">{pills_html}</div></div>',
    unsafe_allow_html=True,
)

keywords = list(st.session_state.keywords)
final_niche = build_niche(keywords)
display_niche = "، ".join(keywords) if is_rtl else ", ".join(keywords)

if run_clicked:
    if not active_sources:
        st.error(t["no_src_err"])
    elif not keywords:
        st.error(t["no_query_err"])
    elif send_email_opt and (invalid_recipients or not valid_recipients):
        st.error(t["invalid_email_err"])
    else:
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
                st.session_state.last_run_empty = new_cnt == 0
                st.session_state.results_view = "last"

                if send_email_opt and valid_recipients and os.path.exists(excel_file):
                    sent = dispatch_custom_email(
                        excel_path=excel_file,
                        recipients=valid_recipients,
                        niche=display_niche,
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


def link_columns(df: pd.DataFrame) -> dict:
    """روابط المصدر والموقع قابلة للنقر داخل الجدول."""
    cfg = {}
    for col in df.columns:
        if col in ("رابط المصدر", "Source URL", "رابط موقع الشركة", "Company Website"):
            cfg[col] = st.column_config.LinkColumn(col)
        elif col in ("درجة الجاهزية", "Readiness Score"):
            cfg[col] = st.column_config.ProgressColumn(col, min_value=0, max_value=100, format="%d")
    return cfg


if os.path.exists(excel_file):
    try:
        with open(excel_file, "rb") as f:
            file_bytes = f.read()
        xl_hist = pd.ExcelFile(io.BytesIO(file_bytes))
        hist_df = pd.read_excel(xl_hist, sheet_name="All_Leads", dtype=str) if "All_Leads" in xl_hist.sheet_names else pd.DataFrame()
        for _sc in SCORE_COL.values():
            if _sc in hist_df.columns:
                hist_df[_sc] = pd.to_numeric(hist_df[_sc], errors="coerce").fillna(0).astype(int)
        latest_df, has_run_info = latest_run_rows(hist_df, lang)

        # الافتراضي: نتائج آخر تشغيل فقط (كلمات البحث الحالية). السجل الكامل بمفتاح اختياري.
        showing_last = False
        if has_run_info:
            view_key = st.radio(
                t["results_title"],
                options=["last", "all"],
                format_func=lambda k: t["view_last"] if k == "last" else t["view_all"],
                horizontal=True,
                key="results_view",
                label_visibility="collapsed",
            )
            showing_last = view_key == "last"
        elif not hist_df.empty:
            st.caption(t["legacy_note"])

        if showing_last:
            view_df = hist_df.iloc[0:0] if st.session_state.get("last_run_empty") else latest_df
        else:
            view_df = hist_df

        view_bytes = file_bytes
        company_sheets: list[str] = []
        if not view_df.empty:
            if showing_last:
                view_bytes = build_workbook_bytes(view_df, lang)
            xl_view = pd.ExcelFile(io.BytesIO(view_bytes))
            company_sheets = [s for s in xl_view.sheet_names if s != "All_Leads"]

        k1, k2, k3, k4 = st.columns(4)
        with k1:
            st.markdown(kpi_card("leads", t["m_last"] if showing_last else t["m_total"], len(view_df)), unsafe_allow_html=True)
        with k2:
            st.markdown(kpi_card("companies", t["m_companies"], len(company_sheets)), unsafe_allow_html=True)
        with k3:
            st.markdown(kpi_card("sources", t["m_sources"], len(active_sources)), unsafe_allow_html=True)
        with k4:
            st.markdown(
                kpi_card("calendar", t["m_range"], f"{date_from}\n→ {date_to}", small=True),
                unsafe_allow_html=True,
            )

        if showing_last and not view_df.empty:
            kw_col, time_col = RUN_COLS[lang]
            st.caption(t["run_info"].format(kw=view_df[kw_col].iloc[0], tm=view_df[time_col].iloc[0]))

        if not view_df.empty:
            base_name = os.path.splitext(os.path.basename(excel_file))[0]
            st.download_button(
                label=t["download_btn"],
                data=view_bytes,
                file_name=f"{base_name}_last_run.xlsx" if showing_last else os.path.basename(excel_file),
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
            st.caption(t["temp_note"])

        tab_all, tab_comp = st.tabs([t["tab_all"], t["tab_company"]])

        with tab_all:
            if not view_df.empty:
                st.dataframe(view_df, use_container_width=True, hide_index=True, column_config=link_columns(view_df))
            else:
                st.markdown(empty_state(t["empty_title"], t["no_new"]), unsafe_allow_html=True)

        with tab_comp:
            if company_sheets:
                selected_comp = st.selectbox(t["select_comp"], options=company_sheets)
                if selected_comp:
                    comp_df = pd.read_excel(io.BytesIO(view_bytes), sheet_name=selected_comp)
                    st.dataframe(comp_df, use_container_width=True, hide_index=True, column_config=link_columns(comp_df))
            else:
                st.markdown(empty_state(t["empty_title"], t["no_excel"]), unsafe_allow_html=True)
    except Exception as e:
        st.error("تعذر قراءة ملف Excel أو عرض النتائج:")
        st.exception(e)
        st.code(traceback.format_exc())
else:
    st.markdown(empty_state(t["empty_title"], t["no_excel"]), unsafe_allow_html=True)
