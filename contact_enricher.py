"""
استخراج بيانات التواصل (هواتف وإيميلات) برمجياً بدل الاعتماد على النموذج اللغوي.

يعمل بعد خطوة الوكلاء ويملأ الحقول الفارغة فقط، ولا يستبدل أي قيمة موجودة.
المصادر بالترتيب: خرائط جوجل (هاتف + موقع + عنوان) ← موقع الشركة الرسمي (صفحات التواصل
بالأولوية) ← مقتطفات نتائج البحث كحل أخير.

المفاتيح (اختيارية، من .env أو Streamlit Secrets):
    SERPER_API_KEY  أو  SERPAPI_API_KEY
الحد الأقصى للشركات في كل تشغيل: متغير البيئة ENRICH_MAX_COMPANIES (الافتراضي 30).
"""
import os
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from difflib import SequenceMatcher
from urllib.parse import unquote, urljoin, urlparse

import pandas as pd
import requests
from bs4 import BeautifulSoup

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "ar,en;q=0.8",
}
TIMEOUT = 10
MAX_PAGES_PER_SITE = 5
MAX_HTML_BYTES = 1_500_000
MATCH_THRESHOLD = 0.5

# مواقع لا تمثل الموقع الرسمي للشركة
BLOCKED_DOMAINS = (
    "linkedin.com", "facebook.com", "instagram.com", "x.com", "twitter.com", "youtube.com",
    "tiktok.com", "snapchat.com", "wikipedia.org", "google.com", "google.com.sa", "etimad.sa",
    "argaam.com", "maaal.com", "aleqt.com", "meed.com", "zawya.com", "crunchbase.com",
    "rocketreach.co", "zoominfo.com", "apollo.io", "kompass.com", "bayt.com", "indeed.com",
    "glassdoor.com", "yellowpages.com", "daleel.com", "maroof.sa", "tendersontime.com",
    "globaltenders.com", "tenderimpulse.com",
)

CONTACT_HINTS = (
    "contact", "اتصل", "تواصل", "call us", "reach us", "get in touch", "support", "اتصال",
    "contactus", "اتصلوا", "راسلنا",
)
ABOUT_HINTS = (
    "about", "من نحن", "من-نحن", "branch", "location", "find-us", "فروع", "فرع", "مواقع",
    "الشركة", "company",
)
COMMON_CONTACT_PATHS = ("/contact", "/contact-us", "/ar/contact", "/contactus", "/en/contact")
SKIP_EXT = (".pdf", ".jpg", ".jpeg", ".png", ".gif", ".webp", ".zip", ".rar", ".doc", ".docx", ".xls", ".xlsx", ".mp4")

IGNORED_EMAIL_DOMAINS = (
    "example.com", "domain.com", "email.com", "yourdomain.com", "sentry.io", "wixpress.com",
    "sentry-next.wixpress.com", "godaddy.com", "test.com",
)
IGNORED_EMAIL_LOCALS = ("noreply", "no-reply", "donotreply", "do-not-reply", "your", "name", "email", "user")
IMAGE_EXT = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg")

MISSING_RE = re.compile(
    r"(غير\s*(متوفر|متاح|ظاهر|مذكور|معروف)|\bnot\s+(available|mentioned|found|specified)"
    r"|^\s*n/?a\s*$|^\s*(none|unknown|null|nan|-|—)\s*$)",
    re.I,
)

_AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")

_PHONE_PATTERNS = [
    # دولي سعودي: +966 5x / +966 11 ... (مع أو بدون 0 بعد المقدمة)
    re.compile(r"(?<!\d)(?:\+|00)\s*966[\s\-\.\(\)]*0?[\s\-\.\(\)]*(?:5\d|1[1-7])(?:[\s\-\.]*\d){7}(?!\d)"),
    # محلي: 05x جوال، 011..017 أرضي
    re.compile(r"(?<![\d+])\(?0(?:5\d|1[1-7])\)?(?:[\s\-\.]*\d){7}(?!\d)"),
    # أرقام موحدة
    re.compile(r"(?<!\d)920(?:[\s\-]?\d){6}(?!\d)"),
    re.compile(r"(?<!\d)800(?:[\s\-]?\d){7}(?!\d)"),
    # دولي غير سعودي (يشترط وجود +)
    re.compile(r"(?<![\d\w])\+(?!966)\d{1,3}(?:[\s\-\.\(\)]*\d){7,12}(?!\d)"),
]
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")


