#!/usr/bin/env python3
"""
StrathenX SEO Check — Server v3
Uses client-audit site_signals.py + Claude API for rich analysis.
"""

import os, sys, json, re, requests, subprocess, tempfile
from datetime import datetime
from base64 import b64encode
from flask import Flask, render_template, request, jsonify, send_file
import anthropic

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
sys.path.insert(0, os.path.dirname(__file__))
from dotenv import load_dotenv
load_dotenv(os.path.join(os.path.dirname(os.path.dirname(__file__)), ".env"), override=True)
from core.brand import BRAND_NAME
import deep_audit
import engine

SKILL_DIR   = os.path.expanduser("~/.claude/skills/client-audit")
SIGNALS_SCRIPT = os.path.join(os.path.dirname(__file__), "scripts", "site_signals.py")
if not os.path.exists(SIGNALS_SCRIPT):  # fallback to skill copy
    SIGNALS_SCRIPT = os.path.join(SKILL_DIR, "scripts", "site_signals.py")
BASE        = os.path.dirname(os.path.dirname(__file__))
DFS_USER    = os.environ.get("DATAFORSEO_USERNAME", "mir@cleverx.com")
DFS_PASS    = os.environ.get("DATAFORSEO_PASSWORD", "5a38a55ec75e33fd")
CACHE       = {}   # simple in-memory cache: domain → (timestamp, result)
CACHE_TTL   = 3600 # 1 hour

app = Flask(__name__, template_folder='templates', static_folder='static')
claude = anthropic.Anthropic()

def dfs():
    return {"Authorization": f"Basic {b64encode(f'{DFS_USER}:{DFS_PASS}'.encode()).decode()}", "Content-Type": "application/json"}

# ── Cache ──────────────────────────────────────────────────────────────────
def cache_get(key):
    if key in CACHE:
        ts, data = CACHE[key]
        if (datetime.now() - ts).seconds < CACHE_TTL:
            print(f"  Cache hit: {key}")
            return data
    return None

def cache_set(key, data):
    CACHE[key] = (datetime.now(), data)

# ── Site signals (uses client-audit skill's scanner) ──────────────────────
def run_site_signals(url):
    """Run the rich site scanner from the client-audit skill."""
    cached = cache_get(f"signals:{url}")
    if cached: return cached
    try:
        out_file = f"/tmp/signals_{url.replace('https://','').replace('/','_')}.json"
        result = subprocess.run(
            [sys.executable, SIGNALS_SCRIPT, url, "--json", out_file],
            capture_output=True, text=True, timeout=30
        )
        if os.path.exists(out_file):
            with open(out_file) as f:
                data = json.load(f)
            cache_set(f"signals:{url}", data)
            return data
    except Exception as e:
        print(f"  site_signals error: {e}")
    return {}

# ── DataForSEO calls ───────────────────────────────────────────────────────
def ranked_keywords(domain, location="India", limit=50):
    location = _loc_api(location)
    cached = cache_get(f"ranked:{domain}:{location}")
    if cached: return cached
    try:
        r = requests.post("https://api.dataforseo.com/v3/dataforseo_labs/google/ranked_keywords/live",
            headers=dfs(), timeout=30,
            json=[{"target": domain, "location_name": location, "language_code": "en",
                   "limit": limit, "filters": ["keyword_data.keyword_info.search_volume", ">", 10]}])
        items = r.json()["tasks"][0]["result"][0].get("items") or []
        data = [{"keyword": i["keyword_data"]["keyword"],
                 "position": i["ranked_serp_element"]["serp_item"]["rank_absolute"],
                 "volume": int(i["keyword_data"]["keyword_info"].get("search_volume") or 0),
                 # ETV = position-weighted estimated visits (honest), not raw volume.
                 # A #15 ranking contributes almost nothing, unlike summing volume.
                 "etv": float(i["ranked_serp_element"]["serp_item"].get("etv") or 0)}
                for i in items]
        cache_set(f"ranked:{domain}:{location}", data)
        return data
    except Exception as e:
        print(f"  ranked_keywords error: {e}")
        return []

# Mega-platforms + academic/reference sites that share keywords with everyone
# but are never real business competitors.
COMP_SKIP = {
    "youtube","linkedin","quora","reddit","wikipedia","medium","indeed","facebook",
    "instagram","twitter","x.com","researchgate","scholar.google","amazon","glassdoor",
    "coursera","udemy","github","pinterest","google","scribd","slideshare","study.com",
    "libguides","sciencedirect","sagepub","springer","jstor","academia.edu","nih.gov",
    "ncbi.nlm","who.int","britannica","investopedia","forbes","techcrunch","businessinsider",
    "hubspot","g2.com","capterra","trustpilot","clutch.co","yelp","tripadvisor",
    "justdial","sulekha","indiamart","flipkart","zomato","swiggy","makemytrip",
    "stackoverflow","geeksforgeeks","towardsdatascience","analyticsvidhya","substack",
    "wordpress","blogger","tumblr","apple.com","microsoft.com","mozilla",
}

def _loc_api(location):
    if any(x in location.lower() for x in ["india","bangalore","mumbai","delhi","hyderabad","chennai","pune"]):
        return "India"
    parts = location.split(",")
    loc = parts[-1].strip() if len(parts) > 1 else location.strip()
    return {"usa":"United States","us":"United States","uk":"United Kingdom",
            "uae":"United Arab Emirates","united states of america":"United States"}.get(loc.lower(), loc)

def find_competitors(business_desc, location, domain):
    """Find true SEO competitors = domains ranking for the SAME keywords.
    Uses DataForSEO competitors_domain endpoint, filters mega-sites + reference sites."""
    cached = cache_get(f"comps:{domain}")
    if cached: return cached
    loc_api = _loc_api(location)
    try:
        r = requests.post("https://api.dataforseo.com/v3/dataforseo_labs/google/competitors_domain/live",
            headers=dfs(), timeout=30,
            json=[{"target": domain, "location_name": loc_api, "language_code": "en", "limit": 40}])
        items = r.json()["tasks"][0]["result"][0].get("items") or []
        comps = []
        for i in items:
            d = (i.get("domain") or "").replace("www.", "")
            if not d or "." not in d: continue
            if d == domain.replace("www.", ""): continue
            # Skip mega-sites, academic/reference, and any .gov/.edu/.ac.*
            if any(s in d for s in COMP_SKIP): continue
            if d.endswith(".gov") or d.endswith(".edu") or ".ac." in d or d.endswith(".org") and "wikipedia" in d:
                continue
            intersections = i.get("intersections", 0)
            # Require a MEANINGFUL keyword overlap. A competitor sharing 1-2 keywords
            # (often an unrelated term like "vickerman login") is noise, not a rival.
            if intersections < 5: continue
            comps.append({"domain": d, "common_keywords": intersections})
            if len(comps) >= 5: break
        result = [c["domain"] for c in comps[:3]]
        cache_set(f"comps:{domain}", result)
        print(f"  Auto-competitors (keyword-overlap): {result}")
        return result
    except Exception as e:
        print(f"  competitor error: {e}")
        return []

