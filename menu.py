#!/usr/bin/env python3
"""
StrathenX — Unified Menu
Your complete SEO intelligence platform.
"""

import os, sys, subprocess

VENV_PYTHON = os.path.join(os.path.dirname(__file__), "venv/bin/python3")
BASE = os.path.dirname(__file__)
sys.path.insert(0, BASE)

def clear():
    os.system("clear")

def header():
    print("\033[38;5;220m  ╔═══════════════════════════════════╗")
    print("  ║   StrathenX SEO Check               ║")
    print("  ║   Powered by StrathenX             ║")
    print("  ╚═══════════════════════════════════╝\033[0m\n")

def menu():
    clear(); header()
    print("""  PROSPECT & PITCH
  ──────────────────────────────────────────
  1   Client Audit (Full)       Deep audit → pitch PDF

  ONGOING CLIENT WORK
  ──────────────────────────────────────────
  2   Rank Tracker              Weekly keyword positions from GSC
  3   Competitor Gap            Keywords competitor ranks for, you don't
  4   Keyword Research          Find the best keywords to target
  5   Content Brief             Exact brief for a piece of content

  TECHNICAL TOOLS
  ──────────────────────────────────────────
  6   Site Audit                Single-page SEO health check + PDF
  7   Page Speed                Core Web Vitals deep dive
  8   Broken Links              Find all broken links on a site
  9   Schema Validator          Check structured data markup
  10  AI Visibility             Is client in ChatGPT/Perplexity?
  11  GBP Audit                 Google Business Profile (local biz)

  SETTINGS
  ──────────────────────────────────────────
  12  Add a new client
   0  Exit
  ──────────────────────────────────────────""")

def ask(prompt, default=None):
    val = input(f"  {prompt}" + (f" [{default}]" if default else "") + ": ").strip()
    return val if val else default

def run_py(script, *args):
    subprocess.run([VENV_PYTHON, os.path.join(BASE, script)] + list(args))

def list_clients():
    d = os.path.join(BASE, "data/clients")
    if not os.path.exists(d): return []
    return [c for c in os.listdir(d) if os.path.isdir(os.path.join(d, c))]

def pick_domain(prompt="Client domain"):
    clients = list_clients()
    if clients:
        print(f"\n  \033[94mSaved clients:\033[0m")
        for i, c in enumerate(clients, 1):
            print(f"  {i}. {c}")
        print(f"  {len(clients)+1}. Enter manually")
        choice = ask("Pick")
        try:
            idx = int(choice) - 1
            if 0 <= idx < len(clients):
                return clients[idx]
        except: pass
    return ask(prompt)

def wait():
    input("\n  Press Enter to return to menu...")

def opt_1():
    clear(); header()
    print("  1. CLIENT AUDIT (FULL)\n")
    domain = pick_domain("Domain to audit")
    if not domain: return
    print(f"\n  Paste this into Claude Desktop:\n")
    print(f"  \033[93m/client-audit {domain} --deep\033[0m\n")
    if input("  Run quick site audit instead now? (y/n): ").strip().lower() == "y":
        url = domain if domain.startswith("http") else f"https://{domain}"
        run_py("site-audit/audit.py", url)
    wait()

def opt_2():
    clear(); header()
    print("  2. RANK TRACKER\n")
    domain = pick_domain()
    if not domain: return
    gsc = domain if domain.startswith("sc-domain:") else f"sc-domain:{domain.replace('https://','').replace('http://','')}"
    run_py("rank-tracker/tracker.py", gsc)
    wait()

def opt_3():
    clear(); header()
    print("  3. COMPETITOR GAP\n")
    your = pick_domain("Your client's domain").replace("sc-domain:","")
    comp = ask("Competitor domain")
    loc  = ask("Location", "India")
    if not your or not comp: return
    run_py("competitor-gap/gap.py", your, comp, loc)
    wait()

def opt_4():
    clear(); header()
    print("  4. KEYWORD RESEARCH\n")
    domain = pick_domain()
    loc    = ask("Location", "India")
    run_py("keyword-research/keywords.py", domain, loc)
    wait()

def opt_5():
    clear(); header()
    print("  5. CONTENT BRIEF\n")
    keyword = ask("Target keyword")
    domain  = pick_domain()
    loc     = ask("Location", "India")
    if not keyword or not domain: return
    run_py("content-brief/content_brief.py", keyword, domain, loc)
    wait()

def opt_6():
    clear(); header()
    print("  6. SITE AUDIT\n")
    domain = pick_domain()
    if not domain: return
    url = domain if domain.startswith("http") else f"https://{domain}"
    run_py("site-audit/audit.py", url)
    wait()

def opt_7():
    clear(); header()
    print("  7. PAGE SPEED\n")
    domain = pick_domain()
    if not domain: return
    url = domain if domain.startswith("http") else f"https://{domain}"
    run_py("pagespeed/pagespeed.py", url)
    wait()

def opt_8():
    clear(); header()
    print("  8. BROKEN LINKS\n")
    domain = pick_domain()
    if not domain: return
    url = domain if domain.startswith("http") else f"https://{domain}"
    run_py("broken-links/broken_links.py", url)
    wait()

def opt_9():
    clear(); header()
    print("  9. SCHEMA VALIDATOR\n")
    domain   = pick_domain()
    biz_type = ask("Business type (local/ecommerce/saas/healthcare/general)", "general")
    if not domain: return
    url = domain if domain.startswith("http") else f"https://{domain}"
    run_py("schema-validator/schema_validator.py", url, biz_type)
    wait()

def opt_10():
    clear(); header()
    print("  10. AI VISIBILITY\n")
    domain = pick_domain()
    if not domain: return
    run_py("ai-visibility/ai_visibility.py", domain)
    wait()

def opt_11():
    clear(); header()
    print("  11. GBP AUDIT\n")
    name = ask("Business name")
    loc  = ask("Location", "Hyderabad, India")
    if not name: return
    run_py("gbp-audit/gbp_audit.py", name, loc)
    wait()

def opt_12():
    clear(); header()
    print("  12. ADD NEW CLIENT\n")
    domain = ask("Client domain")
    if not domain: return
    d = os.path.join(BASE, f"data/clients/{domain}")
    os.makedirs(d, exist_ok=True)
    import datetime as dt
    with open(os.path.join(d, "config.txt"), "w") as f:
        f.write(f"domain={domain}\ngsc_property=sc-domain:{domain}\nadded={dt.date.today()}\n")
    print(f"\n  \033[92m✅ Client '{domain}' added!\033[0m")
    print(f"\n  Onboarding checklist:")
    print(f"  1. Verify site in Google Search Console")
    print(f"  2. Add gsc-reader@gsc-mcp-499908.iam.gserviceaccount.com as Full user in GSC")
    print(f"  3. Run Client Audit (option 1)")
    print(f"  4. Run Rank Tracker (option 2) weekly")
    wait()

handlers = {"1":opt_1,"2":opt_2,"3":opt_3,"4":opt_4,"5":opt_5,"6":opt_6,
            "7":opt_7,"8":opt_8,"9":opt_9,"10":opt_10,"11":opt_11,"12":opt_12}

def main():
    while True:
        menu()
        choice = input("\n  Pick an option: ").strip()
        if choice == "0":
            clear(); print("\n  \033[93mStrathenX\033[0m — see you.\n"); sys.exit(0)
        if choice in handlers:
            handlers[choice]()

if __name__ == "__main__":
    main()
