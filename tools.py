import os
import re
from urllib.parse import urljoin, urlparse
import requests
from bs4 import BeautifulSoup
from crewai.tools import tool
from dotenv import load_dotenv

load_dotenv()

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    )
}

CONTACT_KEYWORDS = (
    "contact",
    "about",
    "branch",
    "branches",
    "location",
    "locations",
    "project",
    "projects",
    "تواصل",
    "اتصل",
    "فروع",
    "فرع",
    "مواقع",
    "موقع",
    "مشاريع",
    "مشروع",
)


def _get_secret(name: str) -> str:
    val = os.getenv(name)
    if val and str(val).strip():
        return str(val).strip()
    try:
        import streamlit as st
        if name in st.secrets and str(st.secrets[name]).strip():
            return str(st.secrets[name]).strip()
    except Exception:
        pass
    return ""


def _normalize_digits(text: str) -> str:
    arabic_map = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
    return text.translate(arabic_map)


SEARCH_FAILED_NOTE = (
    "فشل البحث الفعلي ({reason}). لا تختلق نتائج ولا شركات من معرفتك؛ "
    "إذا لم تتوفر نتائج حقيقية فأرجع leads فارغة."
)


def _fmt_results(results: list[dict]) -> str:
    return "\n".join(
        f"Title: {r.get('title')}\nLink: {r.get('link')}\nDate: {r.get('date', 'غير مذكور')}\nSnippet: {r.get('snippet')}\n---"
        for r in results
    )


def _search_serpapi(key: str, query: str, num_results: int, time_filter, gl: str, hl: str):
    """يرجع (قائمة نتائج | None، رسالة خطأ | None). None مع خطأ = فشل الخدمة (رصيد/مفتاح/اتصال)."""
    url = "https://serpapi.com/search.json"
    params = {"engine": "google", "q": query, "num": num_results, "gl": gl, "hl": hl, "api_key": key}
    if time_filter:
        params["tbs"] = time_filter
    try:
        response = requests.get(url, params=params, timeout=20)
        if response.status_code != 200:
            return None, f"SerpAPI {response.status_code}: {response.text[:120]}"
        results = response.json().get("organic_results", [])
        if not results and time_filter:
            params.pop("tbs", None)
            response = requests.get(url, params=params, timeout=20)
            if response.status_code == 200:
                results = response.json().get("organic_results", [])
        return results, None
    except Exception as exc:
        return None, f"SerpAPI exception: {exc}"


def _search_serper(key: str, query: str, num_results: int, time_filter, gl: str, hl: str):
    payload = {"q": query, "num": num_results, "gl": gl, "hl": hl}
    if time_filter:
        payload["tbs"] = time_filter
    try:
        response = requests.post(
            "https://google.serper.dev/search",
            headers={"X-API-KEY": key, "Content-Type": "application/json"},
            json=payload,
            timeout=15,
        )
        if response.status_code != 200:
            return None, f"Serper {response.status_code}: {response.text[:120]}"
        rows = response.json().get("organic", [])
        if not rows and time_filter:
            payload.pop("tbs", None)
            response = requests.post(
                "https://google.serper.dev/search",
                headers={"X-API-KEY": key, "Content-Type": "application/json"},
                json=payload,
                timeout=15,
            )
            if response.status_code == 200:
                rows = response.json().get("organic", [])
        return rows, None
    except Exception as exc:
        return None, f"Serper exception: {exc}"


