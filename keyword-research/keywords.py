#!/usr/bin/env python3
"""
StrathenX — Keyword Research
Find the best keywords to target for a client.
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

def fetch_keywords(seeds, location="India", lang="en", limit=50):
    r = requests.post("https://api.dataforseo.com/v3/dataforseo_labs/google/keyword_ideas/live",
        headers=auth(), json=[{"keywords": seeds, "location_name": location, "language_code": lang, "limit": limit,
                                "order_by": ["keyword_info.search_volume,desc"],
                                "filters": ["keyword_info.search_volume", ">", 50]}])
    items = r.json().get("tasks", [{}])[0].get("result", [{}])[0].get("items", []) or []
    return [{
        "keyword": i["keyword"],
        "volume": i["keyword_info"]["search_volume"],
        "difficulty": i.get("keyword_properties", {}).get("keyword_difficulty", 0),
        "cpc": round(i["keyword_info"].get("cpc") or 0, 2),
        "competition": i["keyword_info"].get("competition_level", "—"),
        "intent": i.get("search_intent_info", {}).get("main_intent", "—"),
        "opportunity": "🔥 High" if (i["keyword_info"]["search_volume"] > 500 and (i.get("keyword_properties", {}).get("keyword_difficulty") or 100) < 40)
                       else "⚡ Medium" if i["keyword_info"]["search_volume"] > 100 else "📌 Low"
    } for i in items]

def generate_pdf(domain, seeds, keywords, location):
    s = styles()
    filename = f"{domain}-keywords-{datetime.today().strftime('%Y-%m-%d')}.pdf"
    doc = new_doc(filename)
    story = []

    cover_block(story, "Keyword Research Report", f"Target keywords for {domain}", domain, s)

    high = [k for k in keywords if "High" in k["opportunity"]]
    med  = [k for k in keywords if "Medium" in k["opportunity"]]

    score_block(story, len(high),
        f"{len(high)} High-Opportunity Keywords Found",
        f"From {len(keywords)} total keywords analysed for: {', '.join(seeds[:3])}", s)

    section_header(story, "All Keywords by Search Volume", s)
    plain_box(story, "Keywords sorted by monthly search volume. Focus on High opportunity first — good volume, lower competition. CPC (cost per click) shows what advertisers pay, which signals commercial intent.", s)

    rows = []
    for k in keywords[:40]:
        rows.append([k["keyword"][:45], f"{k['volume']:,}", str(k["difficulty"]) + "/100" if k["difficulty"] else "—",
                     f"${k['cpc']}", k["intent"].title(), k["opportunity"]])
    standard_table(story, ["Keyword", "Vol/mo", "Difficulty", "CPC", "Intent", "Opportunity"],
                   rows, [6.5*cm, 1.8*cm, 2.2*cm, 1.5*cm, 2*cm, 3*cm])

    if high:
        section_header(story, "🔥 Priority Targets — Start Here", s)
        plain_box(story, "These have enough search volume to matter AND low enough competition to rank for. These are your quick wins.", s)
        rows2 = [[k["keyword"][:45], f"{k['volume']:,}", str(k["difficulty"])+"/100" if k["difficulty"] else "—", k["intent"].title()] for k in high[:15]]
        standard_table(story, ["Keyword", "Vol/mo", "Difficulty", "Intent"], rows2, [8*cm, 2.5*cm, 3*cm, 3.5*cm])

    section_header(story, "What To Do With These Keywords", s)
    actions = [
        "1. Pick your top 5 High-opportunity keywords.",
        "2. Create one dedicated page on your site for each keyword.",
        "3. Include the keyword in: page title, URL, H1 heading, first paragraph, and image alt text.",
        "4. Write at least 800 words of genuinely useful content per page.",
        "5. Run this report again in 60 days — new keywords will appear as your site grows.",
    ]
    for a in actions:
        story.append(Paragraph(a, ParagraphStyle("a", fontSize=10, textColor=C_DARK, spaceAfter=6, leading=16, leftIndent=10)))

    pdf_footer_block(story, s)
    doc.build(story)
    return os.path.join(REPORTS_DIR, filename)

def run(domain, seeds=None, location="India"):
    print(f"\n🔍 {BRAND_NAME} Keyword Research — {domain}")
    if not seeds:
        print("Enter seed keywords (comma separated, e.g. 'pg accommodation hyderabad, paying guest gachibowli'):")
        raw = input("  Seeds: ").strip()
        seeds = [s.strip() for s in raw.split(",") if s.strip()]
    if not seeds:
        print("No seeds provided."); return
    print(f"\n  Fetching keyword ideas for: {', '.join(seeds)}...")
    keywords = fetch_keywords(seeds, location)
    print(f"  Found {len(keywords)} keywords\n")
    high = [k for k in keywords if "High" in k["opportunity"]]
    print(f"  {'Keyword':<45} {'Vol':>8} {'Diff':>6} {'Opp':>12}")
    print("  " + "-"*75)
    for k in keywords[:20]:
        print(f"  {k['keyword'][:44]:<45} {k['volume']:>8,} {str(k['difficulty'])+'/100':>6} {k['opportunity']:>12}")
    print(f"\n  Generating PDF...")
    pdf = generate_pdf(domain, seeds, keywords, location)
    print(f"  ✅ Saved: {pdf}")
    os.system(f"open '{pdf}'")

if __name__ == "__main__":
    domain   = sys.argv[1] if len(sys.argv) > 1 else input("  Domain: ").strip()
    location = sys.argv[2] if len(sys.argv) > 2 else "India"
    run(domain, location=location)
