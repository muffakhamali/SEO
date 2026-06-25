#!/usr/bin/env python3
"""
StrathenX — Deep Audit module
Free (BeautifulSoup) deep crawl + ready-to-paste fix generation.
Powers the detailed PDF: developer specs + marketer content plan.
"""

import re, json, requests
from urllib.parse import urljoin, urlparse
from bs4 import BeautifulSoup

UA = {"User-Agent": "Mozilla/5.0 (compatible; StrathenX-Bot/1.0; +https://strathenx.com)"}

# ── Rendered crawl (executes JavaScript, sees the real page) ────────────────
def _url_variants(url):
    """Try the bare domain AND the www. variant — many sites have a cert/redirect
    valid only for one of them, which otherwise makes us see a 'blank' site."""
    url = url if url.startswith("http") else f"https://{url}"
    p = urlparse(url); host = p.netloc
    alt_host = host[4:] if host.startswith("www.") else "www." + host
    alt = url.replace(host, alt_host, 1)
    return [url, alt]

def render_page(url):
    """Use Chromium to render the page after JS, returning the TRUE DOM state.
    Lets us distinguish 'no images' from 'images load via JavaScript'."""
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            b = p.chromium.launch()
            ctx = b.new_context(ignore_https_errors=True)  # tolerate www/cert mismatch
            last_err = None; html = None
            for u in _url_variants(url):
                pg = ctx.new_page()
                try:
                    pg.goto(u, wait_until="domcontentloaded", timeout=20000)
                    pg.wait_for_timeout(2500)  # let JS hydrate
                    html = pg.content(); break
                except Exception as e:
                    last_err = e
                finally:
                    pg.close()
            b.close()
            if html is None:
                raise last_err or RuntimeError("nav failed")
        soup = BeautifulSoup(html, "html.parser")
        imgs = soup.find_all("img")
        missing_alt = sum(1 for i in imgs if not (i.get("alt") or "").strip())
        for s in soup(["script","style","noscript"]): s.decompose()
        words = len(soup.get_text(separator=" ", strip=True).split())
        return {
            "rendered": True,
            "images": len(imgs),
            "images_missing_alt": missing_alt,
            "word_count": words,
            "h1": [h.get_text(strip=True) for h in soup.find_all("h1")],
        }
    except Exception as e:
        print(f"  render_page error: {e}")
        return {"rendered": False}

# ── Deep crawl: homepage + key internal pages ──────────────────────────────
def deep_crawl(root_url, max_pages=6):
    root_url = root_url if root_url.startswith("http") else f"https://{root_url}"
    domain = urlparse(root_url).netloc
    session = requests.Session(); session.headers.update(UA)

    pages = []
    visited = set()
    # Start with homepage, then discover key internal pages
    to_visit = [root_url]

    # First pass: homepage to discover links (try bare + www. variant)
    try:
        r = None; last_err = None
        for u in _url_variants(root_url):
            try:
                r = session.get(u, timeout=12, allow_redirects=True)
                if r.status_code < 500 and r.text.strip(): root_url = u; domain = urlparse(u).netloc; break
            except Exception as e:
                last_err = e; continue
        if r is None: raise last_err or RuntimeError("fetch failed")
        home_soup = BeautifulSoup(r.text, "html.parser")
        # Prioritise key pages by common patterns
        priority_kw = ["service","product","about","pricing","contact","solution","feature","blog"]
        found_links = []
        for a in home_soup.find_all("a", href=True):
            href = urljoin(root_url, a["href"].split("#")[0])
            if urlparse(href).netloc == domain and href not in found_links:
                found_links.append(href)
        # Sort: priority pages first
        def score(u):
            ul = u.lower()
            return -sum(1 for k in priority_kw if k in ul)
        found_links.sort(key=score)
        to_visit = [root_url] + [l for l in found_links if l != root_url][:max_pages-1]
    except Exception as e:
        print(f"  deep_crawl homepage error: {e}")
        return {"domain": domain, "pages": [], "error": str(e)}

    for url in to_visit[:max_pages]:
        if url in visited: continue
        visited.add(url)
        try:
            r = session.get(url, timeout=12, allow_redirects=True)
            pages.append(analyse_page(url, r.text, r.status_code, domain, session))
        except Exception as e:
            pages.append({"url": url, "error": str(e), "status": 0})

    return {"domain": domain, "pages": pages, "pages_crawled": len(pages)}

