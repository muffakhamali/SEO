#!/usr/bin/env python3
"""
RankPilot — Competitor Gap Analysis
Shows keywords competitors rank for that your client doesn't.
Outputs a clean PDF report.
"""

import os
import sys
import requests
from datetime import datetime
from urllib.parse import urlparse
from base64 import b64encode

# ── Config ────────────────────────────────────────────────────────────────────
DATAFORSEO_USER = "mir@cleverx.com"
DATAFORSEO_PASS = "5a38a55ec75e33fd"
REPORTS_DIR = os.path.join(os.path.dirname(__file__), "../reports")

def dfs_auth():
    token = b64encode(f"{DATAFORSEO_USER}:{DATAFORSEO_PASS}".encode()).decode()
    return {"Authorization": f"Basic {token}", "Content-Type": "application/json"}

# ── Fetch ranked keywords for a domain ───────────────────────────────────────
def fetch_ranked_keywords(domain, location="India", lang="en", limit=100):
    print(f"  Fetching keywords for {domain}...")
    payload = [{
        "target": domain,
        "location_name": location,
        "language_code": lang,
        "limit": limit,
        "order_by": ["keyword_data.keyword_info.search_volume,desc"],
        "filters": ["keyword_data.keyword_info.search_volume", ">", 10]
    }]
    r = requests.post(
        "https://api.dataforseo.com/v3/dataforseo_labs/google/ranked_keywords/live",
        headers=dfs_auth(),
        json=payload
    )
    data = r.json()
    try:
        items = data["tasks"][0]["result"][0]["items"]
        return {
            item["keyword_data"]["keyword"]: {
                "position": item["ranked_serp_element"]["serp_item"]["rank_absolute"],
                "search_volume": item["keyword_data"]["keyword_info"]["search_volume"],
                "url": item["ranked_serp_element"]["serp_item"].get("url", ""),
                "cpc": item["keyword_data"]["keyword_info"].get("cpc", 0),
                "difficulty": item["keyword_data"].get("keyword_properties", {}).get("keyword_difficulty", 0)
            }
            for item in (items or [])
        }
    except (KeyError, IndexError, TypeError):
        return {}

# ── Find the gap ──────────────────────────────────────────────────────────────
def find_gap(client_keywords, competitor_keywords):
    gaps = []
    for keyword, data in competitor_keywords.items():
        if keyword not in client_keywords:
            gaps.append({
                "keyword": keyword,
                "competitor_position": data["position"],
                "search_volume": data["search_volume"],
                "cpc": data["cpc"],
                "difficulty": data["difficulty"],
                "competitor_url": data["url"],
                "opportunity": "🔥 High" if data["search_volume"] > 1000 and data["difficulty"] < 40
                               else "⚡ Medium" if data["search_volume"] > 200
                               else "📌 Low"
            })
    # Sort by search volume descending
    return sorted(gaps, key=lambda x: x["search_volume"], reverse=True)

