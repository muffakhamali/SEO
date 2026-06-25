# Deploying StrathenX SEO Check

This app is a Flask service that runs a headless Chromium (for rendering sites +
generating PDFs) and takes ~90s per report. It needs a host that runs **Python +
a real browser + long requests** — not static/serverless hosting.

Everything is containerised (see `Dockerfile`), so any Docker host works.

---

## Option A — Render (easiest, has a free tier)

1. Push this folder to a **GitHub repo** (private is fine).
   ```bash
   cd ~/Desktop/strathenx
   git init && git add . && git commit -m "StrathenX SEO Check"
   # create a repo on github.com, then:
   git remote add origin https://github.com/<you>/strathenx-seo.git
   git push -u origin main
   ```
   (`.env`, `venv/`, and generated PDFs are gitignored — secrets never leave your machine.)

2. On **render.com** → **New + → Blueprint** → connect the repo.
   Render reads `render.yaml` and sets up the Docker web service automatically.

3. In the service's **Environment** tab, add your secrets (these are NOT in the repo):
   - `ANTHROPIC_API_KEY`  = your Claude key
   - `DATAFORSEO_USERNAME` = mir@cleverx.com
   - `DATAFORSEO_PASSWORD` = your DataForSEO password

4. Deploy. First build takes ~5–8 min (it installs Chromium).

**Free tier notes:** 512MB RAM + the service sleeps after 15 min idle (first
request after a nap is slow). If Chromium runs out of memory on big sites, change
`plan: free` → `plan: starter` ($7/mo) in `render.yaml` and redeploy.

---

## Option B — Oracle Cloud "Always Free" VPS (truly free, more setup)

1. Create an Oracle Cloud account → launch an **Always Free** Ampere (ARM) VM,
   Ubuntu 22.04, with a public IP. Open port 80/443 in the security list.
2. SSH in and install Docker:
   ```bash
   sudo apt update && sudo apt install -y docker.io
   ```
3. Copy this folder up (e.g. `scp -r` or `git clone`), then:
   ```bash
   sudo docker build -t strathenx .
   sudo docker run -d --restart unless-stopped -p 80:8080 \
     -e ANTHROPIC_API_KEY=... \
     -e DATAFORSEO_USERNAME=mir@cleverx.com \
     -e DATAFORSEO_PASSWORD=... \
     -e FLASK_DEBUG=0 \
     --name strathenx strathenx
   ```
4. (Recommended) put **Caddy** or **nginx** in front for HTTPS.

---

## Pointing your domain

Add a **subdomain** in your DNS that points at the deployed app:

- **Render:** in the service → Settings → Custom Domain → add `check.strathenx.com`,
  then create the CNAME it shows you at your DNS provider.
- **VPS:** create an `A` record `check.strathenx.com → <server IP>`.

Then link to it from your main strathenx.com site (a "Free SEO Check" button).

---

## Local run (unchanged)

```bash
cd ~/Desktop/strathenx && source venv/bin/activate && python3 web/server.py
# http://127.0.0.1:5001  (use domain "demo.com" to test free, no API spend)
```

## Cost reminder

Hosting can be free, but each generated report still costs **~₹10** in API calls
(DataForSEO + Claude). Price your report well above that.
