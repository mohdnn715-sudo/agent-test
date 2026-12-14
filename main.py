from datetime import date, datetime, timedelta, timezone
import io
import os
import re
import pandas as pd
from dotenv import load_dotenv
from crewai import Crew, Process
from agents import create_crew_agents_and_tasks
from email_notifier import send_leads_email

try:
    from contact_enricher import enrich_dataframe
except Exception:  # الوحدة اختيارية: غيابها لا يوقف التشغيل
    enrich_dataframe = None

load_dotenv()

COLUMN_RENAMES_AR = {
    "project_name": "اسم المشروع",
    "sector": "المجال",
    "project_status": "حالة المشروع",
    "source_platform": "المنصة المصدر",
    "date_info": "التاريخ",
    "company_name": "اسم الشركة",
    "company_role": "دور الشركة",
    "company_website": "رابط موقع الشركة",
    "previous_projects": "المشاريع السابقة والمنفذة لجهات أخرى",
    "current_projects": "المشاريع الحالية",
    "branches_locations": "مواقع المشاريع والفروع",
    "source_url": "رابط المصدر",
    "contact_person": "الشخص المسؤول",
    "email": "البريد الإلكتروني",
    "phone": "رقم الهاتف",
}

COLUMN_RENAMES_EN = {
    "project_name": "Project Name",
    "sector": "Sector",
    "project_status": "Project Status",
    "source_platform": "Source Platform",
    "date_info": "Date",
    "company_name": "Company Name",
    "company_role": "Company Role",
    "company_website": "Company Website",
    "previous_projects": "Previous & Other Client Projects",
    "current_projects": "Current Projects",
    "branches_locations": "Branches & Locations",
    "source_url": "Source URL",
    "contact_person": "Contact Person",
    "email": "Email",
    "phone": "Phone",
}


# عمودان يُضافان لكل صف جديد لربط النتيجة بجولة البحث التي أنتجتها
RUN_COLS = {
    "ar": ("كلمات البحث", "وقت التشغيل"),
    "en": ("Search Keywords", "Run Time"),
}


SCORE_COL = {"ar": "درجة الجاهزية", "en": "Readiness Score"}


def _has(v) -> bool:
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return False
    t = str(v).strip()
    return bool(t) and not re.search(r"غير\s*(متوفر|متاح)|not\s+available|^(n/?a|none|nan|-)$", t, re.I)


def _is_direct_link(url) -> bool:
    """رابط مباشر لمنشور/صفحة، وليس الصفحة الرئيسية للموقع."""
    if not _has(url):
        return False
    m = re.match(r"https?://[^/]+(/[^?#]*)?", str(url).strip())
    path = (m.group(1) or "") if m else ""
    return len(path.strip("/")) > 3


def score_leads(df: pd.DataFrame, language: str = "ar") -> pd.DataFrame:
    """درجة جاهزية الفرصة للتواصل (0-100): هاتف 30، إيميل 25، رابط مباشر 25، موقع 10، شخص مسؤول 10."""
    is_en = str(language).lower().startswith("en")
    m = COLUMN_RENAMES_EN if is_en else COLUMN_RENAMES_AR

    def col(key):
        return df[m[key]] if m[key] in df.columns else pd.Series([None] * len(df), index=df.index)

    out = df.copy()
    score = (
        col("phone").map(_has) * 30
        + col("email").map(_has) * 25
        + col("source_url").map(_is_direct_link) * 25
        + col("company_website").map(_has) * 10
        + col("contact_person").map(_has) * 10
    )
    out[SCORE_COL["en" if is_en else "ar"]] = score.astype(int)
    return out


def get_excel_path_for_lang(language: str = "ar") -> str:
    return "Sales_Leads_EN.xlsx" if str(language).lower().startswith("en") else "Sales_Leads_AR.xlsx"


def _sanitize_sheet_name(raw_name: str, used_names: set[str], fallback: str = "Company") -> str:
    cleaned = re.sub(r'[\\/*?:\[\]]', " ", str(raw_name or fallback)).strip()
    cleaned = re.sub(r"\s+", " ", cleaned)
    if not cleaned:
        cleaned = fallback
    base = cleaned[:31]
    candidate = base
    counter = 2
    while candidate in used_names:
        suffix = f" ({counter})"
        candidate = f"{base[: 31 - len(suffix)]}{suffix}"
        counter += 1
    used_names.add(candidate)
    return candidate