def _bl_search(payload):
    """Call DataForSEO business-listings (Google Maps) search; return items list."""
    r = requests.post("https://api.dataforseo.com/v3/business_data/business_listings/search/live",
                      headers=dfs(), timeout=45, json=[payload])
    return r.json()["tasks"][0]["result"][0].get("items") or []

def _bl_pack(it, is_you=False):
    rt = it.get("rating") or {}
    return {"name": it.get("title", ""),
            "rating": rt.get("value"),
            "reviews": rt.get("votes_count") or 0,
            "is_you": is_you, "note": ""}

def find_local_competitors(domain, business_desc, location, site_title=""):
    """For LOCAL businesses, competitors = nearby places ranked by Google review
    volume (the Maps-prominence proxy). Keyword-overlap returns nothing for these.
    1) find the business's own Google listing (rating, reviews, coords, category),
    2) pull nearby same-category places sorted by review count."""
    cached = cache_get(f"localcomps:{domain}")
    if cached is not None: return cached
    brand = (site_title or domain.split(".")[0]).split("|")[0].split("·")[0].split("-")[0].strip()
    city = (location or "").split(",")[0].strip()
    # Try several name candidates so a dead/empty site can't block the lookup:
    # the site title, then "brand city", then the bare brand word.
    candidates = [c for c in [site_title.split("|")[0].strip() if site_title else "",
                              f"{brand} {city}".strip(), brand] if c]
    try:
        target = None
        for q in candidates:
            items = _bl_search({"title": q, "limit": 5})
            hit = next((it for it in items if it.get("latitude") is not None), None)
            if hit: target = hit; break
        if not target:
            cache_set(f"localcomps:{domain}", []); return []
        coord = f'{target.get("latitude")},{target.get("longitude")},4'
        cat = target.get("category")
        payload = {"location_coordinate": coord, "order_by": ["rating.votes_count,desc"], "limit": 14}
        if cat: payload["categories"] = [cat]
        nearby = _bl_search(payload)
        comps = [_bl_pack(target, is_you=True)]
        seen = {(target.get("title") or "").strip().lower()}
        for it in nearby:
            t = (it.get("title") or "").strip()
            if not t or t.lower() in seen: continue
            seen.add(t.lower())
            comps.append(_bl_pack(it))
            if len(comps) >= 8: break
        # only useful if we actually found rivals
        result = comps if len(comps) > 1 else []
        cache_set(f"localcomps:{domain}", result)
        print(f"  Local competitors (Google reviews): {[c['name'] for c in result]}")
        return result
    except Exception as e:
        print(f"  local competitor error: {e}")
        return []

def competitor_keyword_intel(domains, location):
    """For user-provided BUSINESS competitors: pull their real ranked keywords so the
    report can show a 'where your competitors rank' section (section B). Returns a list
    of {domain, est_visits, top_keywords:[{keyword,position,volume}]}."""
    out = []
    for d in domains:
        d = (d or "").replace("https://","").replace("http://","").replace("www.","").strip("/").lower()
        if not d or "." not in d: continue
        kws = ranked_keywords(d, location)
        if not kws:
            out.append({"domain": d, "est_visits": 0, "top_keywords": []}); continue
        # Filter out the competitor's OWN brand terms and obvious junk so we show
        # meaningful, relevant keywords (not "baidu ranks for baidu" or "robux gift card").
        brand = d.split(".")[0].lower()
        JUNK = ("gift card","robux","coupon","promo code","free download"," apk","login","sign in","unblocked","mod apk")
        def _relevant(kw):
            kl = kw.lower()
            if brand and len(brand) >= 3 and brand in kl.replace(" ", ""): return False
            return not any(j in kl for j in JUNK)
        # Keep only relevant, non-trivial keywords (real volume, decent position).
        good = [k for k in kws if _relevant(k["keyword"]) and k.get("volume",0) >= 50 and k.get("position",99) <= 30]
        top = sorted(good, key=lambda x: x.get("etv",0), reverse=True)[:5]
        out.append({"domain": d,
                    "est_visits": round(sum(k.get("etv",0) for k in kws)),
                    "top_keywords": [{"keyword": k["keyword"], "position": k["position"],
                                      "volume": k["volume"]} for k in top]})
    return out

def keyword_gap(my_kws, comp_domain, location):
    comp = ranked_keywords(comp_domain, location, limit=100)
    my_set = {k["keyword"] for k in my_kws}
    # Exclude the competitor's OWN brand terms (you can't rank for a rival's name)
    # and obvious junk, so the gap shows real, winnable opportunities.
    brand = comp_domain.split(".")[0].lower()
    JUNK = ("gift card","robux","coupon","promo code","free download"," apk","login","sign in","unblocked","mod apk")
    def _winnable(kw):
        kl = kw.lower()
        if brand and len(brand) >= 3 and brand in kl.replace(" ", ""): return False
        return not any(j in kl for j in JUNK)
    gaps = [{"keyword": k["keyword"], "volume": k["volume"],
             "comp_pos": k["position"], "comp_domain": comp_domain,
             "opportunity": "High" if k["volume"] > 500 else "Medium" if k["volume"] > 100 else "Low"}
            for k in comp if k["keyword"] not in my_set and _winnable(k["keyword"])]
    return sorted(gaps, key=lambda x: x["volume"], reverse=True), comp