def analyse_page(url, html, status, domain, session):
    soup = BeautifulSoup(html, "html.parser")

    # Title & meta
    title = soup.title.string.strip() if soup.title and soup.title.string else ""
    meta_desc = ""
    md = soup.find("meta", attrs={"name": "description"})
    if md: meta_desc = (md.get("content") or "").strip()

    # Canonical
    canonical = ""
    cl = soup.find("link", attrs={"rel": "canonical"})
    if cl: canonical = cl.get("href", "")

    # Headings hierarchy
    headings = {f"h{i}": [h.get_text(strip=True) for h in soup.find_all(f"h{i}")] for i in range(1, 4)}

    # Images with alt audit
    imgs = soup.find_all("img")
    images = []
    missing_alt = 0
    for img in imgs:
        alt = img.get("alt")
        src = img.get("src", "")
        has_alt = bool(alt and alt.strip())
        if not has_alt: missing_alt += 1
        images.append({"src": src[:80], "alt": alt or "", "has_alt": has_alt})

    # Open Graph
    og = {}
    for tag in soup.find_all("meta", property=re.compile("^og:")):
        og[tag.get("property")] = tag.get("content", "")

    # Schema
    schema_blocks = soup.find_all("script", attrs={"type": "application/ld+json"})
    schema_types = []
    for sb in schema_blocks:
        try:
            data = json.loads(sb.string)
            if isinstance(data, dict):
                t = data.get("@type")
                if t: schema_types.append(t if isinstance(t, str) else ",".join(t))
        except: pass

    # Links + social profiles (read straight from the site's own anchors —
    # the reliable way to find socials; a web search misses login-walled pages)
    SOCIAL_HOSTS = {
        "linkedin.com": "LinkedIn", "twitter.com": "X/Twitter", "x.com": "X/Twitter",
        "facebook.com": "Facebook", "instagram.com": "Instagram", "youtube.com": "YouTube",
        "tiktok.com": "TikTok", "pinterest.com": "Pinterest",
    }
    internal, external = 0, 0
    social_links = {}
    for a in soup.find_all("a", href=True):
        href = a["href"]
        if href.startswith("#") or href.startswith("mailto:") or href.startswith("tel:"): continue
        full = urljoin(url, href)
        host = urlparse(full).netloc.lower().replace("www.", "")
        if urlparse(full).netloc == domain: internal += 1
        else: external += 1
        for sh, name in SOCIAL_HOSTS.items():
            if host == sh or host.endswith("." + sh):
                # keep the first/cleanest link per platform, skip share/intent URLs
                if name not in social_links and "share" not in full and "intent" not in full:
                    social_links[name] = full

    # Word count (visible text)
    for s in soup(["script", "style", "noscript"]): s.decompose()
    text = soup.get_text(separator=" ", strip=True)
    word_count = len(text.split())

    # Viewport (mobile)
    has_viewport = bool(soup.find("meta", attrs={"name": "viewport"}))

    return {
        "url": url,
        "status": status,
        "title": title,
        "title_len": len(title),
        "meta_desc": meta_desc,
        "meta_desc_len": len(meta_desc),
        "canonical": canonical,
        "headings": headings,
        "h1_count": len(headings["h1"]),
        "images_total": len(images),
        "images_missing_alt": missing_alt,
        "images": images[:20],
        "og_tags": og,
        "og_present": len(og) > 0,
        "schema_types": schema_types,
        "internal_links": internal,
        "external_links": external,
        "social_links": social_links,
        "word_count": word_count,
        "has_viewport": has_viewport,
    }

