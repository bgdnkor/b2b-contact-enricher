"""B2B enricher core: contacts + tech stack + MX + hiring (public ATS APIs). No proxy."""
import asyncio
import html as htmllib
import ipaddress
import re
import socket
from urllib.parse import urljoin, urlparse

import httpx
import phonenumbers
from bs4 import BeautifulSoup

_CGNAT_NET = ipaddress.ip_network("100.64.0.0/10")
_BLOCKED_HOSTS = {"localhost", "paw-searxng", "metadata.google.internal"}
_BLOCKED_SUFFIXES = (".local", ".localhost", ".internal", ".lan", ".home", ".arpa")


def _is_public_ip(ip_str: str) -> bool:
    try:
        ip = ipaddress.ip_address(ip_str.strip("[]"))
        if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
            ip = ip.ipv4_mapped
        if isinstance(ip, ipaddress.IPv4Address) and ip in _CGNAT_NET:
            return False
        return ip.is_global and not (
            ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved
        )
    except ValueError:
        return False


async def _ssrf_request_hook(request: httpx.Request) -> None:
    """Block SSRF on initial requests AND every HTTP redirect hop before connecting."""
    scheme = (request.url.scheme or "").lower()
    if scheme not in ("http", "https"):
        raise httpx.UnsupportedProtocol(f"Blocked non-HTTP scheme: {scheme}")
    host = (request.url.host or "").lower().rstrip(".")
    if not host or host in _BLOCKED_HOSTS or any(host.endswith(s) for s in _BLOCKED_SUFFIXES):
        raise httpx.ConnectError(f"SSRF blocked host: {host}")
    try:
        ipaddress.ip_address(host.strip("[]"))
        if not _is_public_ip(host):
            raise httpx.ConnectError(f"SSRF blocked IP: {host}")
        return
    except ValueError:
        pass
    try:
        loop = asyncio.get_running_loop()
        infos = await loop.getaddrinfo(host, request.url.port or (443 if scheme == "https" else 80), type=socket.SOCK_STREAM)
        for info in infos:
            if info[4] and not _is_public_ip(info[4][0]):
                raise httpx.ConnectError(f"SSRF blocked resolved IP for {host}")
    except socket.gaierror:
        return