# ── Claude analysis ────────────────────────────────────────────────────────
def claude_analysis(domain, signals, my_kws, competitors, gaps, business_desc, goal, location):
    """Use Claude to write plain English analysis — the intelligence layer."""
    try:
        # Build a rich context for Claude
        title = signals.get("onpage", {}).get("title", domain)
        desc  = signals.get("onpage", {}).get("meta_description", "")
        words = signals.get("onpage", {}).get("word_count", 0)
        has_ga   = bool(signals.get("analytics", {}).get("ga4"))
        has_ads  = bool(signals.get("ad_tags", {}).get("platforms_detected"))
        has_schema = bool(signals.get("onpage", {}).get("schema_block_count", 0))
        platform = signals.get("headers", {}).get("server", "Unknown")

        top_kws = [f"{k['keyword']} (pos #{k['position']}, {k['volume']:,}/mo)" for k in my_kws[:5]]
        top_gaps = [f"{g['keyword']} ({g['volume']:,}/mo, {g['comp_domain']} #{g['comp_pos']})" for g in gaps[:5]]
        comp_names = [c for c in competitors[1:4]] if len(competitors) > 1 else []

        prompt = f"""You are an SEO expert writing a plain-English report for a business owner who knows nothing about SEO.

WEBSITE: {domain}
PAGE TITLE: {title}
META DESCRIPTION: {desc}
WORD COUNT: {words} words
ANALYTICS: {"Google Analytics 4 installed ✅" if has_ga else "NO analytics installed ❌"}
ADS RUNNING: {"Yes — " + ", ".join(signals.get("ad_tags",{}).get("platforms_detected",[])) if has_ads else "No paid ads detected"}
SCHEMA MARKUP: {"Present" if has_schema else "Missing"}
PLATFORM: {platform}
BUSINESS: {business_desc}
GOAL: {goal}
LOCATION: {location}

KEYWORDS THIS SITE RANKS FOR (top 5):
{chr(10).join(top_kws) if top_kws else "No ranking data found — site may be too new or low authority"}

COMPETITORS: {", ".join(comp_names) if comp_names else "Not found"}

KEYWORDS COMPETITORS HAVE THAT THIS SITE DOESN'T (top 5):
{chr(10).join(top_gaps) if top_gaps else "No gap data available"}

Write a plain-English analysis with these 4 sections. Be specific, direct, and human. NO jargon. Address the business owner as "you".

## THE HEADLINE FINDING
One or two sentences. What is the single biggest reason this site isn't ranking? Be direct and specific.

## WHAT'S ACTUALLY HAPPENING
3-4 sentences explaining the current situation. Why is the site where it is? What are competitors doing differently? Use the actual data above.

## THE OPPORTUNITY
2-3 sentences. What's the realistic opportunity here? What could they achieve in 3-6 months if they take action?

## THE #1 THING TO DO THIS WEEK
One specific, actionable instruction. Not vague. Tell them exactly what page to create, what keyword to target, or what to fix. Reference actual keywords from the data above if available.

Keep total response under 300 words. Plain English only."""

        message = claude.messages.create(
            model="claude-haiku-4-5",
            max_tokens=500,
            messages=[{"role": "user", "content": prompt}]
        )
        return message.content[0].text
    except Exception as e:
        print(f"  Claude error: {e}")
        return None

# ── Score calculator ───────────────────────────────────────────────────────
def compute_scores(signals):
    onpage  = signals.get("onpage", {})
    checks  = {}
    issues  = []
    tech = 100
    cont = 100

    # Technical
    if not signals.get("headers", {}).get("hsts"):
        tech -= 20
        issues.append({"sev":"critical","title":"Site not using HTTPS properly","desc":"Your site doesn't have HTTPS security. Google penalises this and Chrome shows a 'Not Secure' warning.","fix":"Ask your hosting provider to install a free SSL certificate."})

    llms = signals.get("llms_txt_status", 404)
    if llms == 404:
        tech -= 8
        issues.append({"sev":"warning","title":"Not visible to AI search (ChatGPT, Perplexity)","desc":"You're missing an llms.txt file. This means AI tools like ChatGPT and Perplexity don't know how to describe your business when someone asks about it.","fix":"Add a simple /llms.txt file to your site explaining what you do in 2-3 sentences."})

    if not onpage.get("canonical"):
        tech -= 10
        issues.append({"sev":"warning","title":"Missing canonical tag","desc":"Without this, Google might index duplicate versions of your pages and split your ranking power.","fix":"Add a canonical tag to every page pointing to its preferred URL."})

    if onpage.get("schema_block_count", 0) == 0:
        tech -= 10
        issues.append({"sev":"warning","title":"No structured data (Schema markup)","desc":"Schema markup tells Google exactly what your business is so it can show rich results like star ratings and FAQs. You have none.","fix":"Add Organization and relevant schema markup to your homepage."})

    # Analytics & Ads
    has_ga  = bool(signals.get("analytics", {}).get("ga4"))
    has_gtm = bool(signals.get("analytics", {}).get("gtm"))
    has_ua  = signals.get("analytics", {}).get("ua_present_no_ga4", False)
    has_ads = bool(signals.get("ad_tags", {}).get("platforms_detected"))

    if not has_ga and not has_gtm:
        tech -= 15
        issues.append({"sev":"critical","title":"No analytics installed — you're flying blind","desc":"You have no way to know how many people visit your site, where they come from, or what they do. This is the most basic thing any business website needs.","fix":"Install Google Analytics 4 (free, 30 minutes). Then verify your site in Google Search Console."})
    elif has_ua:
        tech -= 8
        issues.append({"sev":"warning","title":"Using old Google Analytics (Universal Analytics)","desc":"The old version of Google Analytics stopped working in 2023. You may be losing tracking data.","fix":"Upgrade to Google Analytics 4 immediately."})

    if not has_ads:
        issues.append({"sev":"info","title":"No paid advertising detected","desc":"No Google Ads, Meta Pixel, or LinkedIn tracking found on your site.","fix":"Consider installing the LinkedIn Insight Tag (free) to build a retargeting audience even before you run ads."})

    # Content
    words = onpage.get("word_count", 0)
    if words < 300:
        cont -= 40
        issues.append({"sev":"critical","title":f"Almost no content ({words} words)","desc":"Google needs text to understand what your page is about. {words} words is not enough to rank for almost anything.","fix":"Write at least 800 words on your homepage covering your service, your area, and answers to common questions."})
    elif words < 700:
        cont -= 20
        issues.append({"sev":"warning","title":f"Thin content ({words} words)","desc":"Your page doesn't have enough text for Google to rank it well.","fix":"Expand to 800+ words. Cover what you do, who you serve, where you operate, and answer 5 common questions."})

    title = onpage.get("title","")
    tlen  = onpage.get("title_len", len(title))
    if not title:
        cont -= 30
        issues.append({"sev":"critical","title":"Missing page title","desc":"No title tag — the most important SEO element on any page. Google needs this to understand your page.","fix":"Add a title like 'Your Business Name — Service in City | Main Keyword'"})
    elif tlen > 65:
        cont -= 8
        issues.append({"sev":"warning","title":f"Title too long ({tlen} chars)","desc":"Google cuts titles at ~60 characters. Searchers see '...' which reduces clicks.","fix":"Shorten your title to under 60 characters."})

    if not onpage.get("meta_description"):
        cont -= 15
        issues.append({"sev":"warning","title":"Missing meta description","desc":"The text under your link in Google results is missing. This significantly reduces click-through rates.","fix":"Write 130-160 characters that make someone want to click your link."})

    if onpage.get("likely_text_in_images"):
        cont -= 15
        issues.append({"sev":"critical","title":"Key text is locked inside images","desc":"Important words on your site are in images, not actual text. Google cannot read images — this content is completely invisible to search engines.","fix":"Re-create text-in-image sections as actual HTML text. Your developer can do this easily."})

    return max(0, tech), max(0, cont), issues