# ------------------------------------------------------------------ أدوات عامة
def _secret(name: str) -> str:
    val = os.getenv(name)
    if val and val.strip():
        return val.strip()
    try:
        import streamlit as st

        if name in st.secrets and str(st.secrets[name]).strip():
            return str(st.secrets[name]).strip()
    except Exception:
        pass
    return ""


def _serper_key() -> str:
    k = _secret("SERPER_API_KEY")
    return "" if (not k or "your-serper" in k or "your_serper" in k) else k


def _serpapi_key() -> str:
    k = _secret("SERPAPI_API_KEY")
    return "" if (not k or "your_serpapi" in k or "your-serpapi" in k) else k


def is_missing(value) -> bool:
    if value is None:
        return True
    try:
        if pd.isna(value):
            return True
    except (TypeError, ValueError):
        pass
    s = str(value).strip()
    return (not s) or bool(MISSING_RE.search(s))


# ------------------------------------------------------------------ مطابقة الأسماء
_STOP = {
    "شركة", "مؤسسة", "مجموعة", "للتجارة", "التجارية", "المحدودة", "القابضة", "فرع", "مصنع",
    "co", "company", "ltd", "llc", "inc", "group", "corp", "corporation", "est", "trading",
    "the", "for", "and", "of", "limited", "holding", "saudi", "arabia", "السعودية", "العربية",
}


