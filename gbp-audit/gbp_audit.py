#!/usr/bin/env python3
"""
StrathenX — Google Business Profile Audit
For local businesses — checks GBP signals via DataForSEO.
"""

import os, sys, requests
from datetime import datetime
from base64 import b64encode
from urllib.parse import urlparse

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from core.brand import BRAND_NAME
from core.pdf_base import *

DATAFORSEO_USER = "mir@cleverx.com"
DATAFORSEO_PASS = "5a38a55ec75e33fd"

def auth():
    return {"Authorization": f"Basic {b64encode(f'{DATAFORSEO_USER}:{DATAFORSEO_PASS}'.encode()).decode()}", "Content-Type": "application/json"}

def search_business(business_name, location):
    r = requests.post("https://api.dataforseo.com/v3/business_data/business_listings/search/live",
        headers=auth(), json=[{"keyword": business_name, "location_name": location, "limit": 5}])
    data = r.json()
    try:
        return data["tasks"][0]["result"][0].get("items", [])
    except:
        return []

def generate_pdf(business_name, location, listings):
    s = styles()
    slug = business_name.lower().replace(" ", "-")
    filename = f"{slug}-gbp-audit-{datetime.today().strftime('%Y-%m-%d')}.pdf"
    doc = new_doc(filename)
    story = []

    biz = listings[0] if listings else {}
    rating      = biz.get("rating", {}).get("value", 0)
    review_count = biz.get("rating", {}).get("votes_count", 0)
    is_claimed  = biz.get("is_claimed", False)
    categories  = biz.get("categories", [])
    phone       = biz.get("phone", "")
    website     = biz.get("website", "")
    hours       = biz.get("work_hours", {})
    address     = biz.get("address", "")
    photos      = biz.get("photos_count", 0)

    # Score
    score = 0
    if is_claimed:    score += 20
    if rating >= 4.0: score += 20
    if review_count >= 50: score += 20
    elif review_count >= 10: score += 10
    if phone:         score += 10
    if website:       score += 10
    if categories:    score += 10
    if photos >= 10:  score += 10

    label = "Strong Profile" if score >= 80 else "Average" if score >= 50 else "Weak Profile"

    cover_block(story, "Google Business Profile Audit", f"Local SEO analysis for {business_name}", business_name, s)
    score_block(story, score, f"GBP Health: {label}",
        f"Rating: {rating}★ from {review_count} reviews · {'Claimed ✅' if is_claimed else 'Unclaimed ❌'}", s)

    plain_box(story, "Your Google Business Profile is your most important local SEO asset. It controls whether you appear in Google Maps, the local '3-pack' shown above organic results, and Google Search for location-based queries.", s)

    if biz:
        section_header(story, "Your Current Profile", s)
        standard_table(story, ["Field", "Value", "Status"],
            [["Business Name", business_name, "✅"],
             ["Address", address or "Not found", "✅" if address else "❌"],
             ["Phone", phone or "Missing", "✅" if phone else "❌"],
             ["Website", website or "Missing", "✅" if website else "❌"],
             ["Star Rating", f"{rating} ★", "✅" if rating >= 4.0 else "⚠️"],
             ["Review Count", str(review_count), "✅" if review_count >= 50 else "⚠️" if review_count >= 10 else "❌"],
             ["Claimed", "Yes" if is_claimed else "No — URGENT", "✅" if is_claimed else "❌"],
             ["Categories", ", ".join(categories[:3]) if categories else "None found", "✅" if categories else "❌"],
             ["Photos", str(photos), "✅" if photos >= 10 else "⚠️"]],
            [4*cm, 7*cm, 3*cm])

        # Competitors
        if len(listings) > 1:
            section_header(story, "Competitor Comparison", s)
            plain_box(story, "Review count is the #1 proxy for Google Maps ranking. The more reviews you have (and the faster you get them), the higher you rank.", s)
            rows = []
            for l in listings[:5]:
                r_val = l.get("rating", {}).get("value", 0)
                r_cnt = l.get("rating", {}).get("votes_count", 0)
                name  = l.get("title", "Unknown")[:30]
                rows.append([name, f"{r_val}★", str(r_cnt), "✅ You" if name == business_name else ""])
            standard_table(story, ["Business", "Rating", "Reviews", ""], rows, [6*cm, 3*cm, 3*cm, 5*cm])

    # Issues & fixes
    section_header(story, "What To Fix", s)
    if not is_claimed:
        fix_block(story, "❌ URGENT: Profile Not Claimed",
            "Your GBP is unclaimed",
            "Anyone can suggest edits to your profile. Google gives lower rankings to unclaimed profiles.",
            "Go to business.google.com and claim your profile immediately. Free.", s)
    if review_count < 50:
        fix_block(story, "⚠️ Low Review Count",
            f"You have {review_count} reviews",
            f"Your competitors likely have more. Review count directly impacts Maps ranking.",
            "Set up a system to ask every happy customer for a review. A simple WhatsApp message after service works.", s)
    if not categories:
        fix_block(story, "⚠️ Missing Categories",
            "No category data found",
            "Categories control which searches trigger your listing. Wrong or missing categories = invisible for key searches.",
            "Add your primary category and 3-5 secondary categories in GBP dashboard.", s)
    if photos < 10:
        fix_block(story, "⚠️ Too Few Photos",
            f"Only {photos} photos on your profile",
            "Google shows businesses with more photos higher. Customers also engage more with photo-rich listings.",
            "Upload 20+ photos: exterior, interior, team, products/services, before-after shots.", s)

    pdf_footer_block(story, s)
    doc.build(story)
    return os.path.join(REPORTS_DIR, filename)

def run(business_name, location="Hyderabad, India"):
    print(f"\n📍 {BRAND_NAME} GBP Audit — {business_name} in {location}\n")
    print("  Searching Google Business listings...")
    listings = search_business(business_name, location)
    print(f"  Found {len(listings)} listings")
    if not listings:
        print("  ⚠️  No listings found. Check business name and location.")
        return
    print("  Generating PDF...")
    pdf = generate_pdf(business_name, location, listings)
    print(f"  ✅ Saved: {pdf}")
    os.system(f"open '{pdf}'")

if __name__ == "__main__":
    name     = sys.argv[1] if len(sys.argv) > 1 else input("  Business name: ").strip()
    location = sys.argv[2] if len(sys.argv) > 2 else input("  Location (e.g. Hyderabad, India): ").strip() or "Hyderabad, India"
    run(name, location)