def _write_leads_workbook(df: pd.DataFrame, excel_path: str, language: str = "ar") -> None:
    is_en = str(language).lower().startswith("en")
    used_sheets: set[str] = set()
    main_sheet_name = _sanitize_sheet_name("All_Leads", used_sheets, "All_Leads")

    comp_col = "Company Name" if is_en else "اسم الشركة"
    na_text = "Not available in sources" if is_en else "غير متوفر في المصادر المتاحة"

    with pd.ExcelWriter(excel_path, engine="openpyxl") as writer:
        df.to_excel(writer, sheet_name=main_sheet_name, index=False)

        if comp_col not in df.columns:
            return

        for company, comp_df in df.groupby(comp_col, dropna=False):
            company_label = (
                str(company).strip()
                if pd.notna(company) and str(company).strip()
                else ("Unspecified" if is_en else "غير محدد")
            )
            sheet_name = _sanitize_sheet_name(company_label, used_sheets, "Company")

            def _join_unique(col_name: str) -> str:
                if col_name not in comp_df.columns:
                    return na_text
                vals = [
                    str(v).strip()
                    for v in comp_df[col_name].dropna().tolist()
                    if str(v).strip() and str(v).strip() not in (na_text, "غير متوفر في المصادر المتاحة", "Not available")
                ]
                unique_vals = list(dict.fromkeys(vals))
                return " | ".join(unique_vals) if unique_vals else na_text

            if is_en:
                summary_rows = [
                    {"Field": "Company Name", "Details": company_label},
                    {"Field": "Company Website", "Details": _join_unique("Company Website")},
                    {"Field": "Phone", "Details": _join_unique("Phone")},
                    {"Field": "Email", "Details": _join_unique("Email")},
                    {"Field": "Contact Person", "Details": _join_unique("Contact Person")},
                    {"Field": "Branches & Locations", "Details": _join_unique("Branches & Locations")},
                    {"Field": "Previous & Other Client Projects", "Details": _join_unique("Previous & Other Client Projects")},
                    {"Field": "Current Projects", "Details": _join_unique("Current Projects")},
                    {"Field": "Company Role", "Details": _join_unique("Company Role")},
                ]
                projects_cols = [
                    c for c in ["Project Name", "Sector", "Project Status", "Source Platform", "Date", "Source URL"]
                    if c in comp_df.columns
                ]
            else:
                summary_rows = [
                    {"البيان": "اسم الشركة", "التفاصيل": company_label},
                    {"البيان": "رابط موقع الشركة", "التفاصيل": _join_unique("رابط موقع الشركة")},
                    {"البيان": "أرقام الهواتف", "التفاصيل": _join_unique("رقم الهاتف")},
                    {"البيان": "البريد الإلكتروني", "التفاصيل": _join_unique("البريد الإلكتروني")},
                    {"البيان": "الشخص المسؤول", "التفاصيل": _join_unique("الشخص المسؤول")},
                    {"البيان": "مواقع المشاريع والفروع", "التفاصيل": _join_unique("مواقع المشاريع والفروع")},
                    {
                        "البيان": "المشاريع السابقة والمنفذة لجهات أخرى",
                        "التفاصيل": _join_unique("المشاريع السابقة والمنفذة لجهات أخرى"),
                    },
                    {"البيان": "المشاريع الحالية", "التفاصيل": _join_unique("المشاريع الحالية")},
                    {"البيان": "دور الشركة", "التفاصيل": _join_unique("دور الشركة")},
                ]
                projects_cols = [
                    c for c in ["اسم المشروع", "المجال", "حالة المشروع", "المنصة المصدر", "التاريخ", "رابط المصدر"]
                    if c in comp_df.columns
                ]

            summary_df = pd.DataFrame(summary_rows)
            summary_df.to_excel(writer, sheet_name=sheet_name, startrow=0, index=False)

            if projects_cols:
                start_row = len(summary_df) + 3
                comp_df[projects_cols].to_excel(writer, sheet_name=sheet_name, startrow=start_row, index=False)


def build_workbook_bytes(df: pd.DataFrame, language: str = "ar") -> bytes:
    """يبني ملف Excel (All_Leads + ورقة لكل شركة) من الجدول المعطى في الذاكرة."""
    buffer = io.BytesIO()
    _write_leads_workbook(df, buffer, language)
    return buffer.getvalue()


def latest_run_rows(df: pd.DataFrame, language: str = "ar") -> tuple[pd.DataFrame, bool]:
    """يرجع صفوف آخر جولة بحث فقط. الثاني False إذا لا توجد بيانات جولات (ملف قديم)."""
    _, time_col = RUN_COLS["en" if str(language).lower().startswith("en") else "ar"]
    if time_col not in df.columns or df[time_col].dropna().empty:
        return df, False
    latest = df[time_col].dropna().astype(str).max()
    return df[df[time_col].astype(str) == latest].reset_index(drop=True), True