def _norm_ar(s: str) -> str:
    s = str(s).lower()
    s = re.sub(r"[ً-ٟـ]", "", s)
    return s.translate(str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ة": "ه", "ى": "ي"}))


def _strip_al(t: str) -> str:
    return t[2:] if len(t) > 3 and t.startswith("ال") else t


_STOP_N = {_strip_al(_norm_ar(w)) for w in _STOP}


def _tokens(s: str) -> set[str]:
    out = set()
    for t in re.findall(r"[a-z0-9ء-ي]+", _norm_ar(s)):
        t = _strip_al(t)
        if len(t) >= 2 and t not in _STOP_N:
            out.add(t)
    return out


def name_match(a: str, b: str) -> float:
    ta, tb = _tokens(a), _tokens(b)
    if not ta or not tb:
        return 0.0
    overlap = len(ta & tb) / min(len(ta), len(tb))
    ratio = SequenceMatcher(None, " ".join(sorted(ta)), " ".join(sorted(tb))).ratio()
    return max(overlap, ratio)


# ------------------------------------------------------------------ الهواتف والإيميلات
def normalize_phone(raw) -> str | None:
    s = str(raw).translate(_AR_DIGITS).strip()
    has_plus = s.startswith("+") or s.startswith("00")
    d = re.sub(r"\D", "", s)
    if d.startswith("00"):
        d = d[2:]
    if not d or len(set(d)) == 1 or d in ("1234567890", "0123456789", "123456789"):
        return None
    if d.startswith("966"):
        rest = d[3:].lstrip("0")
        if re.fullmatch(r"5\d{8}", rest) or re.fullmatch(r"1[1-7]\d{7}", rest):
            return "+966" + rest
        if re.fullmatch(r"(920\d{6}|800\d{7})", rest):
            return rest
        return None
    if re.fullmatch(r"05\d{8}", d) or re.fullmatch(r"01[1-7]\d{7}", d):
        return "+966" + d[1:]
    if re.fullmatch(r"(920\d{6}|800\d{7})", d):
        return d
    if has_plus and 9 <= len(d) <= 15:
        return "+" + d
    return None


def find_phones(text: str) -> list[str]:
    text = str(text).translate(_AR_DIGITS)
    found: list[str] = []
    for pat in _PHONE_PATTERNS:
        for m in pat.finditer(text):
            n = normalize_phone(m.group(0))
            if n and n not in found:
                found.append(n)
    return found


def _valid_email(raw: str) -> str | None:
    e = str(raw).strip().strip(".,;:()<>[]\"'").split("?")[0].lower()
    if not EMAIL_RE.fullmatch(e):
        return None
    local, domain = e.rsplit("@", 1)
    if e.endswith(IMAGE_EXT) or domain in IGNORED_EMAIL_DOMAINS:
        return None
    if any(local == x or local.startswith(x) for x in IGNORED_EMAIL_LOCALS):
        return None
    return e


def _decode_cfemail(enc: str) -> str:
    """فك تشفير Cloudflare Email Protection."""
    key = int(enc[:2], 16)
    return "".join(chr(int(enc[i:i + 2], 16) ^ key) for i in range(2, len(enc), 2))


def extract_from_html(html_text: str):
    """يرجع (هواتف، إيميلات، روابط داخلية [(href, نص)])."""
    phones: list[str] = []
    emails: list[str] = []
    links: list[tuple[str, str]] = []

    def add_phone(raw):
        n = normalize_phone(raw)
        if n and n not in phones:
            phones.append(n)

    def add_email(raw):
        e = _valid_email(raw)
        if e and e not in emails:
            emails.append(e)

    for m in re.finditer(r'"telephone"\s*:\s*"([^"]{5,40})"', html_text):
        add_phone(m.group(1))
    for m in re.finditer(r'"email"\s*:\s*"([^"]{5,80})"', html_text):
        add_email(m.group(1).replace("mailto:", ""))

    soup = BeautifulSoup(html_text, "html.parser")
    for el in soup.find_all(attrs={"data-cfemail": True}):
        try:
            add_email(_decode_cfemail(el["data-cfemail"]))
        except Exception:
            pass
    for a in soup.find_all("a", href=True):
        href = unquote(a["href"].strip())
        low = href.lower()
        if low.startswith("mailto:"):
            add_email(href[7:].split("?")[0])
        elif low.startswith("tel:"):
            add_phone(href[4:])
        elif "wa.me/" in low or "whatsapp.com" in low:
            m = re.search(r"(?:wa\.me/|phone=)\+?(\d{8,15})", low)
            if m:
                add_phone("+" + m.group(1))
        elif "/cdn-cgi/l/email-protection#" in low:
            try:
                add_email(_decode_cfemail(low.split("#", 1)[1]))
            except Exception:
                pass
        else:
            links.append((a["href"].strip(), a.get_text(" ", strip=True)))

    for tag in soup(["script", "style", "noscript", "svg"]):
        tag.decompose()
    text = soup.get_text(" ", strip=True).translate(_AR_DIGITS)
    text = re.sub(r"\s*[\[\(\{]\s*(?:at|AT|آت)\s*[\]\)\}]\s*", "@", text)
    text = re.sub(r"\s*[\[\(\{]\s*(?:dot|DOT)\s*[\]\)\}]\s*", ".", text)
    for p in find_phones(text):
        add_phone(p)
    for e in EMAIL_RE.findall(text):
        add_email(e)
    return phones, emails, links


# ------------------------------------------------------------------ جلب الصفحات
def _decode(resp: requests.Response) -> str:
    try:
        return resp.content[:MAX_HTML_BYTES].decode("utf-8")
    except UnicodeDecodeError:
        resp.encoding = resp.apparent_encoding or "utf-8"
        return resp.text[:MAX_HTML_BYTES]


def fetch_html(url: str) -> str:
    variants = [url]
    if url.startswith("https://"):
        variants.append("http://" + url[len("https://"):])  # مواقع بشهادات معطوبة
    for candidate in variants:
        try:
            resp = requests.get(candidate, headers=HEADERS, timeout=TIMEOUT, allow_redirects=True)
        except requests.RequestException:
            continue
        if resp.status_code == 200 and "html" in resp.headers.get("Content-Type", "").lower():
            return _decode(resp)
        return ""
    return ""


def _link_score(base_url: str, href: str, text: str) -> tuple[int, str]:
    full = urljoin(base_url, href)
    p = urlparse(full)
    base_host = urlparse(base_url).netloc.lower().removeprefix("www.")
    if p.scheme not in ("http", "https") or p.netloc.lower().removeprefix("www.") != base_host:
        return 0, ""
    if p.path.lower().endswith(SKIP_EXT):
        return 0, ""
    blob = f"{unquote(p.path)} {text}".lower()
    if any(h in blob for h in CONTACT_HINTS):
        return 3, full.split("#")[0]
    if any(h in blob for h in ABOUT_HINTS):
        return 1, full.split("#")[0]
    return 0, ""


def scrape_site(url: str, max_pages: int = MAX_PAGES_PER_SITE) -> dict:
    """يزحف الصفحة الرئيسية ثم صفحات التواصل أولاً، ويتوقف عند وجود هاتف وإيميل معاً."""
    phones: list[str] = []
    emails: list[str] = []
    pages: list[str] = []

    def absorb(html_text: str):
        p, e, links = extract_from_html(html_text)
        for x in p:
            if x not in phones:
                phones.append(x)
        for x in e:
            if x not in emails:
                emails.append(x)
        return links

    html0 = fetch_html(url)
    if not html0:
        return {"phones": [], "emails": [], "pages": []}
    pages.append(url)
    links = absorb(html0)

    scored: dict[str, int] = {}
    for href, text in links:
        score, full = _link_score(url, href, text)
        if score and full and full.rstrip("/") != url.rstrip("/"):
            scored[full] = max(score, scored.get(full, 0))
    ordered = [u for u, _ in sorted(scored.items(), key=lambda kv: -kv[1])]
    if not any(v >= 3 for v in scored.values()):
        base = f"{urlparse(url).scheme}://{urlparse(url).netloc}"
        ordered = [urljoin(base, p) for p in COMMON_CONTACT_PATHS[:3]] + ordered

    for page_url in ordered:
        if len(pages) >= max_pages or (phones and emails):
            break
        page_html = fetch_html(page_url)
        if not page_html:
            continue
        pages.append(page_url)
        absorb(page_html)
    return {"phones": phones, "emails": emails, "pages": pages}


# ------------------------------------------------------------------ البحث (Serper / SerpAPI)
def web_search(query: str, num: int = 8, gl: str = "sa", hl: str = "ar") -> list[dict]:
    try:
        key = _serper_key()
        if key:
            r = requests.post(
                "https://google.serper.dev/search",
                headers={"X-API-KEY": key, "Content-Type": "application/json"},
                json={"q": query, "num": num, "gl": gl, "hl": hl},
                timeout=15,
            )
            if r.status_code == 200:
                rows = r.json().get("organic", [])
                if rows:
                    return [{"title": x.get("title", ""), "link": x.get("link", ""), "snippet": x.get("snippet", "")} for x in rows]
        key = _serpapi_key()
        if key:
            r = requests.get(
                "https://serpapi.com/search.json",
                params={"engine": "google", "q": query, "num": num, "gl": gl, "hl": hl, "api_key": key},
                timeout=20,
            )
            if r.status_code == 200:
                return [
                    {"title": x.get("title", ""), "link": x.get("link", ""), "snippet": x.get("snippet", "")}
                    for x in r.json().get("organic_results", [])
                ]
    except Exception:
        pass
    return []


def maps_places(company: str, location: str) -> list[dict]:
    """نتائج خرائط جوجل: [{title, address, phone, website}]."""
    query = f"{company} {location}".strip()
    try:
        key = _serper_key()
        if key:
            r = requests.post(
                "https://google.serper.dev/places",
                headers={"X-API-KEY": key, "Content-Type": "application/json"},
                json={"q": query, "gl": "sa", "hl": "ar"},
                timeout=15,
            )
            if r.status_code == 200:
                rows = r.json().get("places", [])
                if rows:
                    return [
                        {
                            "title": x.get("title", ""),
                            "address": x.get("address", ""),
                            "phone": x.get("phoneNumber", ""),
                            "website": x.get("website", ""),
                        }
                        for x in rows
                    ]
        key = _serpapi_key()
        if key:
            r = requests.get(
                "https://serpapi.com/search.json",
                params={"engine": "google_maps", "type": "search", "q": query, "hl": "ar", "api_key": key},
                timeout=20,
            )
            if r.status_code == 200:
                data = r.json()
                rows = data.get("local_results") or data.get("place_results") or []
                if isinstance(rows, dict):
                    rows = [rows]
                return [
                    {
                        "title": x.get("title", ""),
                        "address": x.get("address", ""),
                        "phone": x.get("phone", ""),
                        "website": x.get("website", ""),
                    }
                    for x in rows
                ]
    except Exception:
        pass
    return []


def _blocked(host: str) -> bool:
    host = host.lower().removeprefix("www.")
    return any(host == d or host.endswith("." + d) for d in BLOCKED_DOMAINS)


def _root(url: str) -> str:
    p = urlparse(url if "//" in url else "https://" + url)
    return f"{p.scheme or 'https'}://{p.netloc}" if p.netloc else ""


def discover_website(company: str, location: str) -> str:
    for r in web_search(f'"{company}" {location} الموقع الرسمي', num=8):
        link = r.get("link", "")
        host = urlparse(link).netloc.lower().removeprefix("www.")
        if not host or _blocked(host):
            continue
        blob = f"{r.get('title', '')} {re.sub(r'[.\-]', ' ', host)}"
        if name_match(company, blob) >= MATCH_THRESHOLD:
            return _root(link)
    return ""


# ------------------------------------------------------------------ إثراء شركة واحدة
def enrich_company(company: str, location: str, use_website: bool = True, use_maps: bool = True) -> dict:
    out = {"phones": [], "emails": [], "website": "", "addresses": []}

    def add_phone(raw):
        n = normalize_phone(raw) if raw else None
        if n and n not in out["phones"]:
            out["phones"].append(n)

    website = ""
    if use_maps:
        matched = [p for p in maps_places(company, location) if name_match(company, p.get("title", "")) >= MATCH_THRESHOLD]
        for place in matched[:5]:
            add_phone(place.get("phone"))
            addr = str(place.get("address") or "").strip()
            if addr and addr not in out["addresses"]:
                out["addresses"].append(addr)
            if not website and place.get("website"):
                website = _root(str(place["website"]))

    if use_website:
        if not website:
            website = discover_website(company, location)
        if website:
            site = scrape_site(website)
            for p in site["phones"]:
                add_phone(p)
            for e in site["emails"]:
                if e not in out["emails"]:
                    out["emails"].append(e)
    out["website"] = website

    # حل أخير: مقتطفات البحث (فقط إذا لا هاتف ولا إيميل)، ومع مطابقة الاسم
    if not out["phones"] and not out["emails"] and (use_website or use_maps):
        for r in web_search(f'"{company}" {location} رقم الهاتف OR تواصل OR email', num=6):
            if name_match(company, f"{r.get('title', '')} {r.get('snippet', '')}") < MATCH_THRESHOLD:
                continue
            blob = f"{r.get('title', '')} {r.get('snippet', '')}"
            for p in find_phones(blob):
                add_phone(p)
            for e in EMAIL_RE.findall(blob):
                e = _valid_email(e)
                if e and e not in out["emails"]:
                    out["emails"].append(e)

    # إيميلات نطاق الشركة أولاً
    if website and out["emails"]:
        host = urlparse(website).netloc.lower().removeprefix("www.")
        out["emails"].sort(key=lambda e: 0 if e.endswith("@" + host) or e.endswith("." + host) else 1)
    return out


# ------------------------------------------------------------------ الإثراء على مستوى الجدول
def _build_cache(cache_df: pd.DataFrame | None, cols: dict) -> dict:
    cache: dict[str, dict] = {}
    if cache_df is None or cache_df.empty or cols["company"] not in cache_df.columns:
        return cache
    for _, row in cache_df.iterrows():
        name = str(row.get(cols["company"], "")).strip().lower()
        if is_missing(name):
            continue
        entry = cache.setdefault(name, {})
        for key in ("phone", "email", "website", "branches"):
            val = row.get(cols[key]) if cols[key] in cache_df.columns else None
            if not is_missing(val) and key not in entry:
                entry[key] = str(val).strip()
    return cache


def enrich_dataframe(
    df: pd.DataFrame,
    cols: dict,
    location: str,
    language: str = "ar",
    use_website: bool = True,
    use_maps: bool = True,
    cache_df: pd.DataFrame | None = None,
    max_companies: int | None = None,
    workers: int = 5,
    budget_seconds: int = 300,
    log=print,
) -> tuple[pd.DataFrame, dict]:
    """يملأ (الهاتف، الإيميل، الموقع، العناوين) الفارغة لكل شركة. cols: company/phone/email/website/branches."""
    stats = {"companies": 0, "from_cache": 0, "queried": 0, "phones_filled": 0, "emails_filled": 0}
    df = df.copy()
    for key in ("phone", "email", "website", "branches"):
        if cols[key] not in df.columns:
            df[cols[key]] = ""
        df[cols[key]] = df[cols[key]].astype(object)
    if cols["company"] not in df.columns or df.empty:
        return df, stats

    if max_companies is None:
        try:
            max_companies = int(os.getenv("ENRICH_MAX_COMPANIES", "30"))
        except ValueError:
            max_companies = 30

    need = df[df[cols["phone"]].map(is_missing) | df[cols["email"]].map(is_missing)]
    companies = list(dict.fromkeys(str(c).strip() for c in need[cols["company"]] if not is_missing(c)))
    stats["companies"] = len(companies)
    if not companies:
        return df, stats

    cache = _build_cache(cache_df, cols)
    found: dict[str, dict] = {}
    to_query: list[str] = []
    for company in companies:
        cached = cache.get(company.lower(), {})
        if cached:
            found[company] = {k: cached[k] for k in cached}
        if "phone" in cached and "email" in cached:
            stats["from_cache"] += 1
        else:
            to_query.append(company)

    to_query = to_query[:max_companies]
    stats["queried"] = len(to_query)
    if to_query:
        executor = ThreadPoolExecutor(max_workers=workers)
        futures = {executor.submit(enrich_company, c, location, use_website, use_maps): c for c in to_query}
        try:
            for fut in as_completed(futures, timeout=budget_seconds):
                company = futures[fut]
                try:
                    res = fut.result()
                except Exception as exc:  # شركة واحدة لا تُسقط الباقي
                    log(f"تحذير: تعذر إثراء {company}: {exc}")
                    continue
                entry = found.setdefault(company, {})
                if res["phones"] and "phone" not in entry:
                    entry["phone"] = " | ".join(res["phones"][:3])
                if res["emails"] and "email" not in entry:
                    entry["email"] = " | ".join(res["emails"][:3])
                if res["website"] and "website" not in entry:
                    entry["website"] = res["website"]
                if res["addresses"] and "branches" not in entry:
                    entry["branches"] = " | ".join(res["addresses"][:5])
        except Exception as exc:
            log(f"تحذير: انتهت مهلة الإثراء ({budget_seconds} ثانية): {exc}")
        finally:
            executor.shutdown(wait=False, cancel_futures=True)

    for idx, company in df[cols["company"]].items():
        entry = found.get(str(company).strip())
        if not entry:
            continue
        for key in ("phone", "email", "website", "branches"):
            if key in entry and is_missing(df.at[idx, cols[key]]):
                df.at[idx, cols[key]] = entry[key]
                if key == "phone":
                    stats["phones_filled"] += 1
                elif key == "email":
                    stats["emails_filled"] += 1
    return df, stats