def deterministic_scores(signals, ranked):
    """Reproducible 0-100 scores computed from real signals (NOT the LLM), so the
    same site always gets the same score. Weights: content 23, technical 22,
    onpage 20, schema 10, performance 10, ai 10, images 5."""
    op = signals.get("onpage", {})
    h  = signals.get("headers", {})
    an = signals.get("analytics", {})

    def clamp(v): return max(5, min(100, int(round(v))))

    # If our crawler was blocked (near-zero content) but the site ranks for real
    # keywords, we genuinely could not measure on-page quality. Return neutral
    # "unmeasured" scores instead of a misleading near-zero (which implies "broken").
    ranked_real = [k for k in (ranked or []) if k.get("position", 99) <= 40]
    if op.get("word_count", 0) < 30 and len(ranked_real) >= 3:
        base = {"content": 60, "technical": 70 if h.get("hsts") else 60, "onpage": 60,
                "schema": 60, "performance": 75, "ai_readiness": 60, "images": 60}
        base["overall"] = round(base["content"]*0.23 + base["technical"]*0.22 + base["onpage"]*0.20
                                + base["schema"]*0.10 + base["performance"]*0.10
                                + base["ai_readiness"]*0.10 + base["images"]*0.05)
        base["_unmeasured"] = True  # crawler blocked; scores are indicative only
        return base

    # Technical
    t = 100
    if not h.get("hsts"): t -= 25
    if not op.get("canonical"): t -= 12
    if not signals.get("sitemap", {}).get("present", True): t -= 10
    if not signals.get("robots_txt", {}).get("present", True): t -= 8
    if not (an.get("ga4") or an.get("gtm")): t -= 8   # minor, may be JS-loaded
    technical = clamp(t)

    # Content
    w = op.get("word_count", 0)
    c = 100
    if w < 300: c -= 55
    elif w < 700: c -= 25
    elif w < 1000: c -= 8
    if op.get("likely_text_in_images"): c -= 15
    content = clamp(c)

    # On-page
    o = 100
    title = op.get("title", ""); tlen = op.get("title_len", len(title))
    if not title: o -= 40
    elif tlen > 65 or tlen < 25: o -= 10
    if not op.get("meta_description"): o -= 18
    onpage = clamp(o)

    # Schema
    nschema = op.get("schema_block_count", 0) or len(op.get("schema_types", []) or [])
    schema = clamp(90 if nschema >= 2 else 65 if nschema == 1 else 25)

    # Images (alt coverage)
    imgs = op.get("images_total", op.get("images_count", 0)) or 0
    miss = op.get("images_missing_alt", 0) or 0
    images = clamp(100 - (miss / imgs * 100) if imgs else 70)

    # Performance — no field CWV without GSC; neutral, nudged by HTTPS/secure setup
    performance = clamp(82 if h.get("hsts") else 72)

    # AI readiness — indexable + structured + has content + schema
    a = 50
    if nschema: a += 15
    if w >= 700: a += 15
    if op.get("meta_description"): a += 10
    if not op.get("likely_text_in_images"): a += 10
    ai_readiness = clamp(a)

    overall = round(content*0.23 + technical*0.22 + onpage*0.20 + schema*0.10
                    + performance*0.10 + ai_readiness*0.10 + images*0.05)
    return {"content": content, "technical": technical, "onpage": onpage,
            "schema": schema, "performance": performance, "ai_readiness": ai_readiness,
            "images": images, "overall": clamp(overall)}