def _run_web_search(
    query: str,
    num_results: int = 10,
    time_filter: str | None = None,
    gl: str = "sa",
    hl: str = "ar",
) -> str:
    """SerpAPI أولاً، وعند فشله (نفاد الرصيد مثلاً) ينتقل تلقائياً إلى Serper."""
    serpapi_key = _get_secret("SERPAPI_API_KEY")
    serper_key = _get_secret("SERPER_API_KEY")
    use_serpapi = bool(serpapi_key and "your_serpapi" not in serpapi_key)
    use_serper = bool(serper_key and "your-serper" not in serper_key)
    if not (use_serpapi or use_serper):
        return SEARCH_FAILED_NOTE.format(reason="لا يوجد مفتاح SERPAPI_API_KEY أو SERPER_API_KEY")

    errors: list[str] = []
    if use_serpapi:
        results, err = _search_serpapi(serpapi_key, query, num_results, time_filter, gl, hl)
        if err is None:
            return _fmt_results(results) if results else "لم يتم العثور على نتائج لهذا الاستعلام."
        errors.append(err)
    if use_serper:
        results, err = _search_serper(serper_key, query, num_results, time_filter, gl, hl)
        if err is None:
            return _fmt_results(results) if results else "لم يتم العثور على نتائج لهذا الاستعلام عبر Serper."
        errors.append(err)
    return SEARCH_FAILED_NOTE.format(reason=" | ".join(errors))


