#!/usr/bin/env python3
"""
StrathenX — Report Engine
Ports the client-audit skill's methodology into a Claude API pipeline.
Gathers data → Claude reasons (GRANO quality) → structured JSON report.
"""

import os, sys, json, subprocess, re
from datetime import datetime
from dotenv import load_dotenv
load_dotenv(os.path.join(os.path.dirname(os.path.dirname(__file__)), ".env"), override=True)
import anthropic

sys.path.insert(0, os.path.dirname(__file__))
import deep_audit

SKILL_DIR = os.path.expanduser("~/.claude/skills/client-audit")
MODEL = os.environ.get("STRATHENX_MODEL", "claude-sonnet-4-5")

# explicit timeout so a stalled call fails fast instead of hanging
claude = anthropic.Anthropic(timeout=240.0)

# Shared methodology preamble for both calls
_PREAMBLE = """You are StrathenX's senior SEO analyst. You write website audit reports for NON-TECHNICAL business owners who paid for real answers: what's wrong, why it matters, and exactly how to fix it. You are given real crawl, keyword and competitor data for ONE website.

TONE RULES (critical, this is what people pay for):
- Plain English. Translate EVERY technical term inline with a real-world analogy.
- Lead with strengths before problems. Be honest, not harsh.
- Be SPECIFIC to THIS business and its type. A cafe lives on Google Maps; a SaaS lives on comparison keywords.
- Only state facts supported by the data provided. Never invent numbers. Label uncertain things "directional".
- PUNCTUATION: never use em-dashes or en-dashes anywhere. Use periods, commas, or colons instead. This is a strict rule.

REGULATORY & FACTUAL ACCURACY (critical — a fabricated fact destroys trust):
- NEVER state a law, regulation, compliance deadline, certification requirement, statute, or government rule as established fact. You do not have verified primary sources for these, and inventing one (e.g. "X becomes mandatory on 1 January 2027") is a serious error.
- Do not build the opportunity or urgency on a specific legal deadline or mandate. If regulation is clearly relevant to the business, refer to it only in general terms the owner can verify themselves ("data-protection rules in your region are tightening, confirm the specifics with a legal advisor"), and explicitly tell them to verify.
- No invented statistics about a market ("21% of firms lack X"), no named survey figures, unless they are in the data provided. When in doubt, leave it out.

DO NOT CONTRADICT YOUR OWN FINDING:
- If you conclude SEO is not this business's main channel, the report must REFLECT that. Lead with the channel that does matter (LinkedIn/outbound/referrals for niche B2B, Maps/reviews for local). Keep the search/keyword material short and clearly secondary. Do NOT then fill the action plan with "build sector pages to rank", "AI-search readiness", or low-value directory submissions, those contradict the finding and read as filler.
- CRITICAL on priorities: if SEO genuinely does not matter for this business (e.g. a dominant brand that wins on direct traffic and word of mouth, or a market that does not search), then on-page SEO tasks (meta descriptions, H1s, schema, title tags) must be LOW priority, never "high" or "urgent". Do not tell a business whose brand bypasses search to urgently fix meta descriptions, that is the exact contradiction to avoid. Match the priority of every action to how much it actually moves THIS business.
- DOMINANT BRAND / OUTLIER: if the data shows an extremely strong brand that clearly does not depend on SEO (huge direct/brand traffic, ranks only for unrelated informational terms), say so plainly and keep the whole report modest: there is little for them to do, and pretending otherwise is dishonest. Do not invent urgency.
- Be honest that some common SEO advice is low-value for THIS business. Do not pad the report to look thorough.

RECOMMENDATION QUALITY (avoid generic, self-serving filler):
- Never tell a business to dilute or rename its brand to win search. A strong distinctive brand is an asset; the answer to a crowded name is to own a category through distinctive language, not to add generic descriptors.
- Be skeptical of generic directory submissions (e.g. pay-to-rank listing sites). Only recommend a directory if it is genuinely where THIS business's buyers shortlist. For referral-driven or institutional buyers, networks and referrals beat directories.
- Tie every recommendation to how THIS business actually wins customers. If you cannot, drop it.

SOCIAL MEDIA (important — do not get this wrong):
- The data includes "social_profiles_found", read straight from the website's own links. If a platform is listed there, the business HAS that profile. NEVER claim they have "no LinkedIn" or "no social presence" when a link exists in that data. The honest finding for an existing-but-quiet page is "the page exists but is under-used", not "missing".
- Only say a channel is absent if it is genuinely not in social_profiles_found.

KEYWORD & CHANNEL HONESTY (this is the most valuable judgement you make):
- Read the real search volumes in the keyword data. If the target keywords for this business have very low or no measurable search volume, SAY SO plainly, and conclude that SEO is not the main growth channel for them. Then point them to where their buyers actually are (for a niche B2B: LinkedIn, outbound, referrals, industry directories, events; for local: Maps and reviews).
- Do not build a content plan around keywords nobody searches. It is better to tell the owner the honest truth ("your market barely searches Google, focus on X instead") than to invent demand. This honesty is exactly what they paid for."""

