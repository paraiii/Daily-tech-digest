import os
import base64
from dotenv import load_dotenv
import feedparser
import smtplib
import json
import re
import time
import google.generativeai as genai
from email.mime.text import MIMEText
from email.header import Header
from datetime import datetime, timedelta

# Load local .env if present
load_dotenv()

# ================= 🔴 Config (Community Edition) =================

# 1. API & mail creds (prefer env vars)
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
SENDER_EMAIL = os.environ.get("SENDER_EMAIL", "")
SENDER_PASSWORD = os.environ.get("SENDER_PASSWORD", "")
SENDER_DISPLAY = os.environ.get("SENDER_DISPLAY", "Daily Tech Briefing")

# 2. Optional hidden receivers (from secrets to avoid config.json exposure)
ENV_RECEIVER = os.environ.get("RECEIVER_EMAIL", "") 

# 3. SMTP settings (env overrides, default 163; fall back on empty/invalid)
_env_smtp = os.environ.get("SMTP_SERVER", "").strip()
# Avoid leading '.' or empty string that could break SSL
_env_smtp = _env_smtp.lstrip(".")
SMTP_SERVER = _env_smtp or "smtp.163.com"
port_str = os.environ.get("SMTP_PORT", "").strip()
SMTP_PORT = int(port_str) if port_str.isdigit() else 465

# 4. Feature flags
SKIP_AI = os.environ.get("SKIP_AI", "0") == "1"  # set to 1 to skip AI analysis
AI_QUOTA_EXCEEDED = False  # runtime flag to fall back when quota errors are detected

# 5. Language preference
ZH_ONLY = os.environ.get("ZH_ONLY", "0") == "1"  # set to 1 to send Chinese-only content

# 5. Environment flag
if not os.environ.get("GITHUB_ACTIONS"):
    print("🏠 Local run mode")
else:
    print("☁️ Cloud (GitHub Actions) mode")

# ================= 🛠️ Init logic =================

# Init Gemini client
if not GEMINI_API_KEY:
    print("❌ Error: GEMINI_API_KEY not found in environment")
    exit(1)

genai.configure(api_key=GEMINI_API_KEY)
model = genai.GenerativeModel('gemini-2.5-flash')

