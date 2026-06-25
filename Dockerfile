# StrathenX SEO Check — production image (Python + Chromium)
FROM python:3.11-slim

# System deps for Chromium / Playwright
ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright

WORKDIR /app

# Install Python deps first (better layer caching)
COPY requirements.txt .
RUN pip install --upgrade pip && pip install -r requirements.txt

# Install Chromium + its OS dependencies
RUN playwright install --with-deps chromium

# Copy the app
COPY . .

# Render/Railway/Fly inject PORT; gunicorn binds to it.
ENV PORT=8080
EXPOSE 8080

# One report takes ~90s, so workers need a long timeout.
# --chdir web so "server:app" and local imports (engine, deep_audit) resolve.
CMD gunicorn server:app \
    --chdir web \
    --bind 0.0.0.0:${PORT} \
    --workers 2 \
    --threads 4 \
    --timeout 240 \
    --graceful-timeout 30 \
    --access-logfile - \
    --error-logfile -