# ── Generate ready-to-paste fixes ──────────────────────────────────────────
def generate_schema(domain, business_desc, biz_type, title, location, phone=""):
    """Generate ready-to-paste JSON-LD schema markup."""
    name = title.split("|")[0].split("—")[0].split("-")[0].strip() or domain.split(".")[0].title()
    base = {
        "@context": "https://schema.org",
        "@type": "Organization" if biz_type != "local" else "LocalBusiness",
        "name": name,
        "url": f"https://{domain}",
        "description": business_desc[:200],
    }
    if biz_type == "local":
        base["address"] = {
            "@type": "PostalAddress",
            "addressLocality": location.split(",")[0].strip(),
            "addressCountry": location.split(",")[-1].strip(),
        }
        base["telephone"] = phone or "+91-XXXXXXXXXX  (← add your phone)"
        base["priceRange"] = "$$"
    return json.dumps(base, indent=2)

def generate_llms_txt(domain, business_desc, title, services=None):
    name = title.split("|")[0].split("—")[0].strip() or domain.split(".")[0].title()
    lines = [
        f"# {name}",
        "",
        f"> {business_desc[:300]}",
        "",
        "## About",
        f"{name} ({domain}) — {business_desc[:200]}",
        "",
        "## Key Pages",
        f"- Homepage: https://{domain}",
        f"- About: https://{domain}/about",
        f"- Contact: https://{domain}/contact",
        "",
        "## Contact",
        f"Website: https://{domain}",
    ]
    return "\n".join(lines)

def generate_meta_rewrite(page, business_desc, location, target_keyword=None):
    """Suggest an optimised title + meta description."""
    name = (page.get("title","").split("|")[0].split("—")[0].strip()
            or page.get("url","").split("/")[-1] or "Your Business")
    kw = target_keyword or " ".join(business_desc.split()[:3])
    city = location.split(",")[0].strip()
    suggested_title = f"{kw.title()} in {city} | {name}"[:60]
    suggested_desc = f"{business_desc[:120]}. Get in touch today."[:158]
    return {
        "current_title": page.get("title","") or "(none)",
        "current_title_len": page.get("title_len",0),
        "suggested_title": suggested_title,
        "current_desc": page.get("meta_desc","") or "(none)",
        "current_desc_len": page.get("meta_desc_len",0),
        "suggested_desc": suggested_desc,
    }