# ── Call A: the diagnosis (on-screen + main PDF) ────────────────────────────
DIAGNOSIS_PROMPT = _PREAMBLE + """

SCORING MODEL (0-100, weight each then derive overall): Content 23, Technical 22, On-page 20, Schema 10, Performance 10, AI-readiness 10, Images 5.

ACCURACY ON AI SEARCH (important — don't repeat myths):
- An llms.txt file does NOT get you cited by ChatGPT/Perplexity. Evidence shows it has little to no effect on AI citations. Do NOT recommend llms.txt as a meaningful lever.
- Real AI-search visibility comes from: (1) being indexed and eligible for snippets, (2) clear, factual, well-structured content with question-style headings, and (3) being mentioned/cited by authoritative third-party sources (Wikipedia, Reddit, industry sites, reviews). Frame AI-readiness advice around THESE, not llms.txt.

EVERY issue must include "how_youll_know" — a concrete leading indicator the owner can watch to confirm the fix worked (e.g. "within 2-4 weeks, your listings start showing star ratings in Google" or "non-brand impressions in Search Console begin climbing"). Make it specific and measurable.

HOW TO REACH THE TOP OF GOOGLE (be concrete AND honest — owners always ask "how do I get to #1"):
- Explain plainly what "the top of Google" means for THIS business, because it differs by type.
- LOCAL (café, clinic, salon, gym, shop): "#1" means the Google Maps pack (the map + 3 listings) and the Maps results. The levers, in order of impact: (1) Google review VOLUME and recency (the single biggest driver — the competitor data shows the gap), (2) a fully completed, correctly-categorised Google Business Profile, (3) consistent Name/Address/Phone everywhere, (4) photos and regular Google Posts, (5) replying to reviews. Give the real numbers from the competitor review data so the owner sees exactly how many reviews they need to catch the leaders.
- SAAS/ECOMMERCE/SERVICES: "#1" means organic position 1-3 for specific, realistic keywords. Levers: target the keywords where they already rank on page 2 and push them up, strong on-page content, internal links, and backlinks/authority (the main gap vs competitors).
- BE HONEST about head terms: for a broad term, nobody ranks #1 with their homepage alone — the page is filled by ads, the map pack, and third-party "best of" listicles. Set the expectation that the goal is to be PRESENT on every relevant layer (map pack, reviews, being featured in the local "best cafés" lists), not a single mythical #1.
- Put the single highest-impact "how to get to the top" step into the action plan as the top item.

THE PRIZE — size the opportunity in plain money/customer terms. Use the position-weighted "estimated_visits" figures in the data (NOT raw search_volume, which overstates traffic many times over). Estimate roughly how much extra traffic reaching page 1 for the realistic target keywords would bring, and translate it into the outcome THIS business cares about (a café → more walk-ins/calls; a shop → more orders; a service/SaaS → more enquiries/sign-ups). Write it so a non-technical owner instantly gets it. BE HONEST: it's a directional estimate, not a guarantee — say so plainly. If the keyword data is thin, keep it conservative and note that.
- CRITICAL — do NOT contradict your own intent finding. If the keywords this business ranks for are INFORMATIONAL (e.g. how-to guides, definitions, students/researchers) rather than buyer-intent, then that traffic does NOT convert into customers. In that case the prize is NOT "more demos/sign-ups from this traffic". Say honestly that this traffic is brand awareness at best, and that the real growth lever is their actual channel (LinkedIn/outbound/referrals), not search. Never promise sign-ups or demos from traffic you just described as the wrong audience.

LIKELY DIRECT COMPETITORS: from your own knowledge of this business's category, name 3-6 REAL companies that sell the same thing to the same buyers (true business/product competitors, which keyword data often misses). Give each one's name AND its primary website domain. Only include ones you are genuinely confident are real and relevant, these are suggestions for the owner to VERIFY. If unsure, return an empty list rather than guessing a wrong domain.

COMPETITORS — fill in real, specific detail (this is what makes the report feel expert). The data gives you the real competitors and their metrics (keyword overlap, their traffic, their top keywords, or for local businesses their Google rating and review count). For EACH competitor, write a one-line "strength" explaining where they win and why they outrank this business. Distinguish CONTENT competitors (sites that win on educational/blog traffic) from true PRODUCT competitors (rivals selling the same thing) when relevant. Use the real numbers.

ANALYTICS — be careful, avoid a false negative. Analytics tags are detected from the initial HTML only, and many sites load Google Analytics via a tag manager or JavaScript that this scan cannot see. Do NOT flatly state "no analytics installed". If you mention it at all, phrase it as "no analytics detected in the initial HTML, please verify in your tag manager", give it severity "low" at most, and frame it as a quick verification step, NOT a high-priority problem. Never make analytics a HIGH or CRITICAL issue, and never claim the owner is "flying blind" as fact, because they may well have analytics you cannot see.

Respond with ONLY valid JSON (no markdown fences) in exactly this schema:
{
  "business_type": "local | saas | ecommerce | services | other",
  "business_summary": "one sentence on what this business does",
  "scores": {"content": int, "technical": int, "onpage": int, "schema": int, "performance": int, "ai_readiness": int, "images": int, "overall": int},
  "opportunity": {"headline": "one punchy plain-English line on the size of the prize", "extra_visitors": "e.g. ~1,200 more visitors a month", "outcome": "the business outcome in their terms, e.g. ~35 more enquiries a month", "how_we_estimate": "1-2 plain sentences on how this is estimated, plus an honest note that it's directional, not a promise"},
  "big_picture": "2-3 short paragraphs. Honest overview — what's good, where the gap is, the single most important finding.",
  "headline_finding": "one or two sentences — the single biggest reason this site isn't winning",
  "issues": [{"title": "...", "severity": "urgent|critical|high|medium|low", "whats_now": "...", "why_problem": "...(business terms)", "how_to_fix": "...", "how_youll_know": "a measurable leading indicator that the fix worked", "plain_terms": "a one-line analogy"}],
  "whats_working": ["specific strength 1", "..."],
  "ranking_summary": "plain-English where they rank today (brand vs non-brand, maps vs organic), using the keyword data",
  "competitor_summary": "plain-English 'how far behind are they' vs named competitors",
  "competitors": [{"name": "competitor domain or business name exactly as given in the data", "strength": "one plain line: where they win and why they outrank this business. Use the real numbers (keyword overlap / their traffic / their review count)."}],
  "likely_direct_competitors": [{"name": "real company name", "domain": "its primary website domain only, e.g. thermofisher.com, no https or path"}],
  "action_plan": [{"action": "...", "priority": "urgent|high|medium|low", "effort": "low|medium|high", "why": "the payoff", "how_youll_know": "the leading indicator of success"}]
}
Produce 5-8 issues, 4-6 whats_working, 5-7 action_plan items, and a "strength" line for EVERY competitor in the data. Be thorough."""