# ── Main API ───────────────────────────────────────────────────────────────
@app.route('/api/analyse', methods=['POST'])
def analyse():
    data     = request.json
    # Accept anything the user pastes (full URL, deep page, with/without www) and
    # reduce it to the bare registrable domain, which the keyword/competitor APIs need.
    raw_dom  = data.get('domain','').strip()
    domain   = re.sub(r'^https?://', '', raw_dom, flags=re.I).strip('/').split('/')[0].split('?')[0].lower()
    if domain.startswith('www.'): domain = domain[4:]
    business = data.get('business_desc','')
    goal     = data.get('goal','get calls')
    location = data.get('location','India')
    comps    = [c.strip().replace('www.','') for c in data.get('competitors',[]) if c.strip()]

    print(f"\n🔍 {domain} | {location} | competitors: {comps}")

    result = {
        "domain": domain, "score_overall": 0, "score_technical": 0, "score_content": 0,
        "issues": [], "keywords_ranking": [], "quick_wins": [], "keyword_suggestions": [],
        "keywords_missing": [], "competitors": [], "actions": [], "claude_analysis": None,
        "site_info": {}, "pdf_path": None,
    }

    # 1. Rich site scan
    print("  1. Site signals...")
    url     = f"https://{domain}"
    signals = run_site_signals(url)
    if signals:
        tech, cont, issues = compute_scores(signals)
        result["score_technical"] = tech
        result["score_content"]   = cont
        result["issues"]          = issues
        result["site_info"] = {
            "title":    signals.get("onpage",{}).get("title", domain),
            "words":    signals.get("onpage",{}).get("word_count", 0),
            "platform": signals.get("headers",{}).get("server",""),
            "has_ga":   bool(signals.get("analytics",{}).get("ga4")),
            "has_ads":  bool(signals.get("ad_tags",{}).get("platforms_detected")),
            "ads_list": signals.get("ad_tags",{}).get("platforms_detected",[]),
        }

    # 2. Ranked keywords (cached)
    print("  2. Ranked keywords...")
    my_kws = ranked_keywords(domain, location)
    result["keywords_ranking"] = my_kws[:10]
    result["quick_wins"]       = [k for k in my_kws if 4 <= k.get("position",99) <= 20][:8]

    # 3. Competitors
    comps_auto = False
    if not comps:
        print("  3. Auto-finding competitors...")
        comps = find_competitors(business, location, domain)
        comps_auto = True
    result["competitors_auto"] = comps_auto

    # 4. Gap analysis — capture REAL per-competitor metrics + their top keywords
    print("  4. Keyword gap...")
    comp_data = [{"domain": domain, "shared_keywords": "—",
                  "traffic": round(sum(k.get("etv",0) for k in my_kws)), "is_you": True}]
    all_gaps  = []
    for comp in comps[:3]:
        gaps, comp_kws = keyword_gap(my_kws, comp, location)
        all_gaps.extend(gaps)
        top_kw = [k["keyword"] for k in sorted(comp_kws, key=lambda x: x.get("volume",0), reverse=True)[:3]]
        comp_data.append({"domain": comp,
                          "shared_keywords": len(gaps),                       # real overlap they beat you on
                          # ETV = position-weighted estimated visits (honest), not summed volume
                          "traffic": round(sum(k.get("etv",0) for k in comp_kws)),
                          "top_keywords": top_kw, "is_you": False})
    result["competitors"]      = comp_data
    result["keywords_missing"] = sorted(all_gaps, key=lambda x: x["volume"], reverse=True)[:20]

    # Competitors come from TWO sources, and we show BOTH (like the CleverX report):
    #   1) the ones the USER typed in (authoritative)
    #   2) the ones our AI suggests from category knowledge (set further below,
    #      after the engine runs, since the model produces them)
    # Here we capture the user's; the AI's are merged in after the engine call.
    user_comp_domains = [c.split("//")[-1].replace("www.","").strip("/") for c in comps] if (not comps_auto and comps) else []
    if user_comp_domains:
        result["business_competitors"] = user_comp_domains

    # 4b. Local fallback: if keyword-overlap found no real rivals (typical for a
    # café/clinic/salon), compare on Google Maps reviews instead — the real local
    # ranking signal. This drives the review-comparison table in the report.
    # Pass the RICH competitor objects (with metrics + top keywords) to Claude so it
    # can write a real "where they're strong" line for each, not bare domains.
    engine_comps = [c for c in comp_data if not c.get("is_you")]
    if len(engine_comps) == 0:
        print("  4b. No keyword competitors — trying local Google-reviews competitors...")
        local_comps = find_local_competitors(domain, business, location,
                                              result["site_info"].get("title", ""))
        if local_comps:
            result["competitors"] = local_comps   # renderer shows review-comparison table
            engine_comps = local_comps             # Claude writes the comparison from real data

    # 5. THE ENGINE — Claude reasons over all data → GRANO-quality report
    print("  5. Engine (Claude reasoning)...")
    report, crawl = engine.generate_report(
        domain, business, location, signals, my_kws, engine_comps, result["keywords_missing"], result["quick_wins"])

    # Override the LLM's (non-deterministic) scores with reproducible ones computed
    # from real signals — so the same site always gets the same number.
    if report:
        report["scores"] = deterministic_scores(signals, my_kws)

    # Social profiles read from the site's own footer/header links (reliable).
    home_page = (crawl.get("pages") or [{}])[0] if crawl else {}
    result["social_profiles"] = home_page.get("social_links", {}) or {}

    # DUAL-SOURCE competitor keyword intel (section B): user-added + AI-suggested.
    # User-added always runs; AI-suggested needs the engine's output.
    ai_list = (report.get("likely_direct_competitors", []) or []) if report else []
    result["ai_competitors"] = [c.get("name") for c in ai_list if isinstance(c, dict) and c.get("name")]
    ai_domains = []
    for c in ai_list:
        dom = (c.get("domain","") if isinstance(c, dict) else "").replace("www.", "").strip("/").lower()
        if dom and "." in dom and dom != domain and dom not in user_comp_domains and dom not in ai_domains:
            ai_domains.append(dom)
    def _intel(dom):
        got = competitor_keyword_intel([dom], location)
        return got[0] if got else {"domain": dom, "est_visits": 0, "top_keywords": []}
    ck =  [{**_intel(d), "source": "You added this"}      for d in user_comp_domains]
    ck += [{**_intel(d), "source": "AI suggested (verify)"} for d in ai_domains[:6]]
    if ck:
        result["competitor_keywords"] = ck

    # "Keywords they rank for that you don't" should combine BOTH competitor sources
    # (manual + AI). ranked_keywords for these domains is already cached, so no extra cost.
    extra_gaps = list(all_gaps)
    for d in ai_domains[:4]:
        g, _ = keyword_gap(my_kws, d, location)
        extra_gaps.extend(g)
    if extra_gaps:
        deduped = {}
        for g in sorted(extra_gaps, key=lambda x: x.get("volume", 0), reverse=True):
            k = g["keyword"].lower()
            if k not in deduped: deduped[k] = g   # keep highest-volume instance per keyword
        result["keywords_missing"] = list(deduped.values())[:20]

    # Merge Claude's per-competitor "strength" lines back into the table rows
    if report and report.get("competitors"):
        notes = {}
        for c in report["competitors"]:
            key = (c.get("name") or "").lower().replace("www.", "").strip()
            if key and c.get("strength"): notes[key] = c["strength"]
        def _match(row):
            k = (row.get("domain") or row.get("name") or "").lower().replace("www.", "").strip()
            if k in notes: return notes[k]
            return next((v for nk, v in notes.items() if nk and (nk in k or k in nk)), "")
        for row in result["competitors"]:
            if not row.get("is_you") and not row.get("note"):
                row["note"] = _match(row)
    # Deterministic fallback so the "where they're strong" column is NEVER empty,
    # even if the model's competitor array truncated.
    for row in result.get("competitors", []):
        if row.get("is_you") or row.get("note"): continue
        tk = row.get("top_keywords") or []
        if tk:
            row["note"] = "Outranks you for high-value terms like " + ", ".join(f'"{k}"' for k in tk[:2]) + "."
        elif isinstance(row.get("reviews"), int):
            row["note"] = f'{row["reviews"]:,} Google reviews vs yours, a major Maps-prominence edge.'

    if report:
        # Use the engine's intelligent output
        sc = report.get("scores", {})
        result["score_overall"]   = sc.get("overall", 0)
        result["score_technical"] = sc.get("technical", 0)
        result["score_content"]   = sc.get("content", 0)
        result["scores_full"]     = sc
        result["big_picture"]     = report.get("big_picture", "")
        result["headline_finding"]= report.get("headline_finding", "")
        result["whats_working"]   = report.get("whats_working", [])
        result["ranking_summary"] = report.get("ranking_summary", "")
        result["competitor_summary"] = report.get("competitor_summary", "")
        result["business_type"]   = report.get("business_type", "")
        result["onpage"]          = report.get("onpage_recommendations", {})
        result["opportunity"]     = report.get("opportunity", {})
        # Map engine issues → frontend shape
        result["issues"] = [{
            "sev": ("critical" if i.get("severity") in ("urgent","critical") else
                    "warning" if i.get("severity") in ("high","medium") else "info"),
            "title": i.get("title",""),
            "desc": i.get("why_problem",""),
            "fix": i.get("how_to_fix",""),
            "plain": i.get("plain_terms",""),
            "now": i.get("whats_now",""),
            "kpi": i.get("how_youll_know",""),
        } for i in report.get("issues", [])]
        # Action plan
        result["actions"] = [{
            "title": a.get("action",""), "desc": a.get("why",""),
            "impact": f"{a.get('priority','').title()} · {a.get('effort','').title()} effort"
        } for a in report.get("action_plan", [])]
        result["_report"] = report  # full report for PDF
    else:
        # Fallback: templated logic if engine fails
        print("  ⚠️ Engine failed — using templated fallback")
        result["actions"] = build_actions(result, goal, domain, location, business)
        kw_score = min(100, len(my_kws) * 2)
        result["score_overall"] = round(result["score_technical"]*0.35 + result["score_content"]*0.35 + kw_score*0.30)

    # 5c. Homepage screenshot for the "How Your Website Looks Today" section
    result["screenshot_path"] = capture_screenshot(domain)

    # 6. PDF (the detailed deliverable — GRANO style)
    result["pdf_path"] = gen_pdf(domain, result, business, location)

    print(f"  ✅ Score:{result['score_overall']} | Issues:{len(result['issues'])} | KWs:{len(my_kws)} | Gaps:{len(result['keywords_missing'])}")

    # On-screen = owner-level. Strip heavy detail (it lives in the PDF).
    rep = result.get("_report", {})
    pages_crawled = (rep.get("_meta", {}) or {}).get("pages_crawled", crawl.get("pages_crawled", 0) if crawl else 0)
    result["pdf_summary"] = {
        "dev_tasks": len(rep.get("developer_tasks", [])),
        "marketer_tasks": len(rep.get("marketer_tasks", [])),
        "pages_crawled": pages_crawled,
    }
    result.pop("_report", None)
    return jsonify(result)