# ── Generate PDF ──────────────────────────────────────────────────────────────
def generate_pdf(client_domain, competitor_domain, client_kws, competitor_kws, gaps):
    try:
        from reportlab.lib.pagesizes import A4
        from reportlab.lib import colors
        from reportlab.lib.styles import ParagraphStyle
        from reportlab.lib.units import cm
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, HRFlowable
        from reportlab.lib.enums import TA_CENTER
    except ImportError:
        os.system(f"{sys.executable} -m pip install reportlab -q")
        from reportlab.lib.pagesizes import A4
        from reportlab.lib import colors
        from reportlab.lib.styles import ParagraphStyle
        from reportlab.lib.units import cm
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, HRFlowable
        from reportlab.lib.enums import TA_CENTER

    os.makedirs(REPORTS_DIR, exist_ok=True)
    date_str = datetime.today().strftime("%Y-%m-%d")
    filename = os.path.join(REPORTS_DIR, f"{client_domain}-vs-{competitor_domain}-gap-{date_str}.pdf")

    doc = SimpleDocTemplate(filename, pagesize=A4,
                            rightMargin=2*cm, leftMargin=2*cm,
                            topMargin=2*cm, bottomMargin=2*cm)

    DARK      = colors.HexColor("#1a1a2e")
    ACCENT    = colors.HexColor("#4361ee")
    GREEN     = colors.HexColor("#2dc653")
    RED       = colors.HexColor("#e63946")
    ORANGE    = colors.HexColor("#f4a261")
    LIGHT     = colors.HexColor("#f8f9fa")
    MID_GREY  = colors.HexColor("#6c757d")

    s_brand   = ParagraphStyle("brand",  fontSize=11, textColor=ACCENT, fontName="Helvetica-Bold")
    s_h1      = ParagraphStyle("h1",     fontSize=22, textColor=DARK,   fontName="Helvetica-Bold", spaceAfter=4)
    s_h2      = ParagraphStyle("h2",     fontSize=13, textColor=ACCENT,  fontName="Helvetica-Bold", spaceBefore=14, spaceAfter=6)
    s_body    = ParagraphStyle("body",   fontSize=10, textColor=DARK,   leading=16, spaceAfter=4)
    s_footer  = ParagraphStyle("footer", fontSize=8,  textColor=MID_GREY, alignment=TA_CENTER, spaceBefore=8)
    s_small   = ParagraphStyle("small",  fontSize=9,  textColor=MID_GREY)

    story = []

    # Header
    story.append(Paragraph("RankPilot", s_brand))
    story.append(Paragraph("Competitor Keyword Gap Report", s_h1))
    story.append(Paragraph(f"<b>Your site:</b> {client_domain}", s_body))
    story.append(Paragraph(f"<b>Competitor:</b> {competitor_domain}", s_body))
    story.append(Paragraph(f"<b>Date:</b> {datetime.today().strftime('%B %d, %Y')}", s_body))
    story.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor("#dee2e6"), spaceAfter=12))

    # Summary cards
    high = sum(1 for g in gaps if "High" in g["opportunity"])
    med  = sum(1 for g in gaps if "Medium" in g["opportunity"])
    low  = sum(1 for g in gaps if "Low" in g["opportunity"])

    summary_data = [
        [
            Paragraph(f"<font size=28 color='#4361ee'><b>{len(client_kws)}</b></font><br/><font size=9 color='grey'>Your Keywords</font>", ParagraphStyle("c", alignment=TA_CENTER)),
            Paragraph(f"<font size=28 color='#4361ee'><b>{len(competitor_kws)}</b></font><br/><font size=9 color='grey'>Competitor Keywords</font>", ParagraphStyle("c", alignment=TA_CENTER)),
            Paragraph(f"<font size=28 color='#e63946'><b>{len(gaps)}</b></font><br/><font size=9 color='grey'>Keywords You're Missing</font>", ParagraphStyle("c", alignment=TA_CENTER)),
            Paragraph(f"<font size=28 color='#2dc653'><b>{high}</b></font><br/><font size=9 color='grey'>High Opportunities</font>", ParagraphStyle("c", alignment=TA_CENTER)),
        ]
    ]
    summary_table = Table(summary_data, colWidths=[4*cm, 4*cm, 4.5*cm, 4.5*cm])
    summary_table.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,-1), LIGHT),
        ("PADDING", (0,0), (-1,-1), 12),
        ("VALIGN", (0,0), (-1,-1), "MIDDLE"),
        ("GRID", (0,0), (-1,-1), 0.5, colors.HexColor("#dee2e6")),
    ]))
    story.append(summary_table)

    # Top opportunities
    story.append(Paragraph("🔥 Top Keyword Opportunities", s_h2))
    story.append(Paragraph(
        f"These are keywords <b>{competitor_domain}</b> ranks for that <b>{client_domain}</b> is missing completely. "
        "Sorted by search volume — tackle high opportunity ones first.",
        s_body
    ))
    story.append(Spacer(1, 0.3*cm))

    kw_data = [["Keyword", "Vol/mo", "Comp. Pos.", "Difficulty", "Opportunity"]]
    for gap in gaps[:30]:
        kw_data.append([
            gap["keyword"][:45],
            f"{gap['search_volume']:,}",
            f"#{gap['competitor_position']}",
            f"{gap['difficulty']}/100" if gap['difficulty'] else "—",
            gap["opportunity"]
        ])

    kw_table = Table(kw_data, colWidths=[6.5*cm, 2*cm, 2.5*cm, 2.5*cm, 3.5*cm])
    kw_table.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,0), ACCENT),
        ("TEXTCOLOR", (0,0), (-1,0), colors.white),
        ("FONTNAME", (0,0), (-1,0), "Helvetica-Bold"),
        ("FONTSIZE", (0,0), (-1,-1), 8),
        ("ROWBACKGROUNDS", (0,1), (-1,-1), [colors.white, LIGHT]),
        ("GRID", (0,0), (-1,-1), 0.5, colors.HexColor("#dee2e6")),
        ("PADDING", (0,0), (-1,-1), 6),
        ("VALIGN", (0,0), (-1,-1), "MIDDLE"),
    ]))
    story.append(kw_table)

    # What to do next
    story.append(Paragraph("What To Do Next", s_h2))
    actions = [
        "1. Pick the top 5 High Opportunity keywords above.",
        "2. For each keyword, create a dedicated page on your site targeting that term.",
        "3. Make sure the keyword appears in: page title, H1, URL, first paragraph, and image alt text.",
        "4. Write at least 800 words of genuinely useful content around the topic.",
        "5. Run this report again in 30 days to track progress.",
    ]
    for action in actions:
        story.append(Paragraph(action, ParagraphStyle("action", fontSize=10, textColor=DARK, spaceAfter=6, leading=16, leftIndent=10)))

    # Keywords the client has that competitor doesn't
    client_only = [kw for kw in client_kws if kw not in competitor_kws]
    if client_only:
        story.append(Paragraph("Your Unique Keywords (Competitor Doesn't Rank For These)", s_h2))
        story.append(Paragraph(
            "These are keywords where YOU have an advantage. Protect and strengthen these pages.",
            s_body
        ))
        unique_data = [["Keyword", "Your Position", "Search Volume"]]
        for kw in client_only[:15]:
            d = client_kws[kw]
            unique_data.append([kw[:50], f"#{d['position']}", f"{d['search_volume']:,}"])

        unique_table = Table(unique_data, colWidths=[8*cm, 4*cm, 5*cm])
        unique_table.setStyle(TableStyle([
            ("BACKGROUND", (0,0), (-1,0), GREEN),
            ("TEXTCOLOR", (0,0), (-1,0), colors.white),
            ("FONTNAME", (0,0), (-1,0), "Helvetica-Bold"),
            ("FONTSIZE", (0,0), (-1,-1), 9),
            ("ROWBACKGROUNDS", (0,1), (-1,-1), [colors.white, LIGHT]),
            ("GRID", (0,0), (-1,-1), 0.5, colors.HexColor("#dee2e6")),
            ("PADDING", (0,0), (-1,-1), 6),
        ]))
        story.append(unique_table)

    # Footer
    story.append(Spacer(1, 1*cm))
    story.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor("#dee2e6")))
    story.append(Paragraph(
        f"Generated by RankPilot · {datetime.today().strftime('%B %d, %Y')} · Confidential",
        s_footer
    ))

    doc.build(story)
    return filename

