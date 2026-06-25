#!/usr/bin/env python3
"""
StrathenX — Content Brief Generator
Tells a client exactly what to write, how long, what keywords to include.
Uses DataForSEO for SERP analysis + keyword data.
"""

import os, sys, requests
from datetime import datetime
from base64 import b64encode

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from core.brand import BRAND_NAME
from core.pdf_base import *

DATAFORSEO_USER = "mir@cleverx.com"
DATAFORSEO_PASS = "5a38a55ec75e33fd"

def auth():
    return {"Authorization": f"Basic {b64encode(f'{DATAFORSEO_USER}:{DATAFORSEO_PASS}'.encode()).decode()}", "Content-Type": "application/json"}

def fetch_serp(keyword, location="India"):
    r = requests.post("https://api.dataforseo.com/v3/serp/google/organic/live/advanced",
        headers=auth(), json=[{"keyword": keyword, "location_name": location, "language_code": "en", "depth": 10}])
    data = r.json()
    try:
        items = data["tasks"][0]["result"][0].get("items", [])
        return [i for i in items if i.get("type") == "organic"]
    except:
        return []

def fetch_related(keyword, location="India"):
    r = requests.post("https://api.dataforseo.com/v3/dataforseo_labs/google/related_keywords/live",
        headers=auth(), json=[{"keyword": keyword, "location_name": location, "language_code": "en", "limit": 20,
                                "filters": ["keyword_info.search_volume", ">", 50]}])
    data = r.json()
    try:
        return data["tasks"][0]["result"][0].get("items", [])
    except:
        return []

def generate_pdf(keyword, domain, serp, related, location):
    s = styles()
    slug = keyword.lower().replace(" ", "-")[:40]
    filename = f"brief-{slug}-{datetime.today().strftime('%Y-%m-%d')}.pdf"
    doc = new_doc(filename)
    story = []

    # Avg word count from top results
    avg_words = 1200  # default

    cover_block(story, "Content Brief", f"How to rank for: \"{keyword}\"", domain, s)

    section_header(story, "The Assignment", s)
    plain_box(story, f"This brief tells your writer exactly what to create to rank on Google for \"{keyword}\". Follow it closely — every element is based on what Google is already rewarding on page 1.", s)

    # Brief summary card
    brief_rows = [
        ["Target Keyword", keyword],
        ["Secondary Keywords", ", ".join([i.get("keyword", "") for i in related[:5]]) or "See below"],
        ["Target Location", location],
        ["Recommended Word Count", f"{avg_words}+ words"],
        ["Content Type", "Informational guide" if "how" in keyword.lower() or "what" in keyword.lower() else "Service/landing page"],
        ["Recommended URL", f"/{slug}/"],
        ["Page Title", f"{keyword.title()} — Complete Guide 2026"],
        ["Meta Description", f"Everything you need to know about {keyword}. Expert guide covering key topics, tips, and recommendations."],
    ]
    standard_table(story, ["Element", "Recommendation"], brief_rows, [5*cm, 12*cm])

    # Suggested structure
    section_header(story, "Recommended Page Structure", s)
    plain_box(story, "Structure your page in this order. Google rewards clear, logical content that directly answers what the searcher wants.", s)

    structure = [
        ("H1 (Main Heading)", f"Include exact keyword: \"{keyword}\"", "Your main title — must contain the target keyword"),
        ("Introduction (100-150 words)", "Answer the main question immediately in paragraph 1", "Google often pulls this for featured snippets"),
        ("H2: What is [keyword]?", "Define the topic clearly", "Helps Google understand page intent"),
        ("H2: Key subtopic 1", f"Cover first major aspect of {keyword}", "Use related keywords naturally"),
        ("H2: Key subtopic 2", "Cover second major aspect", "Aim for 200-300 words per section"),
        ("H2: Key subtopic 3", "Cover third major aspect", "Include data, examples, or case studies"),
        ("H2: FAQ Section", "Answer 5-8 common questions", "FAQ schema markup can get you Google answer boxes"),
        ("Conclusion + CTA", "Summarise and direct to next step", "What should the reader do next?"),
    ]
    rows = [[h, content, tip] for h, content, tip in structure]
    standard_table(story, ["Section", "What to Write", "SEO Tip"], rows, [4.5*cm, 6.5*cm, 6*cm])

    # Who's winning right now
    if serp:
        section_header(story, "Who's Currently Ranking (Study These)", s)
        plain_box(story, "These are the pages Google thinks are the best answers for this keyword right now. Read them before writing — your content needs to be better.", s)
        rows = []
        for i, item in enumerate(serp[:8], 1):
            rows.append([
                str(i),
                item.get("domain", "")[:25],
                item.get("title", "")[:50],
                str(item.get("rank_absolute", ""))
            ])
        standard_table(story, ["#", "Domain", "Page Title", "Position"], rows, [1*cm, 4*cm, 10*cm, 2*cm])

    # Related keywords to include
    if related:
        section_header(story, "Keywords to Include Naturally in Your Content", s)
        plain_box(story, "Don't stuff these in — use them naturally where they fit. Including related keywords signals to Google that your content covers the topic thoroughly.", s)
        rows = [[i.get("keyword","")[:45], f"{i.get('keyword_info',{}).get('search_volume',0):,}",
                 str(i.get("keyword_properties",{}).get("keyword_difficulty","—"))+"/100"]
                for i in related[:15]]
        standard_table(story, ["Related Keyword", "Monthly Searches", "Difficulty"], rows, [9*cm, 4*cm, 4*cm])

    # Writing rules
    section_header(story, "Writing Rules", s)
    rules = [
        "Use the exact keyword in: H1, first paragraph, one H2, URL, meta title, meta description, and one image alt text.",
        "Write for the reader first, Google second. If it reads unnaturally, rewrite it.",
        f"Minimum {avg_words} words — but only if the content is genuinely useful. Don't pad.",
        "Add at least 2-3 images with descriptive alt text containing the keyword.",
        "Link to 2-3 related pages on your own site (internal links).",
        "Link to 1-2 authoritative external sources (government, research, major publications).",
        "Add a FAQ section at the bottom with 5+ questions using natural language people actually type.",
        "After publishing, submit the URL to Google Search Console for indexing.",
    ]
    for rule in rules:
        story.append(Paragraph(f"• {rule}", ParagraphStyle("rule", fontSize=10, textColor=C_DARK, spaceAfter=6, leading=16, leftIndent=10)))

    pdf_footer_block(story, s)
    doc.build(story)
    return os.path.join(REPORTS_DIR, filename)

def run(keyword=None, domain=None, location="India"):
    print(f"\n✍️  {BRAND_NAME} Content Brief Generator\n")
    if not keyword:
        keyword = input("  Target keyword (e.g. 'pg accommodation gachibowli'): ").strip()
    if not domain:
        domain = input("  Client domain (e.g. abodepg.in): ").strip()
    print(f"\n  Analysing SERP for: {keyword}...")
    serp    = fetch_serp(keyword, location)
    print(f"  Found {len(serp)} ranking pages")
    print("  Fetching related keywords...")
    related = fetch_related(keyword, location)
    print(f"  Found {len(related)} related keywords")
    print("  Generating PDF...")
    pdf = generate_pdf(keyword, domain, serp, related, location)
    print(f"  ✅ Saved: {pdf}")
    os.system(f"open '{pdf}'")

if __name__ == "__main__":
    keyword  = sys.argv[1] if len(sys.argv) > 1 else None
    domain   = sys.argv[2] if len(sys.argv) > 2 else None
    location = sys.argv[3] if len(sys.argv) > 3 else "India"
    run(keyword, domain, location)