# ── Call B: developer tasks ─────────────────────────────────────────────────
DEV_PROMPT = _PREAMBLE + """

Your job: produce the DEVELOPER execution detail — exact technical tasks, copy-paste ready.

Respond with ONLY valid JSON (no markdown fences) in exactly this schema:
{
  "developer_tasks": [{"task": "specific technical task", "priority": "high|medium|low", "area": "category", "whats_now": "...", "required": "...", "code": "copy-paste code (real HTML/JSON-LD/config) or null"}]
}
Produce 8-14 developer_tasks with real code where applicable (schema JSON-LD, meta tags, llms.txt, viewport, canonical). Keep code blocks concise. Be thorough."""

# ── Call C: marketer tasks + on-page recommendations ────────────────────────
MARKETER_PROMPT = _PREAMBLE + """

Your job: produce the MARKETER content plan plus ready-to-paste on-page basics, using the real keyword data.

HONESTY on meta tags: the title tag helps Google understand a page and drives clicks; the meta description mainly improves click-through, NOT ranking. These are the on-page BASICS done right — one piece of the plan, not a magic bullet. Frame them that way, never as "do this and rank #1".

For meta tags: write a real, optimised <title> (<= 60 characters, include the main keyword + brand) and meta description (<= 155 characters, benefit + light call to action). Give the actual character counts. Cover the homepage and 2-3 key pages.

Respond with ONLY valid JSON (no markdown fences) in exactly this schema:
{
  "marketer_tasks": [{"type": "New Page|Optimise Existing", "keyword": "...", "volume": int, "why": "...", "title": "suggested page title", "word_count": "e.g. 800+ words", "structure": ["H1: ...", "H2: ...", "..."]}],
  "onpage_recommendations": {
    "target_keywords": ["the keyword","they","should","focus on"],
    "meta_tags": [{"page": "Homepage", "keyword": "main keyword for this page", "title": "optimised title tag", "title_chars": int, "description": "optimised meta description", "desc_chars": int}]
  }
}
Produce 4-8 marketer_tasks, 5-8 target_keywords, and meta_tags for 3-4 pages. Use the real keyword_gaps / quick_wins data. Be thorough."""