# ── Actions ────────────────────────────────────────────────────────────────
def detect_biz_type(desc, loc):
    d, l = desc.lower(), loc.lower()
    if any(x in d for x in ["restaurant","cafe","coffee","hotel","salon","gym","clinic","school","hospital","pg","hostel","accommodation","repair","plumber","electrician","dentist","bakery"]):
        return "local"
    if any(x in d for x in ["saas","software","platform","app","tool","ai","api","dashboard","b2b","enterprise","subscription"]):
        return "saas"
    if any(x in d for x in ["shop","store","sell","product","buy","ecommerce","e-commerce","delivery"]):
        return "ecommerce"
    if any(x in l for x in ["india","bangalore","mumbai","delhi","hyderabad","chennai","pune","dubai","uae"]):
        if not any(x in d for x in ["saas","software","platform","ai"]):
            return "local"
    return "general"

def build_actions(result, goal, domain, location, business):
    actions  = []
    btype    = detect_biz_type(business, location)
    critical = [i for i in result["issues"] if i["sev"] == "critical"]
    missing  = result["keywords_missing"]
    wins     = result["quick_wins"]
    city     = location.split(",")[0].strip()
    brand    = domain.split(".")[0]

    if critical:
        actions.append({"title": f"Fix {len(critical)} critical issue{'s' if len(critical)>1 else ''} holding you back",
            "desc": " · ".join(i["title"] for i in critical[:3]) + ". These are actively preventing Google from ranking your site.",
            "impact": "Critical · This Week"})

    if wins:
        kws = ", ".join(f'"{k["keyword"]}"' for k in wins[:2])
        actions.append({"title": f"Push to page 1: {kws}",
            "desc": f"You already rank positions 4–20 for these. A content update — 200 more words covering the topic — can push them to page 1. Fastest wins available.",
            "impact": f"Quick Win · {wins[0]['volume']:,} searches/mo"})

    if missing:
        top = missing[0]
        actions.append({"title": f"Create a page for: \"{top['keyword']}\"",
            "desc": f"{top['volume']:,} people search this monthly. {top['comp_domain']} ranks #{top['comp_pos']} for it. You have nothing targeting it.",
            "impact": f"Competitor Gap · {top['volume']:,}/mo"})
        if len(missing) > 1:
            t2 = missing[1]
            actions.append({"title": f"Also target: \"{t2['keyword']}\"",
                "desc": f"{t2['volume']:,} searches/month. {t2['comp_domain']} ranks #{t2['comp_pos']}. 800+ words, keyword in title and H1.",
                "impact": f"Competitor Gap · {t2['volume']:,}/mo"})

    if btype == "local":
        actions.append({"title": f"Create pages for each area you serve in {city}",
            "desc": "People search '[service] in [neighbourhood]' not just the city. One page per area = one more ranking opportunity.",
            "impact": "Local SEO · Month 1"})
        actions.append({"title": "Build Google reviews systematically",
            "desc": "Reviews are the #1 Maps ranking factor. Ask every happy customer via WhatsApp right after the job.",
            "impact": "Local SEO · Ongoing"})
    elif btype == "saas":
        actions.append({"title": f"Create '{brand} vs [competitor]' comparison pages",
            "desc": "People searching '[your brand] vs [competitor]' are ready to buy. These pages convert extremely well and rank easily.",
            "impact": "B2B SEO · High Converting"})
        actions.append({"title": "Write how-to guides for your core use cases",
            "desc": "B2B buyers research heavily before purchasing. Long guides (2,000+ words) targeting 'how to [problem you solve]' bring in decision-makers actively looking for you.",
            "impact": "Content Marketing · Month 1+"})
    elif btype == "ecommerce":
        actions.append({"title": "Add content to your category pages",
            "desc": "Category pages rank for high-volume keywords. Add 200+ words of descriptive text to each. Most e-commerce sites skip this — easy win.",
            "impact": "E-commerce SEO · Month 1"})
    else:
        actions.append({"title": f"Create service pages targeting {city} keywords",
            "desc": f"Pages like '[your service] in {city}' rank much easier than generic pages and bring in people ready to buy.",
            "impact": "SEO · Month 1"})

    actions.append({"title": "Publish one new targeted page every month",
        "desc": "SEO compounds. One well-targeted page per month. 6 months = 6 ranking opportunities. A year = 12. This is how small sites outrank big ones.",
        "impact": "Long-term · Month 1+"})

    return actions[:6]