def _extract_contacts_and_text(url: str, max_chars: int = 3500) -> dict:
    try:
        resp = requests.get(url, headers=HEADERS, timeout=10)
        if resp.status_code != 200 or not resp.text:
            return {"text": "", "phones": [], "emails": [], "sub_links": []}

        soup = BeautifulSoup(resp.text, "html.parser")
        emails: list[str] = []
        phones: list[str] = []
        sub_links: list[str] = []

        base_domain = urlparse(url).netloc.lower()

        for a_tag in soup.find_all("a", href=True):
            href = _normalize_digits(a_tag["href"].strip())
            href_lower = href.lower()

            if href_lower.startswith("mailto:"):
                mail_clean = href.split(":", 1)[1].split("?")[0].strip()
                if mail_clean and mail_clean not in emails:
                    emails.append(mail_clean)
            elif href_lower.startswith("tel:"):
                tel_clean = re.sub(r"[^\d+]", "", href.split(":", 1)[1])
                if len(tel_clean) >= 7 and tel_clean not in phones:
                    phones.append(tel_clean)
            else:
                full_link = urljoin(url, href)
                parsed_link = urlparse(full_link)
                if parsed_link.scheme in ("http", "https") and parsed_link.netloc.lower() == base_domain:
                    path_and_query = f"{parsed_link.path} {parsed_link.query}".lower()
                    if any(k in path_and_query for k in CONTACT_KEYWORDS):
                        if full_link not in sub_links:
                            sub_links.append(full_link)

        for tag in soup(["script", "style", "noscript", "svg"]):
            tag.decompose()

        text = _normalize_digits(re.sub(r"\s+", " ", soup.get_text(" ", strip=True)).strip())

        regex_phones = re.findall(
            r"(?:\+966\s?5\d|00966\s?5\d|05\d|01\d|9200\d|800\d)[\d\s\-]{5,13}",
            text,
        )
        for p in regex_phones:
            p_norm = re.sub(r"[\s\-]", "", p)
            if 7 <= len(p_norm) <= 15 and p_norm not in phones:
                phones.append(p_norm)

        regex_emails = re.findall(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", text)
        for em in regex_emails:
            if not em.lower().endswith((".png", ".jpg", ".jpeg", ".webp", ".svg")) and em not in emails:
                emails.append(em)

        return {
            "text": text[:max_chars],
            "phones": phones[:8],
            "emails": emails[:8],
            "sub_links": sub_links[:2],
        }
    except Exception:
        return {"text": "", "phones": [], "emails": [], "sub_links": []}


@tool("Search LinkedIn and Web Projects")
def search_projects_tool(query: str, time_filter: str = "qdr:m") -> str:
    """
    يبحث في جوجل ومنشورات لينكدإن ومنصة اعتماد ومواقع المشاريع عن مشاريع جديدة وشركات مشاركة.
    معامل time_filter يحدد المدة: 'qdr:w' (آخر أسبوع)، 'qdr:m' (آخر شهر)، 'qdr:y' (آخر سنة).
    """
    try:
        return _run_web_search(query=query, num_results=10, time_filter=time_filter)
    except Exception as e:
        return f"استثناء أثناء البحث: {str(e)}"


@tool("Search Company Past Current Projects and Branches")
def search_company_history_tool(company_name: str, location: str = "السعودية") -> str:
    """
    يبحث عن المشاريع السابقة والحالية ومواقع المشاريع أو الفروع لشركة محددة، بما في ذلك المشاريع المنفذة لجهات أخرى.
    """
    query = f'"{company_name}" {location} مشاريع OR فروع OR عملاء OR مقاولات'
    try:
        return _run_web_search(query=query, num_results=8, time_filter=None)
    except Exception as e:
        return f"استثناء أثناء البحث عن مشاريع وفروع الشركة: {str(e)}"


@tool("Fetch Company Website Details")
def fetch_company_website_tool(company_name: str, location: str = "السعودية") -> str:
    """
    يبحث عن الموقع الرسمي للشركة ويفحص الصفحة الرئيسية وصفحات التواصل/الفروع/المشاريع لاستخراج
    رابط الموقع، أرقام الجوال والهاتف، البريد الإلكتروني، مواقع الفروع، والمشاريع السابقة لجهات أخرى.
    """
    try:
        search_output = _run_web_search(
            query=f'"{company_name}" {location} موقع OR مشاريع OR فروع OR تواصل',
            num_results=6,
        )
        urls = re.findall(r"Link:\s*(https?://[^\s\n]+)", search_output)
        blocked_domains = (
            "linkedin.com",
            "x.com",
            "twitter.com",
            "instagram.com",
            "facebook.com",
            "youtube.com",
            "tiktok.com",
            "snapchat.com",
            "etimad.sa",
            "argaam.com",
            "maaal.com",
            "aleqt.com",
            "google.com",
        )
        candidate_roots: list[str] = []
        for u in urls:
            u_clean = u.strip().rstrip("/")
            if any(b in u_clean.lower() for b in blocked_domains):
                continue
            parsed = urlparse(u_clean)
            if parsed.scheme in ("http", "https") and parsed.netloc:
                root_url = f"{parsed.scheme}://{parsed.netloc}"
                if root_url not in candidate_roots:
                    candidate_roots.append(root_url)
            if len(candidate_roots) >= 2:
                break

        if not candidate_roots:
            return f"لم يتم العثور على موقع رسمي مباشر للشركة: {company_name}\nنتائج البحث:\n{search_output[:1200]}"

        all_phones: list[str] = []
        all_emails: list[str] = []
        scraped_blocks: list[str] = []

        for root_url in candidate_roots:
            main_info = _extract_contacts_and_text(root_url, max_chars=2800)
            for p in main_info["phones"]:
                if p not in all_phones:
                    all_phones.append(p)
            for em in main_info["emails"]:
                if em not in all_emails:
                    all_emails.append(em)

            sub_texts: list[str] = []
            for sub_url in main_info["sub_links"][:2]:
                sub_info = _extract_contacts_and_text(sub_url, max_chars=1800)
                for p in sub_info["phones"]:
                    if p not in all_phones:
                        all_phones.append(p)
                for em in sub_info["emails"]:
                    if em not in all_emails:
                        all_emails.append(em)
                if sub_info["text"]:
                    sub_texts.append(f"[صفحة فرعية: {sub_url}] {sub_info['text']}")

            combined_excerpt = main_info["text"]
            if sub_texts:
                combined_excerpt += " || " + " || ".join(sub_texts)

            scraped_blocks.append(
                f"Website URL: {root_url}\n"
                f"Detected Phones: {', '.join(all_phones) or 'غير ظاهر'}\n"
                f"Detected Emails: {', '.join(all_emails) or 'غير ظاهر'}\n"
                f"Page Content Excerpt: {combined_excerpt[:3500]}\n---"
            )

        return "\n".join(scraped_blocks)
    except Exception as e:
        return f"استثناء أثناء قراءة موقع الشركة: {str(e)}"


@tool("Search Google Maps Locations")
def search_google_maps_tool(company_name: str, location: str = "السعودية") -> str:
    """
    يبحث في خرائط جوجل (Google Maps) عن المواقع الفعلية والفروع وعناوين ومشاريع الشركة وأرقام هواتفها المسجلة.
    """
    serpapi_key = _get_secret("SERPAPI_API_KEY")
    if serpapi_key and "your_serpapi" not in serpapi_key:
        try:
            params = {
                "engine": "google_maps",
                "type": "search",
                "q": f"{company_name} {location}",
                "hl": "ar",
                "api_key": serpapi_key,
            }
            resp = requests.get("https://serpapi.com/search.json", params=params, timeout=20)
            if resp.status_code == 200:
                data = resp.json()
                places = data.get("local_results") or data.get("place_results")
                if isinstance(places, dict):
                    places = [places]
                if places:
                    lines = []
                    for place in places[:6]:
                        title = place.get("title", "غير مذكور")
                        address = place.get("address", "غير مذكور")
                        phone = _normalize_digits(str(place.get("phone", "غير مذكور")))
                        place_type = place.get("type", "غير مذكور")
                        gps = place.get("gps_coordinates", {})
                        coords = f"{gps.get('latitude')}, {gps.get('longitude')}" if gps else "غير مذكور"
                        lines.append(
                            f"Place: {title} | Address: {address} | Phone: {phone} | Type: {place_type} | GPS: {coords}"
                        )
                    return "\n".join(lines)
        except Exception:
            pass

    fallback_query = f'"{company_name}" {location} (site:google.com/maps/place OR العنوان OR الفرع)'
    try:
        return _run_web_search(query=fallback_query, num_results=5)
    except Exception as e:
        return f"استثناء أثناء البحث في خرائط جوجل: {str(e)}"


@tool("Search Company Contact Info")
def find_contact_info_tool(company_name: str, city_or_country: str = "السعودية") -> str:
    """
    يبحث في الويب ولينكدإن عن البريد الإلكتروني وأرقام الهواتف أو صفحة التواصل الرسمية لشركة محددة.
    """
    query = f'"{company_name}" {city_or_country} email OR تواصل OR هاتف OR جوال'
    try:
        return _run_web_search(query=query, num_results=6)
    except Exception as e:
        return f"استثناء أثناء البحث عن بيانات التواصل: {str(e)}"


@tool("Enrich Company Contacts")
def enrich_company_tool(
    company_name: str,
    target_titles: str = "Procurement Manager, Project Manager, CEO, General Manager, Purchasing Manager",
) -> str:
    """
    يبحث عن بيانات التواصل (إيميلات وأرقام) لصناع القرار في شركة محددة عبر Apollo API.
    """
    api_key = _get_secret("APOLLO_API_KEY")
    if not api_key or "your-apollo" in api_key:
        return f"مفتاح Apollo غير مفعل - الشركة: {company_name}"

    url = "https://api.apollo.io/v1/mixed_people/search"
    headers = {
        "Content-Type": "application/json",
        "Cache-Control": "no-cache",
        "X-Api-Key": api_key,
    }
    payload = {
        "q_organization_name": company_name,
        "person_titles": [t.strip() for t in target_titles.split(",")],
        "page": 1,
        "per_page": 3,
    }
    try:
        response = requests.post(url, headers=headers, json=payload, timeout=15)
        if response.status_code == 200:
            people = response.json().get("people", [])
            if not people:
                return f"لم يتم العثور على جهات اتصال مسجلة في Apollo لشركة: {company_name}"

            contacts_info = []
            for p in people:
                name = p.get("name", "غير متوفر")
                title = p.get("title", "غير متوفر")
                email = p.get("email", "غير متوفر")
                phones = p.get("phone_numbers", [])
                phone = phones[0].get("sanitized_number", "غير متوفر") if phones else "غير متوفر"
                contacts_info.append(f"Name: {name} | Title: {title} | Email: {email} | Phone: {phone}")
            return "\n".join(contacts_info)
        return f"خطأ في الاتصال بـ Apollo: {response.status_code}"
    except Exception as e:
        return f"استثناء أثناء جلب بيانات التواصل: {str(e)}"
