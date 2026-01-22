# 🛰️ Daily Tech News Briefing (AI-Powered)

![Python](https://img.shields.io/badge/Python-3.10+-blue.svg)
![Gemini](https://img.shields.io/badge/AI-Gemini%202.5-orange)
![License](https://img.shields.io/badge/License-MIT-green)
![Status](https://img.shields.io/badge/Status-Active-brightgreen)

## 📖 项目简介 (Introduction)

本项目是一个运行在 **GitHub Actions** 上的无服务器（Serverless）自动化脚本，面向科技从业者、产品/研发团队及爱好者，提供**零成本、高质量**的每日科技资讯早报。  
Serverless (GitHub Actions) Python script that delivers a daily tech briefing: fetch mainstream RSS, ask Gemini 2.5 Flash to summarize by themes (AI / semis / policy / consumer / funding), add sentiment, and ship a styled HTML email.

## 🏗️ 核心流程 (Workflow)

1. **数据摄取**：抓取全球主流科技媒体 RSS（The Verge / Wired / TechCrunch / Ars Technica / Medium Tech / MIT Tech Review / Hacker News / 9to5Mac 等）。  
   **Fetch**: mainstream tech RSS feeds (The Verge, Wired, TechCrunch, Ars Technica, Medium Tech, MIT Tech Review, HN, 9to5Mac, etc.).
2. **AI 分析**：Gemini 2.5 Flash 生成情绪指数、按主题分区概要与 Top Picks（多标签彩色徽章）。  
   **AI analysis**: Gemini 2.5 Flash produces sentiment, themed sections, and top picks with colored tags.
3. **智能分发**：生成 HTML 邮件（可选小图标、预览文件），通过 SMTP 自动发送。  
   **Delivery**: build styled HTML and send via SMTP; also saves a local preview.

## ✨ 主要特性 (Features)

- **0 成本运行**：GitHub Actions 免费额度 + Gemini 免费 API。  
  **Zero cost**: runs on free tiers (Actions + Gemini).
- **极简配置**：仅需编辑 `config.json` 和环境变量。  
  **Simple config**: tweak `config.json` + env vars.
- **科技主题化**：主题分区概要、情绪指数、多标签彩色徽章。  
  **Tech-focused layout**: themed sections, sentiment, multi-tag badges.
- **预览友好**：自动生成 `last_email.html`，可调节长度以避免 Gmail 折叠。  
  **Preview-friendly**: saves `last_email.html`; length clamps to avoid clipping.

## 📸 运行效果 (Demo)

<img width="662" height="67" alt="image" src="https://github.com/user-attachments/assets/663526f6-2e12-4a82-9352-8eacdbc2f894" />
<img width="1499" height="754" alt="image" src="https://github.com/user-attachments/assets/36f2f479-175b-4c57-9c21-0ec6ee798745" />
<img width="1493" height="690" alt="image" src="https://github.com/user-attachments/assets/39eae606-1f3d-482f-81cf-eca9edee9435" />

## 🧭 架构 (Architecture)

GitHub Actions / 本地 → RSS 抓取 → Gemini 分析 → HTML 生成 → SMTP 邮件。  
GitHub Actions or local → fetch RSS → Gemini analysis → HTML → SMTP email.

## 🚀 快速开始 (Quick Start)

```bash
git clone https://github.com/Sirius77-AI-cloud/Daily-News-Briefing-OpenSource.git
cd Daily-News-Briefing-OpenSource
python3 -m pip install -r requirements.txt
python3 main_opensource.py
```

### 配置文件 (config.json)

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

可自行增删 RSS 源与收件人。  
Feel free to add/remove feeds and receivers.

### 环境变量 / Secrets

| 名称                                      | 描述 (中文)                            | Description (EN)                  |
| ----------------------------------------- | -------------------------------------- | --------------------------------- |
| `GEMINI_API_KEY`                          | Google AI Studio Key（必填）           | Required                          |
| `SENDER_EMAIL`                            | 发件邮箱                               | Sender email                      |
| `SENDER_PASSWORD`                         | SMTP 授权码/应用专用密码               | SMTP auth/app password            |
| `SMTP_SERVER`                             | 可选 SMTP 服务器，默认 `smtp.163.com`  | Optional, e.g. `smtp.gmail.com`   |
| `SMTP_PORT`                               | SMTP 端口，默认 465                    | Port, default 465                 |
| `RECEIVER_EMAIL`                          | 额外收件人（逗号分隔）                 | Extra receivers (comma separated) |
| `HEADER_IMAGE_URL`                        | 头图外链，默认 GitHub raw 图标         | Header icon URL (default GitHub raw) |
| `HEADER_IMAGE_PATH`                       | 本地图标路径（无 URL 时备用）          | Local icon path fallback          |
| `SAVE_EMAIL_HTML`                         | 是否保存预览，默认 `1`                 | Save preview flag                 |
| `EMAIL_HTML_PATH`                         | 预览文件名，默认 `last_email.html`     | Preview file name                 |
| `MAX_ANALYSIS_CHARS` / `MAX_REASON_CHARS` | 限制正文长度避免折叠                   | Clamp body to avoid clipping      |
| `SKIP_AI`                                 | 设为 `1` 可跳过 Gemini，直接发送列表   | Set `1` to skip AI analysis       |

### 运行 (Run)

- **本地 / Local**：确保环境变量就绪后运行 `python3 main_opensource.py`。
- **GitHub Actions**：在仓库 `Settings -> Secrets and variables -> Actions` 添加上述 Secrets，工作流会按 cron 自动运行。

## ⚙️ 常见问题 (FAQ)

- 邮件 535 认证失败？请用授权码/应用专用密码，并正确设置 `SMTP_SERVER`/`PORT`。  
  535 auth error? Use app password and proper SMTP server/port.
- Gmail 折叠 “View entire message”？减小正文长度，使用小尺寸或外链图标，调低 `MAX_ANALYSIS_CHARS`。  
  Gmail clipping? Keep body small, use tiny/external icon, lower length limits.
- 预览但不发信？收件人留空即可，仍会生成 `last_email.html`。  
  Want preview only? Leave receivers empty; preview still generated.

## 🤝 贡献 (Contributing)

欢迎提交 Issue / PR，分享更好的 Prompt、RSS 源或样式优化。  
PRs and ideas are welcome (prompts, feeds, styling).

## 📄 许可证 (License)

MIT License — 免费使用、修改、分发，请保留版权声明。  
MIT License — free to use/modify/distribute with attribution.
