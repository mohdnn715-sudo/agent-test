from datetime import date
from typing import List
from pydantic import BaseModel, Field
from crewai import Agent, Task, LLM
from tools import (
    search_projects_tool,
    enrich_company_tool,
    find_contact_info_tool,
    search_company_history_tool,
    fetch_company_website_tool,
    search_google_maps_tool,
)


class LeadItem(BaseModel):
    project_name: str = Field(description="Project, tender, or initiative name in the requested output language")
    sector: str = Field(description="Sub-sector or category in the requested output language")
    project_status: str = Field(description="Project status (e.g., New / Tender / Awarded or Older / Unconfirmed)")
    source_platform: str = Field(description="Source platform name")
    date_info: str = Field(description="Published or mentioned date, or 'Not mentioned'")
    company_name: str = Field(description="Target company name")
    company_role: str = Field(description="Company role (main owner, contractor, supplier, or partner)")
    company_website: str = Field(description="Official company website URL, or 'Not available'")
    previous_projects: str = Field(description="Past or completed projects for other clients/entities")
    current_projects: str = Field(description="Current or ongoing projects")
    branches_locations: str = Field(description="Actual locations, branches, and addresses from website and Google Maps")
    source_url: str = Field(
        description=(
            "EXACT direct link of the individual post, video, article or tender page where this lead was found "
            "(copy it from the 'Link:' line of the search results). "
            "Never the homepage, a profile page, or the company website."
        )
    )
    contact_person: str = Field(description="Contact person name and job title")
    email: str = Field(description="Email address")
    phone: str = Field(description="Phone or mobile numbers")


class LeadsReport(BaseModel):
    leads: List[LeadItem]


def _date_range_to_tbs(date_from: date | None, date_to: date | None) -> str:
    if not date_from and not date_to:
        return "qdr:m"
    parts = ["cdr:1"]
    if date_from:
        parts.append(f"cd_min:{date_from.strftime('%m/%d/%Y')}")
    if date_to:
        parts.append(f"cd_max:{date_to.strftime('%m/%d/%Y')}")
    return ",".join(parts)