# ── Build developer task list ──────────────────────────────────────────────
def build_dev_tasks(crawl, signals, biz_type, domain, business_desc, location):
    tasks = []
    pages = crawl.get("pages", [])
    home = pages[0] if pages else {}

    # HTTPS / security
    if not signals.get("headers", {}).get("hsts"):
        tasks.append({
            "priority": "High", "area": "Security",
            "task": "Enable HSTS (HTTP Strict Transport Security)",
            "current": "HSTS header not present",
            "required": "Add Strict-Transport-Security header",
            "code": 'Strict-Transport-Security: max-age=31536000; includeSubDomains'
        })

    # Schema
    if home and not home.get("schema_types"):
        tasks.append({
            "priority": "High", "area": "Structured Data",
            "task": "Add Organization/LocalBusiness schema to homepage",
            "current": "No JSON-LD schema detected on any page",
            "required": "Add this JSON-LD block inside <head>",
            "code": f'<script type="application/ld+json">\n{generate_schema(domain, business_desc, biz_type, home.get("title",""), location)}\n</script>'
        })

    # Per-page title/meta issues
    for p in pages:
        if p.get("error"): continue
        path = urlparse(p["url"]).path or "/"
        if not p.get("title"):
            tasks.append({"priority":"High","area":"On-Page","task":f"Add <title> tag to {path}",
                "current":"Missing title tag","required":"Add a unique, keyword-rich title (50-60 chars)",
                "code":f'<title>{generate_meta_rewrite(p, business_desc, location)["suggested_title"]}</title>'})
        elif p.get("title_len",0) > 65:
            tasks.append({"priority":"Medium","area":"On-Page","task":f"Shorten title on {path}",
                "current":f'{p["title_len"]} chars: "{p["title"][:50]}..."',"required":"Under 60 characters",
                "code":f'<title>{generate_meta_rewrite(p, business_desc, location)["suggested_title"]}</title>'})
        if not p.get("meta_desc"):
            mr = generate_meta_rewrite(p, business_desc, location)
            tasks.append({"priority":"Medium","area":"On-Page","task":f"Add meta description to {path}",
                "current":"Missing meta description","required":"130-160 char description",
                "code":f'<meta name="description" content="{mr["suggested_desc"]}">'})
        if p.get("h1_count",0) == 0:
            tasks.append({"priority":"High","area":"On-Page","task":f"Add an H1 heading to {path}",
                "current":"No H1 tag found","required":"Exactly one H1 with the main keyword","code":None})
        elif p.get("h1_count",0) > 1:
            tasks.append({"priority":"Medium","area":"On-Page","task":f"Fix multiple H1s on {path}",
                "current":f'{p["h1_count"]} H1 tags','required':"Use exactly one H1; convert others to H2","code":None})
        if p.get("images_missing_alt",0) > 0:
            tasks.append({"priority":"Medium","area":"Accessibility/SEO","task":f"Add alt text to {p['images_missing_alt']} images on {path}",
                "current":f'{p["images_missing_alt"]} of {p["images_total"]} images missing alt text',
                "required":"Descriptive alt text on every image","code":'<img src="..." alt="descriptive text with keyword">'})
        if not p.get("canonical"):
            tasks.append({"priority":"Low","area":"Technical","task":f"Add canonical tag to {path}",
                "current":"No canonical tag","required":"Self-referencing canonical",
                "code":f'<link rel="canonical" href="{p["url"]}">'})
        if not p.get("has_viewport"):
            tasks.append({"priority":"High","area":"Mobile","task":f"Add viewport meta to {path}",
                "current":"No viewport tag — page not mobile-optimised","required":"Add viewport meta",
                "code":'<meta name="viewport" content="width=device-width, initial-scale=1">'})

    # llms.txt
    if signals.get("llms_txt_status", 404) == 404:
        tasks.append({"priority":"Medium","area":"AI Search","task":"Create /llms.txt file",
            "current":"No llms.txt — AI tools (ChatGPT, Perplexity) can't describe your business",
            "required":"Add llms.txt at domain root",
            "code":generate_llms_txt(domain, business_desc, home.get("title",""))})

    # Dedupe & sort by priority
    order = {"High":0,"Medium":1,"Low":2}
    tasks.sort(key=lambda t: order.get(t["priority"],3))
    return tasks

# ── Build marketer task list ───────────────────────────────────────────────
def build_marketer_tasks(missing_kws, quick_wins, ranked, biz_type, domain, business_desc, location):
    tasks = []
    city = location.split(",")[0].strip()

    # Content briefs for top missing keywords
    for kw in missing_kws[:5]:
        tasks.append({
            "type": "New Page",
            "keyword": kw["keyword"],
            "volume": kw["volume"],
            "why": f"{kw['comp_domain']} ranks #{kw['comp_pos']} for this — you have nothing targeting it",
            "brief": {
                "url": f"/{kw['keyword'].replace(' ','-').lower()[:40]}/",
                "title": f"{kw['keyword'].title()} | {domain.split('.')[0].title()}"[:60],
                "word_count": "1,200+ words" if kw["volume"] > 1000 else "800+ words",
                "structure": [
                    f"H1: {kw['keyword'].title()}",
                    f"Intro: answer '{kw['keyword']}' in the first 100 words",
                    "H2: What it is / overview",
                    "H2: Key details (use related terms naturally)",
                    "H2: FAQ — 5 questions people ask",
                    "CTA matching the page goal",
                ],
            }
        })

    # Quick win optimisations
    for qw in quick_wins[:3]:
        tasks.append({
            "type": "Optimise Existing",
            "keyword": qw["keyword"],
            "volume": qw["volume"],
            "why": f"Already ranking #{qw['position']} — small push to reach page 1",
            "brief": {
                "action": f"Find the page ranking for '{qw['keyword']}' and add 200-300 words of depth",
                "checklist": [
                    "Add the keyword to the H1 if missing",
                    "Add an FAQ section targeting related questions",
                    "Add 2-3 internal links from other pages using this keyword as anchor text",
                    "Ensure keyword is in the title, meta description, and first paragraph",
                ],
            }
        })

    return tasks