def load_config():
    """Load config.json"""
    config_path = 'config.json'
    if not os.path.exists(config_path):
        print(f"❌ Error: config file {config_path} not found")
        return None
        
    try:
        with open(config_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception as e:
        print(f"❌ Failed to read config.json: {e}")
        return None

# ================= 🧠 Core logic =================

class NewsDatabase:
    """In-memory news DB for this run"""
    def __init__(self):
        self.items = {} 
        self.current_id = 1

    def add(self, source_name, entry):
        title = entry.title.strip()
        link = entry.link
        summary = getattr(entry, 'summary', '')[:250]
        
        self.items[self.current_id] = {
            "id": self.current_id,
            "source": source_name,
            "title": title,
            "link": link,
            "summary": summary
        }
        self.current_id += 1
        return self.current_id - 1

    def generate_prompt_text(self):
        text_block = ""
        for idx, item in self.items.items():
            text_block += f"[ID: {idx}] Title: {item['title']} | Source: {item['source']} | Context: {item['summary']}\n"
        return text_block

    def get_link_by_id(self, idx):
        if idx in self.items: return self.items[idx]['link']
        return "#"

db = NewsDatabase()

def fetch_all_rss(sources_dict):
    """Fetch RSS feeds"""
    print("📡 Scanning RSS sources...")
    total_fetched = 0
    MAX_ITEMS_PER_SOURCE = 10 
    
    for category, url in sources_dict.items():
        try:
            feed = feedparser.parse(url)
            if not feed.entries:
                print(f"   ⚠️ [{category}] empty or failed to connect")
                continue
                
            entries = feed.entries[:MAX_ITEMS_PER_SOURCE]
            print(f"   -> [{category}] +{len(entries)}")
            for entry in entries:
                db.add(category, entry)
                total_fetched += 1
        except Exception as e:
            print(f"   ❌ {category} failed: {e}")
            
    print(f"📦 Stored {total_fetched} news items.")
    return total_fetched

def analyze_market_trends():
    """AI analysis module (tech news)"""
    news_text_block = db.generate_prompt_text()
    if not news_text_block: return None

    print("\n🧠 Running AI analysis (macro + sentiment)...")

    prompt = f"""
    You are a senior Technology News Analyst who writes in both English and Simplified Chinese.
    
    # RAW NEWS:
    \"\"\"
    {news_text_block}
    \"\"\"

    # TASKS:
    **Task 1: Tech Sentiment Scoring**
    - Score from -10 (very pessimistic) to +10 (very optimistic) about the global tech industry outlook.
    - Provide two concise one-sentence rationales: one in English, one in Simplified Chinese.
    
    **Task 2: Macro Analysis (Bilingual)**
    - Produce two parallel HTML-ready summaries (use `<p>` etc.):
        - ~300 words in English covering 5 themes (AI, semiconductors, consumer, regulation, funding, etc.) with `[1]` style citations.
        - ~250-300 words in Simplified Chinese covering the same stories and citations.
    - STRICT CITATION FORMAT: You MUST use `[1]`, `[2]` numeric style only.
    
    **Task 3: Top 5 Picks**
    - Select 5 critical stories with `id`, `reason` (English), and `tag` (e.g., "AI", "Semis", "Policy", "Startup", "Consumer").

    # OUTPUT JSON (no code fences):
    {{
        "sentiment_score": 5.5,
        "sentiment_label": "Modestly Optimistic",
        "sentiment_label_zh": "略偏乐观",
        "sentiment_reason_en": "...",
        "sentiment_reason_zh": "...",
        "analysis_html_en": "...",
        "analysis_html_zh": "...",
        "top_picks": [ {{ "id": 1, "reason": "...", "tag": "AI" }} ]
    }}
    """
    
    try:
        response = model.generate_content(prompt)
        cleaned_text = re.sub(r"```json|```", "", response.text).strip()
        return json.loads(cleaned_text)
    except Exception as e:
        print(f"❌ AI analysis failed: {e}")
        global AI_QUOTA_EXCEEDED
        if "quota" in str(e).lower():
            AI_QUOTA_EXCEEDED = True
        return None

def process_citations(text):
    """Transform numeric citations into links"""
    def replace_match(match):
        idx = int(match.group(1))
        link = db.get_link_by_id(idx)
        return f' <a href="{link}" style="color:#0056b3; text-decoration:none; font-weight:bold;">[{idx}]</a>'
    
    return re.sub(r'\[(?:ID\s*:?\s*)?(\d+)\]', replace_match, text, flags=re.IGNORECASE)

def build_header_img_tag():
    """Return the header image <img> tag; prefer local base64, else use provided URL/raw fallback."""
    header_img_tag = ""
    # Prefer env override; fallback to repo raw URL with ?raw=1 to guarantee binary response
    default_header_url = "https://github.com/paraiii/daily-tech-digest/blob/main/headerImage.PNG?raw=1"
    header_img_url = os.environ.get("HEADER_IMAGE_URL", "").strip() or default_header_url
    header_img_path = os.environ.get("HEADER_IMAGE_PATH", "headerImage.PNG")

    # Embed local file only if reasonably small to avoid oversized emails
    if os.path.exists(header_img_path):
        try:
            file_size = os.path.getsize(header_img_path)
            INLINE_LIMIT = 500_000  # ~0.5 MB
            if file_size <= INLINE_LIMIT:
                with open(header_img_path, "rb") as img_f:
                    b64 = base64.b64encode(img_f.read()).decode("ascii")
                return f'<img src="data:image/png;base64,{b64}" alt="logo" style="width:80px;height:80px;vertical-align:middle;">'
            else:
                print(f"ℹ️ Header image too large to inline ({file_size/1024:.1f} KB); using URL instead.")
        except Exception as e:
            print(f"⚠️ Failed to load header image: {e}")

    # Otherwise use URL
    return f'<img src="{header_img_url}" alt="logo" style="width:80px;height:80px;vertical-align:middle;">'

def generate_plain_html():
    """Simple HTML when AI is skipped"""
    header_img_tag = build_header_img_tag()
    rows = ""
    MAX_PLAIN_ITEMS = 10
    for idx, item in list(db.items.items())[:MAX_PLAIN_ITEMS]:
        rows += f"""
        <tr>
            <td style="padding:8px 6px;font-size:14px;">[{idx}] {item['title']}</td>
            <td style="padding:8px 6px;font-size:12px;color:#666;">{item['source']}</td>
            <td style="padding:8px 6px;"><a href="{item['link']}" style="color:#0d6efd;">Link</a></td>
        </tr>
        """
    today = (datetime.now() + timedelta(hours=8)).strftime("%Y-%m-%d")
    header_text = "每日科技简报（无AI摘要）" if ZH_ONLY else "Daily Tech Briefing (No AI summary)"
    html = f"""
    <html>
    <head><style>body{{font-family:'Segoe UI',sans-serif;max-width:700px;margin:0 auto;padding:20px;background:#f4f6f9;color:#333;}}</style></head>
    <body>
        <div style="margin-bottom:16px;font-weight:600;font-size:16px;">{header_text} - {today}</div>
        <div style="display:flex;align-items:center;gap:8px;margin-bottom:12px;font-weight:600;font-size:16px;">
            {header_img_tag}
            <span>{"每日科技简报" if ZH_ONLY else "Daily Tech Briefing"}</span>
        </div>
        <table style="width:100%;border-collapse:collapse;background:#fff;border:1px solid #eee;">
            <thead><tr style="background:#f8f9fa;font-size:13px;color:#555;">
                <th style="text-align:left;padding:8px 6px;">{"标题" if ZH_ONLY else "Title"}</th>
                <th style="text-align:left;padding:8px 6px;">{"来源" if ZH_ONLY else "Source"}</th>
                <th style="text-align:left;padding:8px 6px;">{"链接" if ZH_ONLY else "Link"}</th>
            </tr></thead>
            <tbody>{rows}</tbody>
        </table>
        <div style="text-align:center;font-size:12px;color:#aaa;margin-top:24px;">{"由于额度限制未调用AI" if ZH_ONLY else "Sent without AI due to quota limits."}</div>
    </body>
    </html>
    """
    return html

def get_sentiment_color(score):
    try:
        s = float(score)
        if s >= 6: return "#28a745"
        if s >= 2: return "#5cdb5c"
        if s <= -6: return "#dc3545"
        if s <= -2: return "#ff6b6b"
        return "#6c757d"
    except: return "#6c757d"

def generate_email_html(ai_result):
    """Render bilingual HTML; env ZH_ONLY decides which section is shown."""
    score = ai_result.get("sentiment_score", 0)
    label_en = ai_result.get("sentiment_label", "Neutral")
    label_zh = ai_result.get("sentiment_label_zh", "中性")
    reason_en = ai_result.get("sentiment_reason_en", ai_result.get("sentiment_reason", "No data"))
    reason_zh = ai_result.get("sentiment_reason_zh", "暂无说明")
    color = get_sentiment_color(score)
    
    def clamp_text(txt: str, max_chars: int) -> str:
        if not txt: return ""
        return txt if len(txt) <= max_chars else txt[: max_chars - 3] + "..."

    max_analysis_chars = int(os.environ.get("MAX_ANALYSIS_CHARS", 1400))
    max_reason_chars = int(os.environ.get("MAX_REASON_CHARS", 200))

    raw_analysis_en = ai_result.get("analysis_html_en", ai_result.get("analysis_html", "")).replace("\n", "<br>")
    raw_analysis_en = clamp_text(raw_analysis_en, max_analysis_chars)
    final_analysis_en = process_citations(raw_analysis_en)

    raw_analysis_zh = ai_result.get("analysis_html_zh", "").replace("\n", "<br>")
    raw_analysis_zh = clamp_text(raw_analysis_zh, max_analysis_chars)
    final_analysis_zh = process_citations(raw_analysis_zh)
    
    def get_tag_color(tag: str) -> str:
        t = (tag or "").lower().strip()
        if "ai" in t or "ml" in t: return "#7c3aed"          # purple
        if "semi" in t or "chip" in t: return "#0ea5e9"      # blue
        if "policy" in t or "regu" in t: return "#f97316"    # orange
        if "startup" in t or "vc" in t or "fund" in t: return "#22c55e"   # green
        if "consumer" in t or "device" in t or "gadget" in t: return "#e11d48"  # pink/red
        if "cloud" in t or "infra" in t: return "#0f766e"    # teal
        if "security" in t or "cyber" in t: return "#facc15" # yellow
        if "data" in t or "analytics" in t: return "#0284c7" # cyan
        return "#6b7280"  # gray default

    def normalize_tags(tag_field):
        if not tag_field: return ["Tech"]
        if isinstance(tag_field, list): raw = tag_field
        else:
            raw = re.split(r"[;,/|]", str(tag_field))
        cleaned = [t.strip() for t in raw if t.strip()]
        return cleaned or ["Tech"]

    def render_tag_spans(tag_field):
        spans = []
        for t in normalize_tags(tag_field):
            color = get_tag_color(t)
            spans.append(f'<span style="background:{color}; color:#fff; padding:2px 6px; border-radius:4px; font-size:10px; margin-right:4px; display:inline-block;">{t}</span>')
        return "".join(spans)

    header_img_tag = ""
    default_header_url = "https://github.com/paraiii/daily-tech-digest/blob/main/headerImage.PNG?raw=1"
    header_img_url = os.environ.get("HEADER_IMAGE_URL", default_header_url)
    header_img_path = os.environ.get("HEADER_IMAGE_PATH", "headerImage.PNG")

    if header_img_url:
        header_img_tag = f'<img src="{header_img_url}" alt="logo" style="width:48px;height:48px;vertical-align:middle;">'
    elif os.path.exists(header_img_path):
        try:
            with open(header_img_path, "rb") as img_f:
                b64 = base64.b64encode(img_f.read()).decode("ascii")
            header_img_tag = f'<img src="data:image/png;base64,{b64}" alt="logo" style="width:48px;height:48px;vertical-align:middle;">'
        except Exception as e:
            print(f"⚠️ Failed to load header image: {e}")

    picks_html = ""
    for pick in ai_result.get('top_picks', []):
        pid = pick['id']
        tag = pick.get('tag', 'Neutral')
        pick_reason = clamp_text(pick.get('reason', ''), max_reason_chars)
        
        if pid in db.items:
            item = db.items[pid]
            picks_html += f"""
            <div class="pick-card" style="background:#fff; padding:15px; margin-bottom:12px; border-radius:8px; border:1px solid #eee;">
                <div class="pick-header">
                    {render_tag_spans(tag)}
                    <a href="{item['link']}" style="text-decoration:none; color:#000; font-weight:bold;">{item['title']}</a>
                </div>
                <div style="margin-top:8px; font-size:13px; color:#666;">
                    <span style="background:#eee; padding:2px 5px;">{item['source']}</span> 💡 {pick_reason}
                </div>
            </div>
            """

    today = (datetime.now() + timedelta(hours=8)).strftime("%Y-%m-%d")

    show_en = not ZH_ONLY
    show_zh = True if ZH_ONLY else False

    en_block = (
        f"""
        <div class="col" style="flex:1; min-width:280px; padding:12px;">
            <h3 style="margin-bottom:10px;">🤖 Global Tech Overview</h3>
            <div style="background:#fff; padding:18px; border-radius:8px; line-height:1.7;">{final_analysis_en}</div>
        </div>
    """
        if show_en
        else ""
    )

    zh_block = (
        f"""
        <div class="col" style="flex:1; min-width:280px; padding:12px;">
            <h3 style="margin-bottom:10px;">🤖 全球科技概览</h3>
            <div style="background:#fff; padding:18px; border-radius:8px; line-height:1.7;">{final_analysis_zh}</div>
        </div>
    """
        if show_zh
        else ""
    )

    layout_style = "display:flex; gap:16px; flex-wrap:wrap;" if (show_en and show_zh) else ""

    sentiment_label_row = f"{label_en} / {label_zh}" if show_zh else label_en
    sentiment_reason_rows = (
        f'<div style="font-style:italic; color:#777; margin-top:10px;">\"{reason_en}\"</div>'
        + f'<div style="font-style:italic; color:#777; margin-top:6px;">「{reason_zh}」</div>'
        if show_zh
        else f'<div style="font-style:italic; color:#777; margin-top:10px;">\"{reason_en}\"</div>'
    )

    picks_heading = "🔥 Top Picks / 重点新闻" if show_zh else "🔥 Top Picks"

    html = f"""
    <html>
    <head><style>body{{font-family:'Segoe UI',sans-serif;max-width:800px;margin:0 auto;padding:20px;background:#f4f6f9;color:#333;}}</style></head>
    <body>
        <div style="display:flex;align-items:center;gap:8px;margin-bottom:12px;font-weight:600;font-size:16px;">
            {header_img_tag}
            <span>{"每日科技简报" if ZH_ONLY else "Daily Tech Briefing"}</span>
        </div>
        <div style="background:#fff; padding:10px; border-radius:12px; text-align:center; border-top:5px solid {color}; margin-bottom:25px;">
            <div style="font-size:12px; color:#999;">TECH SENTIMENT INDEX / 科技情绪指数</div>
            <div style="font-size:48px; font-weight:bold; color:{color};">{score}</div>
            <div style="font-size:18px; font-weight:600;">{sentiment_label_row}</div>
            {sentiment_reason_rows}
        </div>
        <div style="{layout_style}">
            {en_block}
            {zh_block}
        </div>
        <h3 style="margin-top:20px;">{picks_heading}</h3>
        {picks_html}
        <div style="text-align:center; font-size:12px; color:#aaa; margin-top:40px;">{today} • Community Edition</div>
    </body></html>
    """
    return html

def save_preview_html(html: str, path: str = "last_email.html"):
    """Save generated email HTML locally for preview"""
    try:
        with open(path, "w", encoding="utf-8") as f:
            f.write(html)
        print(f"💾 Email preview saved to: {path}")
    except Exception as e:
        print(f"⚠️ Failed to save preview file: {e}")

def send_email_to_list(html_body, receivers):
    """Send email to all receivers"""
    if not receivers: 
        print("📭 Receiver list is empty; skip sending.")
        return

    if not SMTP_SERVER:
        print("❌ SMTP_SERVER not set; cannot send email.")
        return
    if not SENDER_EMAIL or not SENDER_PASSWORD:
        print("❌ Sender email or password not set; cannot send email.")
        return

    beijing_time = datetime.now() + timedelta(hours=8)
    date_str = beijing_time.strftime("%m-%d")
    subject = f"每日科技简报 ({date_str})" if ZH_ONLY else f"Daily Tech Briefing ({date_str})"


    try:
        print("🔌 Connecting to SMTP server...")
        server = smtplib.SMTP_SSL(SMTP_SERVER, SMTP_PORT, timeout=30)
        server.ehlo()
        server.login(SENDER_EMAIL, SENDER_PASSWORD)
        
        for r in receivers:
            print(f"   -> Sending to: {r} ...")
            msg = MIMEText(html_body, 'html', 'utf-8')
            msg['Subject'] = Header(subject, 'utf-8')
            msg['From'] = Header(f"{SENDER_DISPLAY} <{SENDER_EMAIL}>", 'utf-8')
            msg['To'] = r
            server.sendmail(SENDER_EMAIL, r, msg.as_string())
            time.sleep(2)
            
        server.quit()
        print("✅ All messages sent.")
    except Exception as e:
        print(f"❌ Failed to send email: {e}")

# ================= 🚀 Main entry =================

if __name__ == "__main__":
    # 1. Load local config (JSON)
    config = load_config()
    if not config: exit(1)

    rss_sources = config.get('rss_sources', {})
    
    # 2. Merge receivers from JSON and environment
    receivers = config.get('receivers', [])
    
    # If RECEIVER_EMAIL is set via env (GitHub Secrets friendly)
    if ENV_RECEIVER:
        secret_receivers = [r.strip() for r in ENV_RECEIVER.split(',') if r.strip()]
        receivers.extend(secret_receivers)
        print(f"🔒 Loaded {len(secret_receivers)} hidden receivers from env")
    
    # De-duplicate
    receivers = list(set(receivers))

    if not rss_sources:
        print("❌ Config error: rss_sources is empty")
        exit(1)
    
    # 3. Fetch feeds
    if fetch_all_rss(rss_sources) > 0:
        # 4. Run analysis or fallback
        skip_analysis = SKIP_AI or AI_QUOTA_EXCEEDED
        if skip_analysis:
            print("⚠️ Skipping AI analysis (config/quota), using plain list.")
            html = generate_plain_html()
        else:
            res = analyze_market_trends()
            if res:
                html = generate_email_html(res)
            else:
                print("❌ AI result empty/failed, fallback to plain list.")
                html = generate_plain_html()

        # Save HTML locally for preview by default
        preview_flag = os.environ.get("SAVE_EMAIL_HTML", "1")
        if preview_flag != "0":
            save_path = os.environ.get("EMAIL_HTML_PATH", "last_email.html")
            save_preview_html(html, save_path)

        # Send if receivers exist
        if receivers:
            send_email_to_list(html, receivers)
        else:
            print("\n📭 Receiver list is empty; skip sending.")