UA = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}
EMAIL = re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)*\.[a-zA-Z]{2,}")
BAD_EXT = (".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".css", ".js", ".woff", ".woff2")
SOCIAL = {
    "linkedin": r"https?://(?:[\w-]+\.)?linkedin\.com/company/[\w\-%.]+",
    "twitter": r"https?://(?:www\.)?(?:twitter|x)\.com/(?!intent/|share\b|home\b|search\b|i/)[\w-]+",
    "facebook": r"https?://(?:www\.)?facebook\.com/(?!sharer|tr\b|plugins/|dialog/)[\w.\-]+",
    "instagram": r"https?://(?:www\.)?instagram\.com/(?!p/|reel/|explore/)[\w.\-]+",
    "youtube": r"https?://(?:www\.)?youtube\.com/(?:c/|channel/|@)[\w/@\-]+",
    "github": r"https?://(?:www\.)?github\.com/(?!sponsors/|features/|marketplace/|topics/|apps/)[\w\-]+",
}
ATS = [
    ("greenhouse", r"(?:boards|job-boards)\.greenhouse\.io/(?:embed/job_board\?for=)?([\w\-]+)"),
    ("lever", r"jobs\.lever\.co/([\w\-]+)"),
    ("ashby", r"jobs\.ashbyhq\.com/([\w.\-]+)"),
    ("smartrecruiters", r"(?:careers|jobs)\.smartrecruiters\.com/([\w\-]+)"),
]
JUNK_LOCAL = re.compile(r"^[0-9a-f]{16,}", re.I)
JUNK_DOMAIN = (
    "sentry", "example.", "domain.com", "email.com", "yourcompany", "yoursite", "yourdomain",
    "company.com", "acme.com", "smith.com", "tudominio.com", "votredomaine.com", "test.com",
    "mailinator.com", "wixpress.com", "godaddy.com", "schema.org", "w3.org",
    "mastodon.social", "bsky.social", "threads.net",
)
PLACEHOLDER_LOCAL = {
    "you", "your", "name", "yourname", "user", "username", "email", "test",
    "john", "jane", "johndoe", "janedoe", "ejemplo", "exemple", "firstname", "first.last",
}
PREF = (
    "sales", "hello", "contact", "info", "hi", "business", "enterprise",
    "partnerships", "partners", "team", "support", "help", "press", "media", "pr", "careers",
)
LEGAL_EXACT = {
    "privacy", "legal", "abuse", "dpo", "gdpr", "compliance", "security",
    "terms", "copyright", "dmca", "noreply", "no-reply", "postmaster", "webmaster",
}
LEGAL_SUBSTR = (
    "privacy", "gdpr", "dpo", "legal", "abuse", "dmca", "copyright",
    "compliance", "noreply", "no-reply", "unsubscribe", "accessibility",
)
PRIMARY_LINK_RE = re.compile(
    r"(?:^|/|-)(?:contact|contact-us|about|about-us|company|press|feedback|support|help|enterprise|team|teams|imprint|impressum|customer-care)(?:/|$|\?|-)",
    re.I,
)
LEGAL_LINK_RE = re.compile(r"(?:^|/|-)(?:legal|privacy|privacy-policy|terms)(?:/|$|\?|-)", re.I)
ASSET_EXT_RE = re.compile(r"\.(?:js|css|png|jpg|jpeg|gif|svg|webp|ico|pdf|xml|json|zip|woff2?)(?:\?|$)", re.I)
US_FORMATTED_PHONE_RE = re.compile(
    r"(?<!\d)(?:\+?1[-.\s]?)?\([2-9]\d{2}\)[-.\s]?\d{3}[-.\s]\d{4}(?!\d)"
    r"|(?<!\d)\+?1[-.\s](?:800|833|844|855|866|877|888)[-.\s]\d{3}[-.\s]\d{4}(?!\d)"
)
MAX_PAGE_CHARS = 2_500_000
JSON_LD_RE = re.compile(r'<script[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', re.I | re.S)
REGULATOR_CTX_RE = re.compile(r"authority|supervisory|commission|ombudsman|regulator|data protection|apd-gba|cnil|edpb", re.I)


def norm(d: str) -> str:
    return re.sub(r"^https?://|/.*$", "", d.strip().lower()).split(":")[0].removeprefix("www.")


def _clean(text: str) -> str:
    t = htmllib.unescape(text)
    t = re.sub(r"\\u00(?:3[ce]|2[26]|27)|\\x3[ce]|%3[ce]", " ", t, flags=re.I)
    t = t.replace("&#64;", "@").replace("[at]", "@").replace("(at)", "@")
    return t


def _visible_text(html: str) -> str:
    """Extract visible text in strict O(n) time via lxml (immune to regex ReDoS)."""
    soup = BeautifulSoup(html[:MAX_PAGE_CHARS], "lxml")
    for tag in soup.find_all(["script", "style", "svg", "noscript", "template"]):
        tag.decompose()
    return _clean(soup.get_text(" ", strip=True))


def _same_brand(email_domain: str, company_domain: str) -> bool:
    if not company_domain:
        return True
    if (
        email_domain == company_domain
        or email_domain.endswith("." + company_domain)
        or company_domain.endswith("." + email_domain)
    ):
        return True
    c_root = company_domain.split(".")[0]
    e_root = email_domain.split(".")[0]
    return len(c_root) >= 4 and e_root == c_root


def _is_legal_local(loc: str) -> bool:
    return loc in LEGAL_EXACT or any(tok in loc for tok in LEGAL_SUBSTR)


def extract_emails(html: str) -> list[str]:
    t = _clean(html)
    out: set[str] = set()
    for e in EMAIL.findall(t):
        e = re.sub(r"^(?:u00[0-9a-f]{2})+", "", e.lower().strip("."))
        if "@" not in e:
            continue
        loc, dom = e.rsplit("@", 1)
        if (
            not loc
            or e.endswith(BAD_EXT)
            or JUNK_LOCAL.match(loc)
            or any(j in dom for j in JUNK_DOMAIN)
            or loc in PLACEHOLDER_LOCAL
            or re.search(r"@\d+x", e)
        ):
            continue
        out.add(e)
    return sorted(out)


def best_email(emails: list[str], domain: str = "") -> str | None:
    if not emails:
        return None

    def score(e: str):
        loc, dom = e.split("@", 1)
        own = _same_brand(dom, domain)
        legal = _is_legal_local(loc)
        pref_rank = PREF.index(loc) if loc in PREF else len(PREF)
        return (0 if own else 1, 1 if legal else 0, pref_rank, len(e))

    return sorted(emails, key=score)[0]


def extract_phones(html: str, skip_regulator_ctx: bool = False) -> list[str]:
    t = _clean(html)
    found: set[str] = set()
    for p in re.findall(r'href=["\']tel:([^"\'>]{5,30})', t, re.I):
        p = re.sub(r"%20|\s", "", p)
        try:
            n = phonenumbers.parse(p, None if p.startswith("+") else "US")
            if phonenumbers.is_valid_number(n):
                found.add(phonenumbers.format_number(n, phonenumbers.PhoneNumberFormat.E164))
        except Exception:
            pass
    # Extract structured Schema.org JSON-LD "telephone" fields via O(n) lxml parser (immune to ReDoS)
    soup = BeautifulSoup(html[:MAX_PAGE_CHARS], "lxml")
    for sc in soup.find_all("script", type=re.compile(r"application/ld\+json", re.I)):
        block = (sc.string or sc.get_text() or "")[:200_000]
        for raw in re.findall(r'"telephone"\s*:\s*"([^"]{5,30})"', block, re.I):
            try:
                n = phonenumbers.parse(raw, None if raw.strip().startswith("+") else "US")
                if phonenumbers.is_valid_number(n):
                    found.add(phonenumbers.format_number(n, phonenumbers.PhoneNumberFormat.E164))
            except Exception:
                pass
    for tag in soup.find_all(["script", "style", "svg", "noscript", "template"]):
        tag.decompose()
    vis = _clean(soup.get_text(" ", strip=True))
    for m in phonenumbers.PhoneNumberMatcher(vis, None, leniency=phonenumbers.Leniency.VALID):
        if skip_regulator_ctx and REGULATOR_CTX_RE.search(vis[max(0, m.start - 120):m.end + 120]):
            continue
        found.add(phonenumbers.format_number(m.number, phonenumbers.PhoneNumberFormat.E164))
    for match in US_FORMATTED_PHONE_RE.finditer(vis):
        if skip_regulator_ctx and REGULATOR_CTX_RE.search(vis[max(0, match.start() - 120):match.end() + 120]):
            continue
        try:
            n = phonenumbers.parse(match.group(0), "US")
            if phonenumbers.is_valid_number(n):
                found.add(phonenumbers.format_number(n, phonenumbers.PhoneNumberFormat.E164))
        except Exception:
            pass
    return sorted(found)


def extract_social(html: str) -> dict[str, str]:
    return {k: m.group(0) for k, rx in SOCIAL.items() if (m := re.search(rx, html))}


def detect_tech(html: str, headers=None) -> list[str]:
    low = html.lower()
    hdr = {k.lower(): v.lower() for k, v in (headers or {}).items()}
    server = hdr.get("server", "")
    tech: set[str] = set()

    if "wp-content" in low or "wp-includes/" in low:
        tech.add("WordPress")
    if (
        "cdn.shopify.com" in low
        or "shopify-assets.shopifycdn.com" in low
        or "myshopify.com" in low
        or "x-shopify-stage" in hdr
    ):
        tech.add("Shopify")
    if "wixstatic.com" in low or "parastorage.com" in low:
        tech.add("Wix")
    if re.search(r"website-files\.com|data-wf-site|webflow\.js", low):
        tech.add("Webflow")
    if re.search(r"static1\.squarespace\.com|squarespace-cdn\.com|<!-- this is squarespace", low):
        tech.add("Squarespace")
    if "framerusercontent.com" in low:
        tech.add("Framer")
    if re.search(r"hs-scripts\.com|hsforms\.net", low):
        tech.add("HubSpot")
    if "googletagmanager.com" in low or "google-analytics.com/g/collect" in low:
        tech.add("Google Analytics")
    if re.search(r"widget\.intercom\.io|intercomsettings|intercomcdn", low):
        tech.add("Intercom")
    if "js.stripe.com" in low:
        tech.add("Stripe")
    if "/_next/static" in low or "__next_data__" in low:
        tech.add("Next.js")
    if re.search(r"react(?:-dom|\.production|\.development)|data-reactroot|__react|/_next/static", low):
        tech.add("React")
    if "cloudflare" in server or re.search(r"cdnjs\.cloudflare|cloudflare\.com/(?:ajax|turnstile)|cdn-cgi/", low):
        tech.add("Cloudflare")
    if "vercel" in server or "x-vercel-id" in hdr:
        tech.add("Vercel")
    if "netlify" in server or "x-nf-request-id" in hdr:
        tech.add("Netlify")
    if "cdn.segment.com" in low or "segment.com/analytics" in low:
        tech.add("Segment")
    if re.search(r"js\.driftt\.com|drift\.load", low):
        tech.add("Drift")
    if "zdassets.com" in low or "zendesk.com/embeddable" in low:
        tech.add("Zendesk")
    if "client.crisp.chat" in low:
        tech.add("Crisp")
    if re.search(r"(?:us|eu)\.i\.posthog\.com|app\.posthog\.com/static", low):
        tech.add("PostHog")
    if "plausible.io/js/" in low:
        tech.add("Plausible")

    return sorted(tech)


def find_ats(html: str) -> tuple[str | None, str | None]:
    for name, rx in ATS:
        if m := re.search(rx, html):
            return name, m.group(1)
    return None, None


def _discover_links(home_html: str, final_url: str, base_domain: str) -> tuple[list[str], list[str], str | None]:
    primary: list[str] = []
    legal: list[str] = []
    careers: str | None = None
    seen: set[str] = {final_url.rstrip("/")}

    for href in re.findall(r'href=["\']([^"\'#]+)["\']', home_html, re.I):
        if href.startswith(("mailto:", "tel:", "javascript:")):
            continue
        abs_url = urljoin(final_url, href.strip())
        parsed = urlparse(abs_url)
        if parsed.scheme not in ("http", "https"):
            continue
        link_dom = norm(parsed.netloc)
        if not _same_brand(link_dom, base_domain):
            continue
        if ASSET_EXT_RE.search(parsed.path):
            continue
        clean_url = f"{parsed.scheme}://{parsed.netloc}{parsed.path}".rstrip("/")
        if clean_url in seen:
            continue
        path = parsed.path.lower()
        if not careers and re.search(r"(?:^|/|-)(?:careers|jobs)(?:/|$|-)", path):
            careers = clean_url
            seen.add(clean_url)
            continue
        if LEGAL_LINK_RE.search(path) and len(legal) < 3:
            legal.append(clean_url)
            seen.add(clean_url)
            continue
        if (
            PRIMARY_LINK_RE.search(path)
            and path.count("/") <= 2
            and len(path) <= 40
            and "/blog/" not in path
            and "/docs/" not in path
        ):
            primary.append(clean_url)
            seen.add(clean_url)

    def _prio(u: str) -> int:
        p = urlparse(u).path.lower()
        for idx, kw in enumerate(("contact", "feedback", "support", "about", "press", "enterprise", "team", "company", "help")):
            if kw in p:
                return idx
        return 99

    primary.sort(key=_prio)
    for fallback in ("/contact", "/contact-us", "/about", "/support"):
        cand = urljoin(final_url, fallback).rstrip("/")
        if cand not in seen and len(primary) < 6:
            primary.append(cand)
            seen.add(cand)

    for fallback in ("/privacy", "/legal", "/terms"):
        cand = urljoin(final_url, fallback).rstrip("/")
        if cand not in seen and len(legal) < 3:
            legal.append(cand)
            seen.add(cand)

    return primary[:6], legal[:3], careers


async def _fetch_text(c: httpx.AsyncClient, url: str) -> str:
    try:
        r = await c.get(url, headers=UA, follow_redirects=True)
        if r.status_code < 400 and "html" in r.headers.get("content-type", "text/html").lower():
            return r.text[:MAX_PAGE_CHARS]
    except Exception:
        pass
    return ""


async def mx(c: httpx.AsyncClient, domain: str) -> list[str]:
    try:
        r = await c.get(
            "https://cloudflare-dns.com/dns-query",
            params={"name": domain, "type": "MX"},
            headers={"accept": "application/dns-json"},
        )
        return [a["data"].split()[-1].rstrip(".") for a in r.json().get("Answer", []) if a.get("type") == 15]
    except Exception:
        return []


async def jobs(c: httpx.AsyncClient, ats: str, slug: str) -> list[dict]:
    try:
        if ats == "greenhouse":
            j = (await c.get(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs")).json().get("jobs", [])
            return [{"title": x["title"], "location": (x.get("location") or {}).get("name"), "url": x["absolute_url"]} for x in j]
        if ats == "lever":
            j = (await c.get(f"https://api.lever.co/v0/postings/{slug}?mode=json")).json()
            return [{"title": x["text"], "location": (x.get("categories") or {}).get("location"), "url": x["hostedUrl"]} for x in j]
        if ats == "ashby":
            j = (await c.get(f"https://api.ashbyhq.com/posting-api/job-board/{slug}")).json().get("jobs", [])
            return [{"title": x["title"], "location": x.get("location"), "url": x.get("jobUrl")} for x in j]
        if ats == "smartrecruiters":
            j = (await c.get(f"https://api.smartrecruiters.com/v1/companies/{slug}/postings")).json().get("content", [])
            return [{"title": x["name"], "location": (x.get("location") or {}).get("city"), "url": x.get("ref")} for x in j]
    except Exception:
        pass
    return []


async def enrich(c: httpx.AsyncClient, domain: str) -> dict:
    d = norm(domain)
    res: dict = {"domain": d, "ok": False}
    home_html = ""
    hdr = None
    last_err = None

    for base in (f"https://{d}", f"https://www.{d}"):
        try:
            r = await c.get(base, headers=UA, follow_redirects=True)
            if r.status_code < 400:
                home_html = r.text[:MAX_PAGE_CHARS]
                res["final_url"] = str(r.url)
                hdr = r.headers
                break
            last_err = f"HTTP {r.status_code}"
        except Exception as e:
            last_err = type(e).__name__

    if not home_html:
        if last_err:
            res["error"] = last_err
        return res

    final_domain = norm(res["final_url"])
    if final_domain.endswith("." + d):
        final_domain = d

    primary_urls, legal_urls, careers_url = _discover_links(home_html, res["final_url"], final_domain)

    # Phase 1: parallel fetch of primary contact/company pages + careers + MX lookup
    phase1_tasks = [_fetch_text(c, u) for u in primary_urls]
    careers_idx = len(phase1_tasks) if careers_url else None
    if careers_url:
        phase1_tasks.append(_fetch_text(c, careers_url))
    mx_task = mx(c, final_domain)
    phase1_results, mxs = await asyncio.gather(asyncio.gather(*phase1_tasks), mx_task)

    primary_pages = phase1_results[:len(primary_urls)]
    careers_html = phase1_results[careers_idx] if careers_idx is not None else ""
    primary_html = "\n".join([home_html, *primary_pages])

    primary_emails = extract_emails(primary_html)
    own_primary = [e for e in primary_emails if _same_brand(e.split("@", 1)[1], final_domain)]
    ext_primary = [e for e in primary_emails if not _same_brand(e.split("@", 1)[1], final_domain)]

    # Phase 2: fetch legal/privacy/terms pages if no clean non-legal own-domain email was found yet
    has_clean_own = any(not _is_legal_local(e.split("@", 1)[0]) for e in own_primary)
    legal_html = ""
    legal_own: list[str] = []
    legal_ext: list[str] = []
    if not has_clean_own and legal_urls:
        legal_pages = await asyncio.gather(*[_fetch_text(c, u) for u in legal_urls])
        legal_html = "\n".join(legal_pages)
        for e in extract_emails(legal_html):
            if _same_brand(e.split("@", 1)[1], final_domain):
                legal_own.append(e)
            else:
                legal_ext.append(e)

    combined_own = sorted(set(own_primary + legal_own))
    if combined_own:
        emails = combined_own
        other_emails = sorted(set(ext_primary + legal_ext))
    else:
        # Keep non-legal external emails from primary pages (e.g. SMBs using gmail on /contact),
        # keep third-party legal/DPO addresses (e.g. regulator/parent DPO on /privacy) in other_emails.
        emails = sorted(set(ext_primary))
        other_emails = sorted(set(legal_ext))

    phones = extract_phones(primary_html)
    if not phones and legal_html:
        phones = extract_phones(legal_html, skip_regulator_ctx=True)

    # Detect ATS across primary + careers HTML
    ats, slug = find_ats(primary_html + "\n" + careers_html)
    jl = await jobs(c, ats, slug) if ats else []

    res.update(
        ok=True,
        emails=emails,
        other_emails=other_emails,
        bestEmail=best_email(emails, final_domain),
        mx_domain=final_domain,
        phones=phones,
        social=extract_social(primary_html),
        tech=detect_tech(home_html, hdr),
        mx=mxs,
        email_provider=(
            "google"
            if any("google" in x.lower() for x in mxs)
            else "microsoft"
            if any("outlook" in x.lower() or "protection.outlook" in x.lower() for x in mxs)
            else None
        ),
        ats=ats,
        ats_slug=slug,
        open_jobs=len(jl),
        jobs=jl[:20],
    )
    return res


async def run(domains: list[str], conc: int = 6) -> list[dict]:
    sem = asyncio.Semaphore(conc)
    limits = httpx.Limits(max_connections=max(20, conc * 8), max_keepalive_connections=max(10, conc * 4))
    async with httpx.AsyncClient(
        timeout=12,
        max_redirects=5,
        limits=limits,
        event_hooks={"request": [_ssrf_request_hook]},
    ) as c:
        async def one(d: str) -> dict:
            async with sem:
                return await enrich(c, d)

        return await asyncio.gather(*[one(d) for d in domains])