def run_lead_generation(
    niche: str,
    location: str,
    excel_path: str | None = None,
    selected_sources: list[str] | None = None,
    active_sources: list[dict] | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    time_filter: str | None = None,
    language: str = "ar",
    use_website_scraper: bool = True,
    use_google_maps: bool = True,
    send_email: bool = True,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    is_en = str(language).lower().startswith("en")
    target_excel = excel_path or get_excel_path_for_lang(language)

    agents, tasks = create_crew_agents_and_tasks(
        niche=niche,
        location=location,
        active_sources=active_sources,
        date_from=date_from,
        date_to=date_to,
        time_filter=time_filter,
        language="en" if is_en else "ar",
        use_website_scraper=use_website_scraper,
        use_google_maps=use_google_maps,
    )

    crew = Crew(
        agents=agents,
        tasks=tasks,
        process=Process.sequential,
        verbose=True,
    )

    result = crew.kickoff()

    leads_data = []
    if hasattr(result, "pydantic") and result.pydantic and getattr(result.pydantic, "leads", None):
        leads_data = [item.model_dump() for item in result.pydantic.leads]
    elif hasattr(result, "json_dict") and isinstance(result.json_dict, dict):
        leads_data = result.json_dict.get("leads", [])

    # حماية من الفرص المختلقة: إن فشل البحث (نفاد رصيد API مثلاً) قد يكتب النموذج شركات من معرفته
    # ويضع رابط الموقع الرئيسي كمصدر. الفرصة الحقيقية دائماً لها رابط مباشر لمنشور/صفحة.
    before = len(leads_data)
    leads_data = [x for x in leads_data if _is_direct_link(x.get("source_url"))]
    if before != len(leads_data):
        print(f"[leads-filter] dropped {before - len(leads_data)} lead(s) without a direct source link")

    if not leads_data:
        return pd.DataFrame(), pd.DataFrame()

    new_df = pd.DataFrame(leads_data)
    renames_map = COLUMN_RENAMES_EN if is_en else COLUMN_RENAMES_AR
    existing_renames = {k: v for k, v in renames_map.items() if k in new_df.columns}
    new_df = new_df.rename(columns=existing_renames)

    kw_col, time_col = RUN_COLS["en" if is_en else "ar"]
    new_df[kw_col] = re.sub(r"\s+OR\s+", ", " if is_en else "، ", str(niche).replace('"', "")).strip()
    new_df[time_col] = datetime.now(timezone(timedelta(hours=3))).strftime("%Y-%m-%d %H:%M:%S")

    old_df = None
    if os.path.exists(target_excel):
        try:
            old_df = pd.read_excel(target_excel, sheet_name="All_Leads", dtype=str)
        except Exception:
            old_df = None

    # إثراء برمجي لبيانات التواصل (يملأ الفارغ فقط، ولا يوقف التشغيل عند أي خطأ)
    if enrich_dataframe is not None and (use_website_scraper or use_google_maps):
        try:
            cols = {
                "company": renames_map["company_name"],
                "phone": renames_map["phone"],
                "email": renames_map["email"],
                "website": renames_map["company_website"],
                "branches": renames_map["branches_locations"],
            }
            new_df, st_ = enrich_dataframe(
                new_df, cols, location, language="en" if is_en else "ar",
                use_website=use_website_scraper, use_maps=use_google_maps, cache_df=old_df,
            )
            print(f"[contact-enrich] {st_}")
        except Exception as exc:
            print(f"[contact-enrich] skipped: {exc}")

    new_df = score_leads(new_df, "en" if is_en else "ar")

    if old_df is not None:
        try:
            combined_df = pd.concat([old_df, new_df], ignore_index=True)
        except Exception:
            combined_df = new_df
    else:
        combined_df = new_df

    url_col = "Source URL" if is_en else "رابط المصدر"
    proj_col = "Project Name" if is_en else "اسم المشروع"
    dedup_cols = [c for c in [url_col, proj_col] if c in combined_df.columns]
    if dedup_cols:
        combined_df = combined_df.drop_duplicates(subset=dedup_cols, keep="last").reset_index(drop=True)

    score_col = SCORE_COL["en" if is_en else "ar"]
    combined_df = score_leads(combined_df.drop(columns=[score_col], errors="ignore"), "en" if is_en else "ar")
    combined_df = combined_df.sort_values(score_col, ascending=False, kind="stable").reset_index(drop=True)

    _write_leads_workbook(combined_df, excel_path=target_excel, language="en" if is_en else "ar")

    if send_email:
        summary = (
            f"Leads Agent discovery completed for ({niche}) in ({location}).\n"
            f"New leads: {len(new_df)} | Total in workbook: {len(combined_df)}"
            if is_en
            else f"أنهى Leads Agent رصد الفرص لمجال ({niche}) في ({location}).\n"
            f"فرص جديدة: {len(new_df)} | الإجمالي في الملف: {len(combined_df)}"
        )
        send_leads_email(excel_path=target_excel, summary_text=summary)

    return new_df, combined_df


if __name__ == "__main__":
    target_niche = os.getenv("TARGET_NICHE", "محطات الطاقة والوقود ومراكز الصيانة والمغاسل الأوتوماتيكية").strip()
    target_location = os.getenv("TARGET_LOCATION", "السعودية").strip()
    run_lead_generation(niche=target_niche, location=target_location)