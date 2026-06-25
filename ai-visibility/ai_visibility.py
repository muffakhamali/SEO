#!/usr/bin/env python3
"""
StrathenX — AI Visibility Check
Is your client mentioned in ChatGPT, Perplexity, and Google AI Overviews?
Uses DataForSEO LLM Mentions API.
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

def check_llm_mentions(domain):
    """Check if domain is mentioned by LLMs."""
    r = requests.post("https://api.dataforseo.com/v3/ai_optimization/llm_mentions/live",
        headers=auth(), json=[{"target": domain, "limit": 20}])
    data = r.json()
    try:
        return data["tasks"][0]["result"][0].get("items", [])
    except:
        return []

def check_domain_summary(domain):
    """Get AI visibility summary metrics."""
    r = requests.post("https://api.dataforseo.com/v3/ai_optimization/llm_mentions/agg_metrics/live",
        headers=auth(), json=[{"target": domain}])
    data = r.json()
    try:
        return data["tasks"][0]["result"][0]
    except:
        return {}

def generate_pdf(domain, mentions, summary):
    s = styles()
    filename = f"{domain}-ai-visibility-{datetime.today().strftime('%Y-%m-%d')}.pdf"
    doc = new_doc(filename)
    story = []

    mention_count = len(mentions)
    score = min(100, mention_count * 5) if mentions else 0
    label = "Visible" if score > 40 else "Weak" if score > 10 else "Invisible"

    cover_block(story, "AI Visibility Report", f"How {domain} appears in AI search", domain, s)
    score_block(story, score, f"AI Visibility: {label}",
        f"Found in {mention_count} AI-generated responses across ChatGPT, Perplexity, and Gemini", s)

    section_header(story, "What is AI Visibility?", s)
    plain_box(story, "When someone asks ChatGPT or Perplexity a question, it recommends websites and brands in its answer. AI Visibility measures how often YOUR brand gets recommended. In 2026, more people start searches in AI than in Google — being invisible here is like being invisible on Google in 2010.", s)

    section_header(story, "Where You Appear (or Don't)", s)
    platforms = [
        ["ChatGPT", "✅ Mentioned" if any("chatgpt" in str(m).lower() for m in mentions) else "❌ Not Found", "Largest AI search platform globally"],
        ["Perplexity", "✅ Mentioned" if any("perplexity" in str(m).lower() for m in mentions) else "❌ Not Found", "Fast-growing AI search, popular in B2B"],
        ["Google AI Overview", "✅ Mentioned" if any("google" in str(m).lower() for m in mentions) else "❌ Not Found", "Appears at top of Google results"],
        ["Microsoft Copilot", "✅ Mentioned" if any("bing" in str(m).lower() or "copilot" in str(m).lower() for m in mentions) else "❌ Not Found", "Integrated into Windows and Office"],
    ]
    standard_table(story, ["Platform", "Status", "Why It Matters"], platforms, [4*cm, 4*cm, 9*cm])

    if mentions:
        section_header(story, "Mentions Found", s)
        rows = []
        for m in mentions[:10]:
            rows.append([
                str(m.get("llm_type", "AI")).title()[:20],
                str(m.get("query", "—"))[:50],
                str(m.get("mention_type", "—")).title(),
            ])
        standard_table(story, ["Platform", "Query That Triggered Mention", "Type"], rows, [4*cm, 9*cm, 4*cm])
    else:
        fix_block(story, "❌ Not mentioned in any AI platform",
            f"{domain} does not appear in AI-generated answers",
            "Competitors who ARE mentioned get free traffic from every AI search query in your niche",
            "Add an llms.txt file, create structured FAQ content, and build citations from authoritative sources", s)

    section_header(story, "How to Get AI to Mention You", s)
    fixes = [
        ("Add llms.txt to your site", "A simple text file that tells AI crawlers what your site is about and how to describe you", "Create /llms.txt at your domain root with your business description, services, and key facts"),
        ("Create FAQ content", "AI tools pull from Q&A formatted content more than regular pages", "Add a FAQ section to your homepage answering the top 10 questions in your niche"),
        ("Get mentioned in authoritative sources", "AI learns who to recommend from trusted sites that talk about you", "Get featured in industry directories, news articles, and review platforms"),
        ("Use structured data (Schema)", "Helps AI understand exactly what your business does", "Add Organization, Service, and FAQ schema markup to your key pages"),
    ]
    for title, why, how in fixes:
        fix_block(story, title, why, f"Why: {why}", how, s)

    pdf_footer_block(story, s)
    doc.build(story)
    return os.path.join(REPORTS_DIR, filename)

def run(domain):
    print(f"\n🤖 {BRAND_NAME} AI Visibility — {domain}\n")
    print("  Checking LLM mentions...")
    mentions = check_llm_mentions(domain)
    summary  = check_domain_summary(domain)
    print(f"  Found {len(mentions)} mentions\n")
    print(f"  Generating PDF...")
    pdf = generate_pdf(domain, mentions, summary)
    print(f"  ✅ Saved: {pdf}")
    os.system(f"open '{pdf}'")

if __name__ == "__main__":
    domain = sys.argv[1] if len(sys.argv) > 1 else input("  Domain: ").strip()
    run(domain)