# ── Main ──────────────────────────────────────────────────────────────────────
def run(client_domain, competitor_domain, location="India"):
    print(f"\n🔍 RankPilot Competitor Gap — {client_domain} vs {competitor_domain}")
    print(f"📅 {datetime.today().strftime('%Y-%m-%d %H:%M')}\n")

    print("Step 1/3 — Fetching your keyword rankings...")
    client_kws = fetch_ranked_keywords(client_domain, location)
    print(f"  Found {len(client_kws)} keywords for {client_domain}")

    print("\nStep 2/3 — Fetching competitor keyword rankings...")
    competitor_kws = fetch_ranked_keywords(competitor_domain, location)
    print(f"  Found {len(competitor_kws)} keywords for {competitor_domain}")

    if not competitor_kws:
        print("\n⚠️  No data found for competitor. They may be too small or not indexed well.")
        return

    print("\nStep 3/3 — Calculating keyword gaps...")
    gaps = find_gap(client_kws, competitor_kws)
    print(f"  Found {len(gaps)} keywords you're missing\n")

    # Console preview
    high_ops = [g for g in gaps if "High" in g["opportunity"]]
    print(f"{'='*65}")
    print(f"  {len(gaps)} missing keywords | {len(high_ops)} high opportunities")
    print(f"{'='*65}\n")

    print(f"{'Keyword':<40} {'Vol':>7} {'Comp Pos':>9} {'Opp':>12}")
    print("-" * 70)
    for g in gaps[:15]:
        print(f"{g['keyword'][:39]:<40} {g['search_volume']:>7,} {g['competitor_position']:>9} {g['opportunity']:>12}")

    print(f"\nGenerating PDF report...")
    pdf = generate_pdf(client_domain, competitor_domain, client_kws, competitor_kws, gaps)
    print(f"\n✅ Report saved: {pdf}")
    os.system(f"open '{pdf}'")

if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: python3 gap.py <your-domain> <competitor-domain> [location]")
        print("Example: python3 gap.py abodepg.in nestaway.com India")
        sys.exit(1)

    client     = sys.argv[1]
    competitor = sys.argv[2]
    location   = sys.argv[3] if len(sys.argv) > 3 else "India"
    run(client, competitor, location)
