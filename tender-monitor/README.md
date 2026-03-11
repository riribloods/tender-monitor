# 🛢️ SKK Migas CIVD Tender Monitor

An automated tender monitoring system for the **SKK Migas CIVD portal**
(`civdmigas.skkmigas.go.id`). Sends **Telegram alerts** whenever a new
tender matches your keyword list.

---

## Features

| Feature | Details |
|---|---|
| **Smart scraping** | Playwright intercepts AJAX/API calls; falls back to DOM parsing |
| **Keyword detection** | Configurable list in `keywords.txt` – edit without restarting |
| **Telegram alerts** | Formatted HTML messages with title, company, closing date & link |
| **Duplicate protection** | SQLite DB tracks every seen tender and every sent alert |
| **Scheduler** | Configurable polling interval (default: 5 minutes) |
| **CSV export** | All tenders exported to `data/tenders_export.csv` after every scan |
| **Terminal dashboard** | Coloured summary printed after each scan |
| **Retry logic** | Configurable retries + delays for network failures |
| **Env-var config** | All secrets loadable from environment variables |

---

## Project Structure

```
tender-monitor/
├── config.py          # All settings (URLs, timeouts, paths)
├── keywords.txt       # One keyword per line – edit freely
├── keywords.py        # Keyword loader & matcher
├── scraper.py         # Playwright + fallback DOM scraper
├── notifier.py        # Telegram notification sender
├── storage.py         # SQLite persistence + CSV export
├── main.py            # Orchestrator, scheduler, CLI
├── requirements.txt
├── README.md
├── data/              # Created automatically
│   ├── tenders.db     # SQLite database
│   └── tenders_export.csv
└── logs/
    └── monitor.log    # Rotating log file
```

---

## Quick Start

### 1 – Clone / download the project

```bash
git clone <your-repo>
cd tender-monitor
```

### 2 – Create a virtual environment (recommended)

```bash
python3 -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
```

### 3 – Install dependencies

```bash
pip install -r requirements.txt
playwright install chromium
```

### 4 – Create a Telegram Bot

1. Open Telegram and start a chat with **@BotFather**
2. Send `/newbot` and follow the prompts → copy the **token**
3. Send a message to your new bot, then visit:
   `https://api.telegram.org/bot<TOKEN>/getUpdates`
   → find your **chat_id** in the JSON response

### 5 – Configure credentials

**Option A – Environment variables (recommended for production)**

```bash
export TELEGRAM_BOT_TOKEN="123456789:ABCdef..."
export TELEGRAM_CHAT_ID="987654321"
```

**Option B – Edit `config.py` directly (simple local use)**

```python
TELEGRAM_BOT_TOKEN = "123456789:ABCdef..."
TELEGRAM_CHAT_ID   = "987654321"
```

### 6 – Customise keywords

Edit `keywords.txt` — one keyword per line, `#` for comments:

```
inspection
subsea
ROV
# add your own below
umbilical
mooring
```

### 7 – Run

```bash
# Start the continuous monitor (scans every 5 minutes)
python main.py

# Single scan then exit
python main.py --once

# Send a test Telegram notification
python main.py --test-notif

# Export current database to CSV
python main.py --export

# Print database statistics
python main.py --stats
```

---

## Configuration Reference

All settings live in `config.py` and can be overridden with environment variables:

| Env variable | Default | Description |
|---|---|---|
| `TELEGRAM_BOT_TOKEN` | _(required)_ | Telegram bot token from BotFather |
| `TELEGRAM_CHAT_ID` | _(required)_ | Your Telegram chat/group ID |
| `POLL_INTERVAL_MINUTES` | `5` | How often to scan (minutes) |
| `PAGE_LOAD_TIMEOUT` | `30000` | Browser page load timeout (ms) |
| `REQUEST_TIMEOUT` | `30` | HTTP request timeout (seconds) |
| `MAX_RETRIES` | `3` | Scrape retry attempts |
| `LOG_LEVEL` | `INFO` | Logging level (DEBUG/INFO/WARNING) |

---

## Telegram Alert Format

```
🚨 SKK MIGAS TENDER ALERT
━━━━━━━━━━━━━━━━━━━━━━
📋 Title:        Inspection of Subsea Pipeline – Block XYZ
🏢 Company:      PT Contractor Indonesia
📅 Published:    2024-05-01
⏰ Closing Date: 2024-05-20
🔍 Keyword Match: inspection, subsea, pipeline
🔗 View Tender
━━━━━━━━━━━━━━━━━━━━━━
```

---

## Deploy on a VPS (Ubuntu / Debian)

### Install system dependencies

```bash
sudo apt update && sudo apt install -y python3 python3-pip python3-venv \
    git chromium-browser
```

### Set up the app

```bash
cd /opt
git clone <your-repo> tender-monitor
cd tender-monitor
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
playwright install chromium --with-deps
```

### Create a systemd service

```bash
sudo nano /etc/systemd/system/tender-monitor.service
```

Paste:

```ini
[Unit]
Description=SKK Migas Tender Monitor
After=network.target

[Service]
Type=simple
User=ubuntu
WorkingDirectory=/opt/tender-monitor
ExecStart=/opt/tender-monitor/venv/bin/python main.py
Restart=always
RestartSec=60
Environment=TELEGRAM_BOT_TOKEN=your_token_here
Environment=TELEGRAM_CHAT_ID=your_chat_id_here

[Install]
WantedBy=multi-user.target
```

Enable and start:

```bash
sudo systemctl daemon-reload
sudo systemctl enable tender-monitor
sudo systemctl start tender-monitor
sudo systemctl status tender-monitor

# Follow logs
journalctl -u tender-monitor -f
```

### Run with Docker (alternative)

```bash
docker build -t tender-monitor .
docker run -d \
  -e TELEGRAM_BOT_TOKEN=your_token \
  -e TELEGRAM_CHAT_ID=your_chat_id \
  -v $(pwd)/data:/app/data \
  -v $(pwd)/logs:/app/logs \
  --name tender-monitor \
  --restart unless-stopped \
  tender-monitor
```

---

## Troubleshooting

| Symptom | Fix |
|---|---|
| `playwright._impl._errors.Error: Executable doesn't exist` | Run `playwright install chromium` |
| No tenders found | Enable `LOG_LEVEL=DEBUG` and inspect the scraped HTML |
| Telegram alerts not sending | Run `python main.py --test-notif` to diagnose |
| Duplicate alerts | Check `data/tenders.db` – alerts table |
| High CPU / memory | Increase `POLL_INTERVAL_MINUTES` |

---

## Notes on the Target Website

The CIVD portal (`civdmigas.skkmigas.go.id`) loads tender data via
JavaScript (React/Vue SPA with backend API calls). The scraper:

1. **First** tries known API endpoint patterns directly (fast, no browser)
2. **Then** launches a headless Chromium browser and intercepts all JSON
   responses the page's JavaScript makes to its backend
3. **Finally** falls back to parsing the rendered DOM if no structured
   data was captured

If the website changes its API, enable `LOG_LEVEL=DEBUG` to inspect
the intercepted network requests and update `API_ENDPOINTS` in `config.py`.

---

## License

MIT – free to use and modify.