def create_crew_agents_and_tasks(
    niche: str,
    location: str,
    active_sources: list[dict] | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    time_filter: str | None = None,
    language: str = "ar",
    use_website_scraper: bool = True,
    use_google_maps: bool = True,
):
    is_en = str(language).lower().startswith("en")
    lang_code = "en" if is_en else "ar"
    active_sources = active_sources or []
    effective_time_filter = time_filter or _date_range_to_tbs(date_from, date_to)

    from_str = date_from.isoformat() if date_from else ("Open" if is_en else "غير محدد")
    to_str = date_to.isoformat() if date_to else ("Open" if is_en else "غير محدد")

    fast_llm = LLM(model="gemini/gemini-3.5-flash-lite", temperature=0.2)

    if is_en:
        researcher_role = "Leads Agent — Projects & Tenders Researcher"
        researcher_goal = f"Find leads, projects, tenders, and awards in ({location}) for ({niche}) between {from_str} and {to_str} in English."
        researcher_backstory = "Leads Agent specialist in discovering B2B commercial opportunities across selected web sources."
        analyst_role = "Leads Agent — Opportunity & Company Analyst"
        analyst_goal = f"Analyze results for ({niche}) in ({location}) within timeframe ({from_str} to {to_str}) and structure leads in English."
        analyst_backstory = "Leads Agent analyst focused on clean data, relevance, and company roles."
        enricher_role = "Leads Agent — Company & Contact Intelligence Specialist"
        enricher_goal = "Extract phones, emails, official websites, branches/locations from Google Maps, and past projects in English."
        enricher_backstory = "Leads Agent specialist in extracting verified company contacts, branches, and project history."
    else:
        researcher_role = "Leads Agent — باحث الفرص والمشاريع"
        researcher_goal = f"رصد الفرص والمشاريع والمناقصات في ({location}) لمجال ({niche}) خلال الفترة من {from_str} إلى {to_str} بالعربية."
        researcher_backstory = "متخصص ضمن Leads Agent في تتبع المشاريع والفرص التجارية من المصادر المحددة."
        analyst_role = "Leads Agent — محلل الفرص والشركات"
        analyst_goal = f"تحليل نتائج ({niche}) في ({location}) ضمن الفترة ({from_str} إلى {to_str}) وتنظيم الفرص بالعربية."
        analyst_backstory = "محلل ضمن Leads Agent يرتب الفرص ويحدد الشركات وأدوارها بدقة."
        enricher_role = "Leads Agent — أخصائي بيانات الشركات والتواصل"
        enricher_goal = "استخراج الهواتف والإيميلات وروابط المواقع والمواقع الفعلية والفروع والمشاريع السابقة بالعربية."
        enricher_backstory = "أخصائي ضمن Leads Agent لاستخراج بيانات التواصل والفروع وسجل المشاريع."

    researcher = Agent(
        role=researcher_role,
        goal=researcher_goal,
        backstory=researcher_backstory,
        tools=[search_projects_tool],
        llm=fast_llm,
        verbose=True,
    )

    analyst = Agent(
        role=analyst_role,
        goal=analyst_goal,
        backstory=analyst_backstory,
        llm=fast_llm,
        verbose=True,
    )

    enricher_tools = [search_company_history_tool, find_contact_info_tool, enrich_company_tool]
    if use_website_scraper:
        enricher_tools.insert(0, fetch_company_website_tool)
    if use_google_maps:
        enricher_tools.insert(1 if use_website_scraper else 0, search_google_maps_tool)

    enricher = Agent(
        role=enricher_role,
        goal=enricher_goal,
        backstory=enricher_backstory,
        tools=enricher_tools,
        llm=fast_llm,
        verbose=True,
    )

    queries_lines = []
    for idx, src in enumerate(active_sources, start=1):
        src_label = src.get("name_en") if is_en else src.get("name_ar")
        site_part = src.get("site_filter", "").strip()
        kw_part = (src.get("keywords_en") if is_en else src.get("keywords_ar")) or ""
        query_expr = f"{site_part} ({niche}) '{location}' {kw_part}".strip()
        query_expr = " ".join(query_expr.split())
        queries_lines.append(f"{idx}) {src_label or f'Source {idx}'}: {query_expr}")

    queries_block = "\n".join(queries_lines) if queries_lines else f"1) Open Search: ({niche}) '{location}'"

    if is_en:
        search_desc = (
            f"Search for leads, projects, and tenders matching ({niche}) in '{location}' from {from_str} to {to_str} "
            f"using the search tool with time_filter='{effective_time_filter}' and language='{lang_code}'.\n"
            f"Queries:\n{queries_block}\n"
            "For every result keep the exact 'Link:' URL of the individual post/video/article page "
            "(e.g., a TikTok video or a LinkedIn post) - never shorten it to the domain or replace it with a homepage.\n"
            "Write all outputs strictly in English."
        )
        analyze_desc = (
            f"Review extracted results for ({niche}) in '{location}' (Date range: {from_str} to {to_str}). "
            "Keep relevant leads/projects and discard unrelated items. Prioritize dates within the requested range when visible. "
            "Keep each lead's exact original post/video/article link from the search results unchanged. "
            "Write all descriptions, statuses, sectors, and notes in English."
        )
        enrich_lines = [f"For each company (Date range: {from_str} to {to_str}), write ALL fields strictly in English:"]
        if use_website_scraper:
            enrich_lines.append(f"- Call 'Fetch Company Website Details' with company_name and '{location}'.")
        if use_google_maps:
            enrich_lines.append(f"- Call 'Search Google Maps Locations' with company_name and '{location}'.")
        enrich_lines.append(
            "- Call 'Search Company Past Current Projects and Branches', 'Search Company Contact Info', and 'Enrich Company Contacts'."
        )
        enrich_lines.append(
            "- Set source_url to the exact direct link of the post/video/article where the lead was found "
            "(taken from the search results), never the company website."
        )
        enrich_lines.append("If unavailable, write 'Not available in sources' and keep the record.")
    else:
        search_desc = (
            f"ابحث عن الفرص والمشاريع والمناقصات المطابقة لـ ({niche}) في '{location}' خلال الفترة من {from_str} إلى {to_str} "
            f"باستخدام أداة البحث مع تمرير time_filter='{effective_time_filter}' و language='{lang_code}'.\n"
            f"الاستعلامات:\n{queries_block}\n"
            "لكل نتيجة احتفظ بالرابط الدقيق (Link) لصفحة المنشور أو الفيديو أو الخبر نفسه "
            "(مثل رابط فيديو تيك توك أو منشور لينكدإن)، ولا تختصره إلى النطاق ولا تستبدله بالصفحة الرئيسية.\n"
            "اكتب جميع المخرجات باللغة العربية."
        )
        analyze_desc = (
            f"راجع النتائج المستخرجة لـ ({niche}) في '{location}' (النطاق الزمني: من {from_str} إلى {to_str}). "
            "احتفظ بالفرص والمشاريع ذات الصلة واستبعد غير ذي الصلة، مع مراعاة التواريخ ضمن النطاق المحدد متى ظهرت. "
            "احتفظ لكل فرصة برابطها الأصلي الدقيق (المنشور أو الفيديو أو الخبر) كما ظهر في نتائج البحث دون تغيير. "
            "اكتب جميع الأوصاف والحالات والمجالات والملاحظات باللغة العربية."
        )
        enrich_lines = [f"لكل شركة (النطاق الزمني: من {from_str} إلى {to_str})، اكتب جميع الحقول باللغة العربية:"]
        if use_website_scraper:
            enrich_lines.append(f"- استدعِ أداة 'Fetch Company Website Details' مع اسم الشركة و'{location}'.")
        if use_google_maps:
            enrich_lines.append(f"- استدعِ أداة 'Search Google Maps Locations' مع اسم الشركة و'{location}'.")
        enrich_lines.append(
            "- استدعِ 'Search Company Past Current Projects and Branches' و'Search Company Contact Info' و'Enrich Company Contacts'."
        )
        enrich_lines.append(
            "- اجعل source_url الرابط المباشر الدقيق للمنشور أو الفيديو أو الخبر الذي ظهرت فيه الفرصة "
            "(من نتائج البحث)، وليس موقع الشركة."
        )
        enrich_lines.append("إذا لم تتوفر معلومة، اكتب 'غير متوفر في المصادر المتاحة' ولا تحذف الشركة.")

    task_search = Task(
        description=search_desc,
        expected_output="Structured search results in the selected language.",
        agent=researcher,
    )

    task_analyze = Task(
        description=analyze_desc,
        expected_output="Structured list of relevant leads and companies in the selected language.",
        agent=analyst,
        context=[task_search],
    )

    task_enrich = Task(
        description="\n".join(enrich_lines),
        expected_output="Final enriched leads report ready for Excel export in the selected language.",
        agent=enricher,
        context=[task_analyze],
        output_pydantic=LeadsReport,
    )

    return [researcher, analyst, enricher], [task_search, task_analyze, task_enrich]