# ── PDF (GRANO-style HTML → Chromium) ──────────────────────────────────────
def capture_screenshot(domain):
    """Grab a homepage screenshot for the 'How Your Website Looks Today' section."""
    try:
        from playwright.sync_api import sync_playwright
        out_dir = os.path.join(BASE, "reports", "screenshots")
        os.makedirs(out_dir, exist_ok=True)
        path = os.path.join(out_dir, f"{domain}.png")
        variants = [f"https://{domain}", f"https://www.{domain}"] if not domain.startswith("www.") else [f"https://{domain}"]
        with sync_playwright() as p:
            b = p.chromium.launch()
            ctx = b.new_context(viewport={"width": 1280, "height": 860}, ignore_https_errors=True)
            ok = False
            for u in variants:
                pg = ctx.new_page()
                try:
                    pg.goto(u, wait_until="domcontentloaded", timeout=30000)
                    pg.wait_for_timeout(2500)
                    pg.screenshot(path=path); ok = True
                except Exception:
                    pass
                finally:
                    pg.close()
                if ok: break
            b.close()
        return path if ok else None
    except Exception as e:
        print(f"  screenshot error: {e}")
        return None

def gen_pdf(domain, result, business, location):
    rep = result.get("_report")
    if rep:
        try:
            import html_report
            REPORTS = os.path.join(BASE, "reports")
            os.makedirs(REPORTS, exist_ok=True)
            out = os.path.join(REPORTS, f"{domain}-seo-check-{datetime.today().strftime('%Y-%m-%d')}.pdf")
            return html_report.build_pdf(rep, result, domain, business, location, out)
        except Exception as e:
            import traceback; traceback.print_exc()
            print(f"  HTML PDF error, falling back to reportlab: {e}")
    return _gen_pdf_reportlab(domain, result, business, location)

def _gen_pdf_reportlab(domain, result, business, location):
    try:
        from core.pdf_base import (new_doc, cover_block, score_block, section_header,
                                    plain_box, fix_block, standard_table, pdf_footer_block,
                                    styles, REPORTS_DIR, C_DARK, C_GREEN)
        from reportlab.platypus import Spacer, Paragraph, PageBreak, Preformatted, KeepTogether
        from reportlab.lib.styles import ParagraphStyle
        from reportlab.lib import colors
        from reportlab.lib.units import cm
        from xml.sax.saxutils import escape

        rep = result.get("_report")  # engine output (preferred)
        s   = styles()
        filename = f"{domain}-seo-check-{datetime.today().strftime('%Y-%m-%d')}.pdf"
        doc = new_doc(filename); story = []

        body = ParagraphStyle("body", fontSize=10, textColor=C_DARK, leading=16, spaceAfter=8)
        grey = ParagraphStyle("grey", fontSize=9, textColor=colors.HexColor("#6B7280"), leading=14, spaceAfter=2)
        bold = ParagraphStyle("bold", fontSize=11, textColor=C_DARK, fontName="Helvetica-Bold", leading=15, spaceAfter=2)
        gold = ParagraphStyle("gold", fontSize=9, textColor=colors.HexColor("#E8A020"), spaceAfter=12)
        plain_style = ParagraphStyle("plain", fontSize=9, textColor=colors.HexColor("#166534"), leading=13, spaceAfter=8, leftIndent=6, fontName="Helvetica-Oblique")

        def code_block(code):
            if not code: return None
            st = ParagraphStyle("code", fontName="Courier", fontSize=7.5, textColor=colors.HexColor("#1B3A6B"),
                                leading=10, backColor=colors.HexColor("#F4F7FC"), borderPadding=8)
            lines = str(code).split("\n")
            if len(lines) > 30: lines = lines[:30] + ["  ... (truncated)"]
            return Preformatted("\n".join(lines), st)

        # ── COVER + SCORE ──
        cover_block(story, "SEO & Visibility Audit", f"A plain-English review for {domain}", domain, s)
        score_block(story, result["score_overall"], "Overall Website Health Score",
            f"Technical {result['score_technical']}/100 · Content {result['score_content']}/100"
            + (f" · Type: {rep.get('business_type','').title()}" if rep else ""), s)

        if not rep:
            # Fallback minimal PDF
            section_header(story, "Issues", s)
            for i in result.get("issues", []):
                fix_block(story, i["title"], i.get("desc",""), "", i.get("fix",""), s)
            pdf_footer_block(story, s); doc.build(story)
            return os.path.join(REPORTS_DIR, filename)

        # ── BIG PICTURE ──
        section_header(story, "The Big Picture", s)
        for para in rep.get("big_picture","").split("\n"):
            if para.strip(): story.append(Paragraph(escape(para.strip()), body))

        # ── SCORECARD ──
        sc = rep.get("scores", {})
        section_header(story, "Your Scorecard", s)
        labels = [("content","Content quality"),("technical","Technical SEO"),("onpage","On-page SEO"),
                  ("schema","Structured data"),("performance","Performance"),("ai_readiness","AI-search readiness"),("images","Images")]
        rows = [[lbl, f"{sc.get(key,0)}/100"] for key,lbl in labels]
        standard_table(story, ["Area","Score"], rows, [11*cm, 5*cm])

        # ── ISSUES (Current → Why → Fix) ──
        issues = rep.get("issues", [])
        if issues:
            section_header(story, f"What We Found — {len(issues)} Issues", s)
            sev_color = {"urgent":"#DC2626","critical":"#DC2626","high":"#EA580C","medium":"#EA580C","low":"#6B7280"}
            for n, i in enumerate(issues, 1):
                blk = []
                sevc = sev_color.get(i.get("severity","medium"), "#6B7280")
                blk.append(Paragraph(f'{n}. {escape(i.get("title",""))} <font color="{sevc}" size=8>[{i.get("severity","").upper()}]</font>', bold))
                if i.get("whats_now"):   blk.append(Paragraph(f"<b>What's there now:</b> {escape(i['whats_now'])}", grey))
                if i.get("why_problem"): blk.append(Paragraph(f'<b>Why it matters:</b> {escape(i["why_problem"])}', grey))
                if i.get("how_to_fix"):  blk.append(Paragraph(f'<b>How to fix:</b> <font color="#166534">{escape(i["how_to_fix"])}</font>', grey))
                if i.get("plain_terms"): blk.append(Paragraph(f"In plain terms: {escape(i['plain_terms'])}", plain_style))
                blk.append(Spacer(1, 0.3*cm))
                story.append(KeepTogether(blk))

        # ── WHAT'S WORKING ──
        ww = rep.get("whats_working", [])
        if ww:
            section_header(story, "What's Already Working Well", s)
            for w in ww:
                story.append(Paragraph(f"✅ {escape(w)}", body))

        # ── WHERE YOU RANK ──
        if rep.get("ranking_summary"):
            section_header(story, "Where You Rank on Google Today", s)
            story.append(Paragraph(escape(rep["ranking_summary"]), body))
            if result.get("keywords_ranking"):
                rows = [[k["keyword"][:45], f"#{k['position']}", f"{k['volume']:,}"] for k in result["keywords_ranking"][:8]]
                standard_table(story, ["Keyword","Position","Searches/mo"], rows, [9*cm,3*cm,5*cm])

        # ── COMPETITORS ──
        if rep.get("competitor_summary"):
            section_header(story, "How You Compare to Competitors", s)
            story.append(Paragraph(escape(rep["competitor_summary"]), body))
            if result.get("keywords_missing"):
                rows = [[g["keyword"][:38], f"{g['volume']:,}", f"#{g['comp_pos']}", g["opportunity"]] for g in result["keywords_missing"][:12]]
                standard_table(story, ["Keyword they rank for, you don't","Searches/mo","Their pos","Opportunity"], rows, [7*cm,2.7*cm,2.3*cm,4*cm])

        # ── ACTION PLAN ──
        ap = rep.get("action_plan", [])
        if ap:
            section_header(story, "What We'd Do, and In What Order", s)
            for n, a in enumerate(ap, 1):
                story.append(Paragraph(f"<b>{n}. {escape(a.get('action',''))}</b>", bold))
                if a.get("why"): story.append(Paragraph(escape(a["why"]), grey))
                story.append(Paragraph(f"⚡ {a.get('priority','').title()} priority · {a.get('effort','').title()} effort", gold))

        # ════════ FOR YOUR DEVELOPER ════════
        dev = rep.get("developer_tasks", [])
        if dev:
            story.append(PageBreak())
            cover_block(story, "For Your Developer", "Technical fixes — copy, paste, done", domain, s)
            plain_box(story, f"This section is for whoever manages your website. {len(dev)} specific fixes — each shows what's wrong, what it should be, and the exact code. Hand this straight to your developer.", s)
            pc = {"high":"#DC2626","medium":"#EA580C","low":"#6B7280"}
            for n, t in enumerate(dev, 1):
                blk = []
                c = pc.get(t.get("priority","medium"),"#6B7280")
                blk.append(Paragraph(f'<font color="{c}" size=8>[{t.get("priority","").upper()}]</font> <font color="#6B7280" size=8>{escape(t.get("area",""))}</font>', grey))
                blk.append(Paragraph(f"{n}. {escape(t.get('task',''))}", bold))
                if t.get("whats_now"): blk.append(Paragraph(f"<b>Now:</b> {escape(str(t['whats_now']))}", grey))
                if t.get("required"):  blk.append(Paragraph(f"<b>Should be:</b> {escape(str(t['required']))}", grey))
                cb = code_block(t.get("code"))
                if cb: blk.append(cb)
                blk.append(Spacer(1, 0.35*cm))
                story.append(KeepTogether(blk))

        # ════════ FOR YOUR MARKETER ════════
        mkt = rep.get("marketer_tasks", [])
        if mkt:
            story.append(PageBreak())
            cover_block(story, "For Your Marketer", "Content plan & keyword targets", domain, s)
            plain_box(story, "This section is for whoever handles your content. It lists the exact pages to create, keywords to target, how long each should be, and how to structure them. Hand this to your marketer or writer.", s)
            item = ParagraphStyle("mi", fontSize=9, textColor=C_DARK, spaceAfter=1, leading=13, leftIndent=12)
            for n, t in enumerate(mkt, 1):
                blk = []
                vol = t.get("volume",0)
                tag = "🆕 NEW PAGE" if t.get("type")=="New Page" else "✏️ OPTIMISE EXISTING"
                blk.append(Paragraph(f'<font color="#E8A020" size=8><b>{tag}</b></font> · <font color="#6B7280" size=8>{vol:,} searches/mo</font>', grey))
                blk.append(Paragraph(f'{n}. Target: "{escape(t.get("keyword",""))}"', bold))
                if t.get("why"):   blk.append(Paragraph(f"<b>Why:</b> {escape(t['why'])}", grey))
                if t.get("title"): blk.append(Paragraph(f"<b>Page title:</b> {escape(t['title'])}", grey))
                if t.get("word_count"): blk.append(Paragraph(f"<b>Length:</b> {escape(str(t['word_count']))}", grey))
                if t.get("structure"):
                    blk.append(Paragraph("<b>Structure:</b>", grey))
                    for line in t["structure"]:
                        blk.append(Paragraph(f"• {escape(str(line))}", item))
                blk.append(Spacer(1, 0.4*cm))
                story.append(KeepTogether(blk))

        pdf_footer_block(story, s)
        doc.build(story)
        return os.path.join(REPORTS_DIR, filename)
    except Exception as e:
        import traceback; traceback.print_exc()
        print(f"  PDF error: {e}")
        return None