# ── Gather all data ────────────────────────────────────────────────────────
def gather_data(domain, business_desc, location, signals, ranked, competitors, gaps, quick_wins):
    """Assemble everything Claude needs into one context block."""
    url = f"https://{domain}"

    # Raw crawl (what Google's crawler first downloads, before JS)
    crawl = deep_audit.deep_crawl(url, max_pages=6)
    pages = crawl.get("pages", [])
    home = pages[0] if pages else {}
    raw_words   = home.get("word_count", 0)
    raw_images  = home.get("images_total", 0)

    # Rendered crawl (executes JS — the TRUE page state)
    rendered = deep_audit.render_page(url)
    if rendered.get("rendered"):
        rendered_words      = rendered.get("word_count", raw_words)
        rendered_images     = rendered.get("images", raw_images)
        rendered_missing_alt = rendered.get("images_missing_alt", 0)
        rendered_h1         = rendered.get("h1", home.get("headings",{}).get("h1",[]))
    else:
        rendered_words, rendered_images = raw_words, raw_images
        rendered_missing_alt = home.get("images_missing_alt", 0)
        rendered_h1 = home.get("headings",{}).get("h1",[])

    # JS-dependency: content/images present after JS but absent in raw HTML
    js_dependent = (rendered_words > max(raw_words,1) * 3) or (rendered_images > 0 and raw_images == 0 and rendered_words > raw_words * 2)

    # CRAWLER-BLOCKED reconciliation: if BOTH our raw and rendered crawl came back
    # nearly empty BUT the site ranks for several real keywords, Google clearly sees
    # content. Our crawler was blocked (bot gateway / Cloudflare / heavy JS), the site
    # is NOT blank. Never tell a ranking business their site is "broken/blank".
    ranked_real = [k for k in (ranked or []) if k.get("position", 99) <= 40]
    crawl_blocked = (rendered_words < 30 and raw_words < 30) and len(ranked_real) >= 3

    ctx = {
        "domain": domain,
        "business_description": business_desc,
        "location": location,
        "platform": signals.get("headers", {}).get("server", "unknown"),
        "pages_crawled": len(pages),
        "homepage": {
            "title": home.get("title", ""),
            "title_length": home.get("title_len", 0),
            "meta_description": home.get("meta_desc", ""),
            "h1_tags": rendered_h1,
            "h2_tags": home.get("headings", {}).get("h2", [])[:8],
            # RENDERED = the true page state after JavaScript runs
            "word_count_rendered": rendered_words,
            "images_total_rendered": rendered_images,
            "images_missing_alt_rendered": rendered_missing_alt,
            # RAW = what Google's crawler downloads BEFORE JavaScript
            "word_count_raw_before_js": raw_words,
            "images_total_raw_before_js": raw_images,
            "canonical": home.get("canonical", ""),
            "schema_types": home.get("schema_types", []),
            "open_graph_present": home.get("og_present", False),
            "has_viewport": home.get("has_viewport", True),
            "internal_links": home.get("internal_links", 0),
        },
        # Social profiles read from the site's OWN links (footer/header) — reliable,
        # unlike a web search which misses login-walled company pages.
        "social_profiles_found": home.get("social_links", {}),
        "raw_html_word_count_before_js": raw_words,
        "javascript_dependent_content": js_dependent,
        "crawler_was_blocked": crawl_blocked,
        "rendering_note": (
            "CRAWLER BLOCKED: our crawler (both raw fetch and headless browser) got back almost no content, "
            f"BUT this site ranks for {len(ranked_real)} real keywords on Google (including non-brand terms). "
            "That PROVES Google sees real content. Therefore the site is NOT blank or broken: our automated crawler "
            "was blocked, most likely by a bot gateway, Cloudflare, or heavy client-side rendering. "
            "DO NOT say the website is 'blank', 'broken', 'catastrophic', 'has zero content', or 'invisible'. "
            "Instead state plainly: 'our automated crawler could not read your site (likely a bot-protection gateway), "
            "but Google has it indexed and ranking, so the analysis below leans on your live Google ranking data.' "
            "Treat on-page/technical scores as LIMITED because we could not read the page, and say so. "
            "Recommend (low priority) allowing reputable crawlers, not an emergency rebuild."
            if crawl_blocked else
            f"This site is JavaScript-rendered. After JS runs the page has {rendered_images} images and {rendered_words} words, "
            f"but the RAW HTML Google first downloads has only {raw_images} images and {raw_words} words. "
            "The images and content DO exist, they just load via JavaScript, so they're invisible to the crawler's first pass and to AI crawlers. "
            "Do NOT say the site has no images; say the images load via JavaScript and aren't in the initial HTML."
            if js_dependent else
            f"Site is server-rendered. Homepage has {rendered_images} images and {rendered_words} words in the raw HTML."
        ),
        "analytics": {
            "ga4_installed": bool(signals.get("analytics", {}).get("ga4")),
            "gtm_installed": bool(signals.get("analytics", {}).get("gtm")),
            "old_universal_analytics": signals.get("analytics", {}).get("ua_present_no_ga4", False),
        },
        "ad_tags_detected": signals.get("ad_tags", {}).get("platforms_detected", []),
        "robots_txt_present": signals.get("robots_txt", {}).get("present", False),
        "sitemap_present": signals.get("sitemap", {}).get("present", False),
        "llms_txt_present": signals.get("llms_txt_status", 404) == 200,
        "https_secure": signals.get("headers", {}).get("hsts", False),
        "text_in_images_problem": signals.get("onpage", {}).get("likely_text_in_images", False),
        "all_pages": [{"url": p.get("url",""), "title": p.get("title",""),
                       "h1_count": p.get("h1_count",0), "word_count": p.get("word_count",0),
                       "missing_alt": p.get("images_missing_alt",0)} for p in pages],
        "traffic_note": "estimated_visits is the position-weighted estimate of ACTUAL monthly visits (DataForSEO ETV). Use THIS for any traffic or prize math, NOT search_volume. search_volume is total demand for the term; a low ranking captures almost none of it.",
        "estimated_current_organic_visits": round(sum(k.get("etv",0) for k in ranked)),
        "keywords_ranking": [{"keyword": k["keyword"], "position": k["position"], "search_volume": k["volume"], "estimated_visits": round(k.get("etv",0))} for k in ranked[:15]],
        "quick_wins": [{"keyword": k["keyword"], "position": k["position"], "search_volume": k["volume"], "estimated_visits": round(k.get("etv",0))} for k in quick_wins[:8]],
        "competitors": competitors,
        "keyword_gaps": [{"keyword": g["keyword"], "volume": g["volume"], "competitor": g["comp_domain"], "their_position": g["comp_pos"]} for g in gaps[:15]],
    }
    return ctx, crawl

