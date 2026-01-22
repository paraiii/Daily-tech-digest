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

# 加载本地 .env（若存在） / Load local .env if present
load_dotenv()

# ================= 🔴 配置区域 (Community Edition) / Config =================

# 1. API & 邮件凭证 (优先从环境变量读取) / API & mail creds
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
SENDER_EMAIL = os.environ.get("SENDER_EMAIL", "")
SENDER_PASSWORD = os.environ.get("SENDER_PASSWORD", "")

# 2. 隐私收件人 (可选：从 Secrets 读取，防止在 config.json 中暴露) / optional hidden receivers
ENV_RECEIVER = os.environ.get("RECEIVER_EMAIL", "") 

# 3. SMTP 服务器配置（可通过环境变量覆盖，默认 163；空值/异常时回退默认） / SMTP settings
_env_smtp = os.environ.get("SMTP_SERVER", "").strip()
# 防止以 '.' 开头或空字符串导致 SSL 失败
_env_smtp = _env_smtp.lstrip(".")
SMTP_SERVER = _env_smtp or "smtp.163.com"
port_str = os.environ.get("SMTP_PORT", "").strip()
SMTP_PORT = int(port_str) if port_str.isdigit() else 465

# 4. 控制开关 / feature flags
SKIP_AI = os.environ.get("SKIP_AI", "0") == "1"  # 默认启用 AI；设为1可跳过分析仅发列表
AI_QUOTA_EXCEEDED = False  # 运行时标记：若检测到额度错误则自动回退

# 5. 环境判断 / environment flag
if not os.environ.get("GITHUB_ACTIONS"):
    print("🏠 本地运行模式")
else:
    print("☁️ 云端运行模式")

# ================= 🛠️ 初始化逻辑 =================

# 初始化 Gemini / init Gemini client
if not GEMINI_API_KEY:
    print("❌ 错误: 未找到 GEMINI_API_KEY 环境变量")
    exit(1)

genai.configure(api_key=GEMINI_API_KEY)
model = genai.GenerativeModel('gemini-2.5-flash')

