# Dockerfile for SKK Migas Tender Monitor
FROM python:3.11-slim

# Install system dependencies required by Playwright/Chromium
RUN apt-get update && apt-get install -y \
    wget curl gnupg \
    libglib2.0-0 libnss3 libnspr4 libdbus-1-3 libatk1.0-0 \
    libatk-bridge2.0-0 libcups2 libdrm2 libxkbcommon0 libxcomposite1 \
    libxdamage1 libxfixes3 libxrandr2 libgbm1 libasound2 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Install Playwright browsers
RUN playwright install chromium --with-deps

# Copy application source
COPY . .

# Create data and log directories
RUN mkdir -p data logs

# Run as non-root for security
RUN useradd -m appuser && chown -R appuser:appuser /app
USER appuser

# Environment variables (override at runtime)
ENV TELEGRAM_BOT_TOKEN=""
ENV TELEGRAM_CHAT_ID=""
ENV POLL_INTERVAL_MINUTES="5"
ENV LOG_LEVEL="INFO"

CMD ["python", "main.py"]