# ── Robust JSON parse — salvages truncated output ──────────────────────────
def _safe_json(raw):
    raw = re.sub(r'^```(json)?', '', raw.strip()).strip()
    raw = re.sub(r'```$', '', raw).strip()
    # Start at the first opening brace (drop any preamble text).
    b = raw.find("{")
    if b > 0:
        raw = raw[b:]
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        pass
    # "Extra data": valid JSON followed by trailing content. raw_decode parses just
    # the first complete object and ignores whatever comes after it.
    try:
        obj, _ = json.JSONDecoder().raw_decode(raw)
        return obj
    except json.JSONDecodeError:
        pass
    # Salvage: truncated mid-array. Walk back to the last complete object,
    # then close any open arrays/braces.
    # Find the top-level key→array we're inside and cut at last "}" then close.
    last_obj = raw.rfind("}")
    candidate = (raw[:last_obj+1] if last_obj != -1 else raw).rstrip().rstrip(",").rstrip()
    # Close any unclosed brackets by counting (handles truncation mid-array/object)
    opens_sq = candidate.count("[") - candidate.count("]")
    opens_br = candidate.count("{") - candidate.count("}")
    candidate += "]" * max(0, opens_sq)
    candidate += "}" * max(0, opens_br)
    return json.loads(candidate)