def load_config():
    """从本地 JSON 文件读取配置 / load config.json"""
    config_path = 'config.json'
    if not os.path.exists(config_path):
        print(f"❌ 错误: 找不到 {config_path} 配置文件")
        return None
        
    try:
        with open(config_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception as e:
        print(f"❌ 读取 config.json 失败: {e}")
        return None

# ================= 🧠 核心业务逻辑 / core logic =================

class NewsDatabase:
    """内存新闻库 (仅本次运行有效) / in-memory news DB per run"""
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
    """抓取模块"""
    print("📡 正在扫描 RSS 源...")
    total_fetched = 0
    MAX_ITEMS_PER_SOURCE = 10 
    
    for category, url in sources_dict.items():
        try:
            feed = feedparser.parse(url)
            if not feed.entries:
                print(f"   ⚠️ [{category}] 无内容或连接失败")
                continue
                
            entries = feed.entries[:MAX_ITEMS_PER_SOURCE]
            print(f"   -> [{category}] +{len(entries)}")
            for entry in entries:
                db.add(category, entry)
                total_fetched += 1
        except Exception as e:
            print(f"   ❌ {category} 失败: {e}")
            
    print(f"📦 共入库 {total_fetched} 条新闻。")
    return total_fetched

def analyze_market_trends():
    """AI 分析模块（科技新闻）"""
    news_text_block = db.generate_prompt_text()
    if not news_text_block: return None

    print("\n🧠 正在进行 AI 分析 (宏观 + 情绪)...")

    prompt = f"""
    You are a senior Technology News Analyst.
    
    # RAW NEWS:
    \"\"\"
    {news_text_block}
    \"\"\"

    # TASKS:
    **Task 1: Tech Sentiment Scoring**
    - Score from -10 (极度悲观) to +10 (极度乐观) about the global tech industry outlook.
    - Provide a concise one-sentence rationale in Chinese.
    
    **Task 2: Macro Analysis**
    - Write a ~300-word summary in Chinese focusing on technology trends with 5 different topics(AI、芯片、消费电子、监管、投融资等)。
    - STRICT CITATION FORMAT: You MUST use `[1]`, `[2]` format. Do NOT use `[ID:1]`.
    
    **Task 3: Top 5 Picks**
    - Select 5 critical stories with `id`, `reason` (Chinese), and `tag` (e.g., "AI", "Semis", "Policy", "Startup", "Consumer").

    # OUTPUT JSON:
    {{
        "sentiment_score": 5.5,
        "sentiment_label": "Modestly Optimistic",
        "sentiment_reason": "...",
        "analysis_html": "...",
        "top_picks": [ {{ "id": 1, "reason": "...", "tag": "AI" }} ]
    }}
    """
    
    try:
        response = model.generate_content(prompt)
        cleaned_text = re.sub(r"```json|```", "", response.text).strip()
        return json.loads(cleaned_text)
    except Exception as e:
        print(f"❌ AI 分析失败: {e}")
        global AI_QUOTA_EXCEEDED
        if "quota" in str(e).lower():
            AI_QUOTA_EXCEEDED = True
        return None

def process_citations(text):
    """引用链接处理 (正则增强版)"""
    def replace_match(match):
        idx = int(match.group(1))
        link = db.get_link_by_id(idx)
        return f' <a href="{link}" style="color:#0056b3; text-decoration:none; font-weight:bold;">[{idx}]</a>'
    
    return re.sub(r'\[(?:ID\s*:?\s*)?(\d+)\]', replace_match, text, flags=re.IGNORECASE)

def generate_plain_html():
    """无 AI 时的简易邮件模板 / simple HTML without AI"""
    rows = ""
    for idx, item in list(db.items.items())[:30]:
        rows += f"""
        <tr>
            <td style="padding:8px 6px;font-size:14px;">[{idx}] {item['title']}</td>
            <td style="padding:8px 6px;font-size:12px;color:#666;">{item['source']}</td>
            <td style="padding:8px 6px;"><a href="{item['link']}" style="color:#0d6efd;">Link</a></td>
        </tr>
        """
    today = (datetime.now() + timedelta(hours=8)).strftime("%Y-%m-%d")
    html = f"""
    <html>
    <head><style>body{{font-family:'Segoe UI',sans-serif;max-width:700px;margin:0 auto;padding:20px;background:#f4f6f9;color:#333;}}</style></head>
    <body>
        <div style="margin-bottom:16px;font-weight:600;font-size:16px;">Daily Tech Briefing (No AI summary) - {today}</div>
        <table style="width:100%;border-collapse:collapse;background:#fff;border:1px solid #eee;">
            <thead><tr style="background:#f8f9fa;font-size:13px;color:#555;">
                <th style="text-align:left;padding:8px 6px;">Title</th>
                <th style="text-align:left;padding:8px 6px;">Source</th>
                <th style="text-align:left;padding:8px 6px;">Link</th>
            </tr></thead>
            <tbody>{rows}</tbody>
        </table>
        <div style="text-align:center;font-size:12px;color:#aaa;margin-top:24px;">Sent without AI due to quota limits.</div>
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
    score = ai_result.get('sentiment_score', 0)
    label = ai_result.get('sentiment_label', 'Neutral')
    reason = ai_result.get('sentiment_reason', 'No data')
    color = get_sentiment_color(score)
    
    def clamp_text(txt: str, max_chars: int) -> str:
        if not txt: return ""
        return txt if len(txt) <= max_chars else txt[: max_chars - 3] + "..."

    max_analysis_chars = int(os.environ.get("MAX_ANALYSIS_CHARS", 1400))
    max_reason_chars = int(os.environ.get("MAX_REASON_CHARS", 200))

    raw_analysis = ai_result.get('analysis_html', '').replace("\n", "<br>")
    raw_analysis = clamp_text(raw_analysis, max_analysis_chars)
    final_analysis = process_citations(raw_analysis)
    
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
    default_header_url = "https://raw.githubusercontent.com/paraiii/paraiii-Daily-tech-digest/main/headerImage.PNG"
    header_img_url = os.environ.get("HEADER_IMAGE_URL", default_header_url)
    header_img_path = os.environ.get("HEADER_IMAGE_PATH", "headerImage.PNG")

    if header_img_url:
        header_img_tag = f'<img src="{header_img_url}" alt="logo" style="width:20px;height:20px;vertical-align:middle;">'
    elif os.path.exists(header_img_path):
        try:
            with open(header_img_path, "rb") as img_f:
                b64 = base64.b64encode(img_f.read()).decode("ascii")
            header_img_tag = f'<img src="data:image/png;base64,{b64}" alt="logo" style="width:20px;height:20px;vertical-align:middle;">'
        except Exception as e:
            print(f"⚠️ 头图加载失败: {e}")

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

    html = f"""
    <html>
    <head><style>body{{font-family:'Segoe UI',sans-serif;max-width:700px;margin:0 auto;padding:20px;background:#f4f6f9;color:#333;}}</style></head>
    <body>
        <div style="display:flex;align-items:center;gap:8px;margin-bottom:12px;font-weight:600;font-size:16px;">
            {header_img_tag}
            <span>Daily Tech Briefing</span>
        </div>
        <div style="background:#fff; padding:10px; border-radius:12px; text-align:center; border-top:5px solid {color}; margin-bottom:25px;">
            <div style="font-size:12px; color:#999;">TECH SENTIMENT INDEX</div>
            <div style="font-size:48px; font-weight:bold; color:{color};">{score}</div>
            <div style="font-size:18px; font-weight:600;">{label}</div>
            <div style="font-style:italic; color:#777; margin-top:10px;">"{reason}"</div>
        </div>
        <h3>🤖 全球科技动态综述</h3>
        <div style="background:#fff; padding:25px; border-radius:8px; line-height:1.8;">{final_analysis}</div>
        <h3>🔥 核心关注</h3>
        {picks_html}
        <div style="text-align:center; font-size:12px; color:#aaa; margin-top:40px;">{today} • Community Edition</div>
    </body></html>
    """
    return html

def save_preview_html(html: str, path: str = "last_email.html"):
    """将生成的邮件 HTML 落盘，便于本地预览"""
    try:
        with open(path, "w", encoding="utf-8") as f:
            f.write(html)
        print(f"💾 邮件预览已保存到: {path}")
    except Exception as e:
        print(f"⚠️ 预览文件保存失败: {e}")

def send_email_to_list(html_body, receivers):
    """发送邮件给列表中的所有用户"""
    if not receivers: 
        print("📭 收件人列表为空，跳过发送。")
        return

    if not SMTP_SERVER:
        print("❌ SMTP_SERVER 未设置或为空，无法发送邮件。")
        return
    if not SENDER_EMAIL or not SENDER_PASSWORD:
        print("❌ 发件邮箱或密码未设置，无法发送邮件。")
        return

    beijing_time = datetime.now() + timedelta(hours=8)
    date_str = beijing_time.strftime('%m-%d')
    # subject = f"【早报】全球科技速递 & 每日精选 ({date_str})"
    subject = f"【早报】今日很不高兴为您服务 ({date_str})"


    try:
        print("🔌 正在连接 SMTP 服务器...")
        server = smtplib.SMTP_SSL(SMTP_SERVER, SMTP_PORT, timeout=30)
        server.ehlo()
        server.login(SENDER_EMAIL, SENDER_PASSWORD)
        
        for r in receivers:
            print(f"   -> 发送给: {r} ...")
            msg = MIMEText(html_body, 'html', 'utf-8')
            msg['Subject'] = Header(subject, 'utf-8')
            msg['From'] = SENDER_EMAIL
            msg['To'] = r
            server.sendmail(SENDER_EMAIL, r, msg.as_string())
            time.sleep(2)
            
        server.quit()
        print("✅ 全部发送完成。")
    except Exception as e:
        print(f"❌ 邮件发送失败: {e}")

# ================= 🚀 主程序入口 =================

if __name__ == "__main__":
    # 1. 读取本地配置 (JSON)
    config = load_config()
    if not config: exit(1)

    rss_sources = config.get('rss_sources', {})
    
    # 2. 智能合并收件人 (JSON + Environment)
    receivers = config.get('receivers', [])
    
    # 如果环境变量里配置了 RECEIVER_EMAIL (适合 GitHub Secrets 场景)
    if ENV_RECEIVER:
        secret_receivers = [r.strip() for r in ENV_RECEIVER.split(',') if r.strip()]
        receivers.extend(secret_receivers)
        print(f"🔒 已加载 {len(secret_receivers)} 个隐私收件人")
    
    # 去重
    receivers = list(set(receivers))

    if not rss_sources:
        print("❌ 配置错误: rss_sources 为空")
        exit(1)
    
    # 3. 执行抓取
    if fetch_all_rss(rss_sources) > 0:
        # 4. 执行分析或直接生成简版
        skip_analysis = SKIP_AI or AI_QUOTA_EXCEEDED
        if skip_analysis:
            print("⚠️ 跳过 AI 分析（配置或额度原因），使用简版列表。")
            html = generate_plain_html()
        else:
            res = analyze_market_trends()
            if res:
                html = generate_email_html(res)
            else:
                print("❌ AI 结果为空/失败，改用简版列表邮件。")
                html = generate_plain_html()

        # 默认将邮件内容保存为 HTML 文件用于本地预览
        preview_flag = os.environ.get("SAVE_EMAIL_HTML", "1")
        if preview_flag != "0":
            save_path = os.environ.get("EMAIL_HTML_PATH", "last_email.html")
            save_preview_html(html, save_path)

        # 检查是否有收件人并发送邮件
        if receivers:
            send_email_to_list(html, receivers)
        else:
            print("\n📭 收件人列表为空，跳过邮件发送。")
