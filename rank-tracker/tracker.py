#!/usr/bin/env python3
"""
RankPilot — Rank Tracker
Pulls keyword positions from Google Search Console and tracks them over time.
Run weekly to build up historical data.
"""

import json
import os
import csv
from datetime import datetime, timedelta
from google.oauth2 import service_account
from googleapiclient.discovery import build

# ── Config ────────────────────────────────────────────────────────────────────
SERVICE_ACCOUNT_FILE = os.path.expanduser("~/Documents/gsc-service-account.json")
DATA_DIR = os.path.join(os.path.dirname(__file__), "../data/clients")
SCOPES = ["https://www.googleapis.com/auth/webmasters.readonly"]

# ── GSC Client ────────────────────────────────────────────────────────────────
def get_gsc_client():
    creds = service_account.Credentials.from_service_account_file(
        SERVICE_ACCOUNT_FILE, scopes=SCOPES
    )
    return build("searchconsole", "v1", credentials=creds)

# ── Fetch keyword positions ────────────────────────────────────────────────────
def fetch_positions(client, site_url, days_back=7):
    end_date = datetime.today().date()
    start_date = end_date - timedelta(days=days_back)

    response = client.searchanalytics().query(
        siteUrl=site_url,
        body={
            "startDate": str(start_date),
            "endDate": str(end_date),
            "dimensions": ["query", "page"],
            "rowLimit": 500,
            "orderBy": [{"fieldName": "impressions", "sortOrder": "DESCENDING"}]
        }
    ).execute()

    rows = response.get("rows", [])
    results = []
    for row in rows:
        results.append({
            "date": str(end_date),
            "keyword": row["keys"][0],
            "page": row["keys"][1],
            "position": round(row["position"], 1),
            "clicks": row["clicks"],
            "impressions": row["impressions"],
            "ctr": round(row["ctr"] * 100, 2)
        })
    return results

# ── Save to CSV ───────────────────────────────────────────────────────────────
def save_results(results, site_url):
    # Create a clean folder name from the domain
    domain = site_url.replace("sc-domain:", "").replace("https://", "").replace("/", "")
    client_dir = os.path.join(DATA_DIR, domain)
    os.makedirs(client_dir, exist_ok=True)

    filepath = os.path.join(client_dir, "rank-history.csv")
    file_exists = os.path.exists(filepath)

    with open(filepath, "a", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["date", "keyword", "page", "position", "clicks", "impressions", "ctr"])
        if not file_exists:
            writer.writeheader()
        writer.writerows(results)

    print(f"✅ Saved {len(results)} keywords for {domain}")
    return filepath

# ── Detect drops ──────────────────────────────────────────────────────────────
def detect_drops(filepath, threshold=5):
    rows = []
    with open(filepath, newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            rows.append(row)

    # Group by keyword, get last 2 entries
    from collections import defaultdict
    keyword_history = defaultdict(list)
    for row in rows:
        keyword_history[row["keyword"]].append(row)

    drops = []
    for keyword, history in keyword_history.items():
        if len(history) < 2:
            continue
        history.sort(key=lambda x: x["date"])
        prev = float(history[-2]["position"])
        curr = float(history[-1]["position"])
        change = curr - prev  # positive = dropped (higher number = worse rank)
        if change >= threshold:
            drops.append({
                "keyword": keyword,
                "prev_position": prev,
                "curr_position": curr,
                "drop": change,
                "page": history[-1]["page"]
            })

    return sorted(drops, key=lambda x: x["drop"], reverse=True)

# ── Main ──────────────────────────────────────────────────────────────────────
def run(site_url):
    print(f"\n🔍 RankPilot Tracker — {site_url}")
    print(f"📅 {datetime.today().strftime('%Y-%m-%d %H:%M')}\n")

    client = get_gsc_client()
    print("Fetching keyword positions from GSC...")
    results = fetch_positions(client, site_url)
    print(f"Found {len(results)} keywords\n")

    filepath = save_results(results, site_url)

    # Show top 10 by impressions
    print("\n📊 Top 10 Keywords by Impressions:")
    print(f"{'Keyword':<45} {'Position':>10} {'Clicks':>8} {'Impressions':>12} {'CTR':>6}")
    print("-" * 85)
    for r in results[:10]:
        print(f"{r['keyword'][:44]:<45} {r['position']:>10} {r['clicks']:>8} {r['impressions']:>12} {r['ctr']:>5}%")

    # Check for drops
    drops = detect_drops(filepath)
    if drops:
        print(f"\n⚠️  Position Drops (≥5 places):")
        print(f"{'Keyword':<45} {'Was':>6} {'Now':>6} {'Drop':>6}")
        print("-" * 65)
        for d in drops[:10]:
            print(f"{d['keyword'][:44]:<45} {d['prev_position']:>6} {d['curr_position']:>6} {'↓'+str(round(d['drop'])):>6}")
    else:
        print("\n✅ No significant drops detected.")

    # Quick wins (positions 4-20, high impressions)
    quick_wins = [r for r in results if 4 <= r["position"] <= 20 and r["impressions"] > 50]
    if quick_wins:
        print(f"\n🚀 Quick Wins (positions 4-20, push to page 1):")
        print(f"{'Keyword':<45} {'Position':>10} {'Impressions':>12}")
        print("-" * 70)
        for r in quick_wins[:10]:
            print(f"{r['keyword'][:44]:<45} {r['position']:>10} {r['impressions']:>12}")

    print(f"\n💾 Data saved to: {filepath}\n")

if __name__ == "__main__":
    import sys
    site = sys.argv[1] if len(sys.argv) > 1 else "sc-domain:abodepg.in"
    run(site)
