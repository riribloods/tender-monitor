# Dockerfile for SKK Migas Tender Monitor
FROM python:3.11-slim

# Set environment to avoid interactive prompts during apt install
ENV DEBIAN_FRONTEND=noninteractive

# Install ALL system dependencies needed by Playwright/Chromium in one layer
RUN apt-get update && apt-get install -y \
    wget curl gnupg ca-certificates \
    libglib2.0-0 libnss3 libnspr4 libdbus-1-3 \
    libatk1.0-0 libatk-bridge2.0-0 libcups2 \
    libdrm2 libxkbcommon0 libxcomposite1 libxdamage1 \
    libxfixes3 libxrandr2 libgbm1 libasound2 \
    libx11-6 libx11-xcb1 libxcb1 libxext6 \
    libxfont2 libxrender1 libxtst6 libxi6 \
    fonts-liberation fonts-noto-color-emoji \
    xdg-utils \
    python3-distutils \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

RUN playwright install chromium

COPY . .

RUN mkdir -p data logs

ENV TELEGRAM_BOT_TOKEN=""
ENV TELEGRAM_CHAT_ID=""
ENV POLL_INTERVAL_MINUTES="5"
ENV LOG_LEVEL="INFO"
ENV PYTHONUNBUFFERED=1

CMD ["python", "main.py"]
