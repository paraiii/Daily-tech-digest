# 🛰️ Daily Tech News Briefing (AI-Powered)

![Python](https://img.shields.io/badge/Python-3.10+-blue.svg)
![Gemini](https://img.shields.io/badge/AI-Gemini%202.5-orange)
![License](https://img.shields.io/badge/License-MIT-green)
![Status](https://img.shields.io/badge/Status-Active-brightgreen)

## 📖 Introduction

Serverless (GitHub Actions) Python script that delivers a daily tech briefing: fetch mainstream RSS, ask Gemini 2.5 Flash to summarize by themes (AI / semis / policy / consumer / funding), add sentiment, and ship a styled HTML email (bilingual-ready: English + Simplified Chinese).

## 🏗️ Workflow

1. **Fetch**: mainstream tech RSS feeds (The Verge, Wired, TechCrunch, Ars Technica, Medium Tech, MIT Tech Review, HN, 9to5Mac, etc.).
2. **AI analysis**: Gemini 2.5 Flash produces sentiment, themed sections, and top picks with colored tags.
3. **Delivery**: build styled HTML and send via SMTP; also saves a local preview.

## ✨ Features

- **Zero cost**: runs on free tiers (Actions + Gemini).
- **Simple config**: tweak `config.json` + env vars.
- **Tech-focused layout**: themed sections, sentiment, multi-tag badges.
- **Preview-friendly**: saves `last_email.html`; length clamps to avoid clipping.
- **Bilingual toggle**: set `ZH_ONLY=1` to send Chinese-only email; default sends English-only (Chinese section hidden).
- **Mobile-friendly logo**: 48×48 header icon by default (URL or inline base64 with size guard).
- **Plain fallback trimmed**: when AI is skipped (plain HTML), only the latest 10 stories are included.

## 🧭 Architecture

GitHub Actions or local → fetch RSS → Gemini analysis → HTML → SMTP email.

## 🚀 Quick Start

```bash
git clone https://github.com/Sirius77-AI-cloud/Daily-News-Briefing-OpenSource.git
cd Daily-News-Briefing-OpenSource
python3 -m pip install -r requirements.txt
python3 main_opensource.py
```

### config.json

```json
{
  "rss_sources": {
    "The Verge": "https://www.theverge.com/rss/index.xml",
    "Wired": "https://www.wired.com/feed/rss",
    "TechCrunch": "https://techcrunch.com/feed/",
    "Ars Technica": "https://feeds.arstechnica.com/arstechnica/index",
    "Medium Technology": "https://medium.com/feed/tag/technology",
    "MIT Technology Review": "https://www.technologyreview.com/feed/",
    "ycombinator": "https://news.ycombinator.com/rss",
    "9to5Mac": "https://9to5mac.com/feed/",
    "MIT Tech Review": "https://www.technologyreview.com/feed/"
  },
  "receivers": ["your_email@example.com"]
}
```

Feel free to add/remove feeds and receivers.

### Environment Variables / Secrets

| Name                                      | Description                                       |
| ----------------------------------------- | ------------------------------------------------- |
| `GEMINI_API_KEY`                          | Google AI Studio key (required)                   |
| `SENDER_EMAIL`                            | Sender email                                      |
| `SENDER_PASSWORD`                         | SMTP auth/app password                            |
| `SMTP_SERVER`                             | Optional SMTP server, default `smtp.163.com`      |
| `SMTP_PORT`                               | SMTP port, default 465                            |
| `RECEIVER_EMAIL`                          | Extra receivers (comma separated)                 |
| `HEADER_IMAGE_URL`                        | Header icon URL (default GitHub raw)              |
| `HEADER_IMAGE_PATH`                       | Local icon path fallback                          |
| `ZH_ONLY`                                 | Set `1` to send Chinese-only email body + subject |
| `SAVE_EMAIL_HTML`                         | Save preview flag, default `1`                    |
| `EMAIL_HTML_PATH`                         | Preview file name, default `last_email.html`      |
| `MAX_ANALYSIS_CHARS` / `MAX_REASON_CHARS` | Clamp body length to avoid clipping               |
| `SKIP_AI`                                 | Set `1` to skip Gemini analysis                   |
| `SENDER_DISPLAY`                          | Optional sender display name                      |
| `EMAIL_LOGO_SIZE`                         | Override logo size (px), default 48               |

#### .env template (optional local runs)

Create a `.env` file alongside the project (not checked into git) if you prefer local env loading via `python-dotenv`:

```
GEMINI_API_KEY=your_key_here
SENDER_EMAIL=your_email@example.co
SENDER_PASSWORD=app_password_or_token
SMTP_SERVER=smtp.gmail.com
SMTP_PORT=465
RECEIVER_EMAIL=your_email@example.co
HEADER_IMAGE_URL=https://your.cdn/header.png
ZH_ONLY=0
SENDER_DISPLAY=Daily Briefing
EMAIL_LOGO_SIZE=48

```

### Run

- **Local**: ensure environment variables are set, then run `python3 main_opensource.py`.
- **GitHub Actions**: add the secrets under `Settings -> Secrets and variables -> Actions`; the workflow runs on cron.

## ⚙️ FAQ

- 535 auth error? Use an app password and set `SMTP_SERVER` / `PORT` correctly.
- Gmail shows “View entire message”? Reduce body length, use a small/external icon, lower `MAX_ANALYSIS_CHARS`.
- Preview only? Leave receivers empty; preview is still generated.

## 🤝 Contributing

PRs and ideas are welcome (prompts, feeds, styling).

## 📄 License

MIT License — free to use/modify/distribute with attribution.