# ── Routes ─────────────────────────────────────────────────────────────────
@app.route('/')
def index():
    return render_template('index.html')

@app.route('/api/competitors', methods=['POST'])
def competitors_api():
    """Auto-detect competitors for step 3 (so fields pre-fill)."""
    data     = request.json or {}
    domain   = data.get('domain','').replace('https://','').replace('http://','').strip('/').lower()
    business = data.get('business_desc','')
    location = data.get('location','India')
    if domain in ('demo.com','demo'):
        return jsonify({"competitors": ["corner.inc", "district.in", "restaurant-guru.in"]})
    try:
        comps = find_competitors(business, location, domain)
    except Exception as e:
        print(f"  competitors_api error: {e}")
        comps = []
    return jsonify({"competitors": comps[:3]})

@app.route('/api/demo', methods=['POST'])
def demo():
    """Free demo — returns a saved real report (no API spend). For UI iteration."""
    import time
    fx = os.path.join(os.path.dirname(__file__), "demo_fixture.json")
    with open(fx) as f:
        data = json.load(f)
    # generate the PDF live from the embedded report so the download works too
    try:
        rep_path = os.path.join(os.path.dirname(__file__), "demo_report.json")
        if os.path.exists(rep_path):
            with open(rep_path) as f:
                data["_report"] = json.load(f)
            data["pdf_path"] = gen_pdf("granocoffee.in", data, "Specialty coffee roastery and cafe", "Hyderabad, India")
            data.pop("_report", None)
    except Exception as e:
        print(f"  demo pdf error: {e}")
    return jsonify(data)

@app.route('/download')
def download():
    path = request.args.get('path','')
    if path and os.path.exists(path):
        return send_file(path, as_attachment=True)
    return "File not found", 404

if __name__ == '__main__':
    port  = int(os.environ.get("PORT", 5001))
    debug = os.environ.get("FLASK_DEBUG", "1") == "1"
    print(f"\n🚀 {BRAND_NAME} · port {port}\n")
    app.run(debug=debug, port=port, host='0.0.0.0')