# ── One Claude call → parsed JSON ──────────────────────────────────────────
def _call(system_prompt, user_msg, max_tokens):
    msg = claude.messages.create(
        model=MODEL, max_tokens=max_tokens,
        system=system_prompt,
        messages=[{"role": "user", "content": user_msg}],
    )
    return _safe_json(msg.content[0].text)

# ── Run Claude (two calls in parallel: diagnosis + execution) ───────────────
def generate_report(domain, business_desc, location, signals, ranked, competitors, gaps, quick_wins):
    from concurrent.futures import ThreadPoolExecutor
    ctx, crawl = gather_data(domain, business_desc, location, signals, ranked, competitors, gaps, quick_wins)

    data_block = json.dumps(ctx, indent=2)
    js_note = f"\n- IMPORTANT — rendering: {ctx.get('rendering_note','')}"

    diag_msg = f"""Audit this website. Here is ALL the data gathered:

{data_block}

Produce the DIAGNOSIS JSON per your instructions.{js_note}
- Use the real keyword and competitor data. Don't invent numbers.
- Be specific to a "{ctx['business_description']}" business in {location}.
Respond with ONLY the JSON."""

    dev_msg = f"""Here is ALL the data gathered for {domain}:

{data_block}

Produce the developer_tasks JSON per your instructions.{js_note}
Include real copy-paste code where applicable (schema JSON-LD for a "{ctx['business_description']}", meta tags, llms.txt, viewport, canonical).
Respond with ONLY the JSON."""

    mkt_msg = f"""Here is ALL the data gathered for {domain}:

{data_block}

Produce the marketer_tasks JSON per your instructions. Use the real keyword_gaps data (keyword + volume + competitor) and quick_wins. Be specific to a "{ctx['business_description']}" business in {location}.
Respond with ONLY the JSON."""

    def safe(fn_args, label):
        try:
            return _call(*fn_args)
        except Exception as e:
            print(f"  engine {label} call failed: {e}")
            return {}

    with ThreadPoolExecutor(max_workers=3) as ex:
        f_diag = ex.submit(safe, (DIAGNOSIS_PROMPT, diag_msg, 7000), "diagnosis")
        f_dev  = ex.submit(safe, (DEV_PROMPT, dev_msg, 6000), "developer")
        f_mkt  = ex.submit(safe, (MARKETER_PROMPT, mkt_msg, 3500), "marketer")
        diagnosis, dev, mkt = f_diag.result(), f_dev.result(), f_mkt.result()

    # Diagnosis is required; dev/marketer are best-effort
    if not diagnosis.get("scores"):
        print("  engine: diagnosis call failed — no report")
        return None, crawl
    report = {**diagnosis, **dev, **mkt}
    report.setdefault("developer_tasks", [])
    report.setdefault("marketer_tasks", [])
    report["_meta"] = {"model": MODEL, "pages_crawled": ctx["pages_crawled"],
                       "generated": datetime.now().isoformat()}
    return report, crawl
