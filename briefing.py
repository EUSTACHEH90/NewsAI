"""Daily briefing for a Master's student in AI & Big Data at Henan University of Technology (HAUT),
Zhengzhou, Henan, China.
Priority: your university's own announcements, then China (Henan, nationwide), then Europe, USA,
Canada, Africa. RSS + university pages -> summary by GLM (BigModel) -> email via Resend (in English).
"""
import html as htmllib
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from urllib.parse import quote_plus, urljoin

import feedparser
import requests
from dotenv import load_dotenv

load_dotenv()

# ---------- Configuration (environment variables) ----------
API_KEY = os.environ["BIGMODEL_API_KEY"]
MODEL = os.environ.get("BIGMODEL_MODEL", "glm-4-flash")  # check the model name in your BigModel console
API_URL = "https://open.bigmodel.cn/api/paas/v4/chat/completions"
RESEND_API_KEY = os.environ["RESEND_API_KEY"]
MAIL_TO = os.environ["MAIL_TO"]

# ---------- Your university and location ----------
UNIVERSITY_EN = "Henan University of Technology (HAUT), Zhengzhou"
UNIVERSITY_ZH = "河南工业大学"
SCHOOL_ZH = "人工智能与大数据学院"   # School of Artificial Intelligence and Big Data (seen on the HAUT site)
CITIES_ZH = "郑州"
CITIES_EN = "Zhengzhou"

HEADERS = {"User-Agent": "Mozilla/5.0 (briefing-bot)"}

# Max items kept per section before sending to the model (lower them if the email is too long)
MAX_NEWS_PER_GROUP = 4
MAX_OPPS_PER_GROUP = 5
MAX_UNIVERSITY_ITEMS = 16

# ---------- Languages / countries: (Google hl, Google gl, ceid language, Bing market) ----------
LOCALES = {
    "zh":    ("zh-CN", "CN", "zh-Hans", "zh-CN"),
    "fr":    ("fr", "FR", "fr", "fr-FR"),
    "de":    ("de", "DE", "de", "de-DE"),
    "en-gb": ("en-GB", "GB", "en", "en-GB"),
    "en-us": ("en-US", "US", "en", "en-US"),
    "en-ca": ("en-CA", "CA", "en", "en-CA"),
    "fr-ca": ("fr-CA", "CA", "fr", "fr-CA"),
    "fr-af": ("fr", "SN", "fr", "fr-FR"),      # French-speaking Africa (Senegal)
    "en-ng": ("en", "NG", "en", "en-ZA"),      # Nigeria
    "en-za": ("en-ZA", "ZA", "en", "en-ZA"),   # South Africa
    "en-ke": ("en", "KE", "en", "en-ZA"),      # Kenya
}


def gnews(query: str, locale: str) -> str:
    hl, gl, ceid_lang, _ = LOCALES[locale]
    return f"https://news.google.com/rss/search?q={quote_plus(query)}&hl={hl}&gl={gl}&ceid={gl}:{ceid_lang}"


def bing(query: str, locale: str) -> str:
    market = LOCALES[locale][3]
    return f"https://www.bing.com/news/search?q={quote_plus(query)}&format=rss&setmkt={market}"


# ---------- Fixed sources: tech / AI / security news ----------
# (category, url, max items, max age in days)
SOURCES = [
    # China
    ("Tech news — China", "https://36kr.com/feed", 4, 2),
    ("Tech news — China", "https://www.qbitai.com/feed", 4, 2),            # 量子位
    ("Tech news — China", "https://www.jiqizhixin.com/rss", 4, 2),         # 机器之心
    ("Tech news — China", "https://www.infoq.cn/feed", 3, 2),
    ("Tech news — China", "https://www.oschina.net/news/rss", 3, 2),       # 开源中国
    # Europe
    ("Tech news — Europe", "https://tech.eu/feed/", 5, 3),
    # USA / world
    ("Tech news — USA & world", "https://news.ycombinator.com/rss", 5, 2),
    ("Tech news — USA & world", "https://techcrunch.com/category/artificial-intelligence/feed/", 4, 2),
    ("Tech news — USA & world", "https://huggingface.co/blog/feed.xml", 3, 7),
    # Canada
    ("Tech news — Canada", "https://betakit.com/feed/", 5, 3),
    # Africa
    ("Tech news — Africa", "https://techcabal.com/feed/", 4, 3),
    ("Tech news — Africa", "https://disrupt-africa.com/feed/", 3, 3),
    ("Tech news — Africa", "https://techpoint.africa/feed/", 3, 3),
    # Security
    ("Security", "https://www.freebuf.com/feed", 3, 2),
    ("Security", "https://feeds.feedburner.com/TheHackersNews", 3, 2),
    ("Security", "https://www.bleepingcomputer.com/feed/", 3, 2),
    # Cybersecurity competitions (world)
    ("Competitions & hackathons — World (CTF)", "https://ctftime.org/event/list/upcoming/rss/", 5, 30),
]

# ---------- Targeted searches: (type, region, query, locale, max age in days) ----------
S, C, K = "Internships & jobs", "Competitions & hackathons", "Conferences"
HENAN = "China — Zhengzhou / Henan"
CN = "China — nationwide"
SEARCHES = [
    # ===== CHINA: Zhengzhou / Henan =====
    (S, HENAN, f"{UNIVERSITY_ZH} 招聘 OR 就业 OR 实习", "zh", 30),
    (S, HENAN, f"{CITIES_ZH} 人工智能 OR 大数据 OR 算法 实习 OR 招聘", "zh", 21),
    (S, HENAN, "河南 大数据 OR 人工智能 校园招聘 OR 实习生", "zh", 21),
    (C, HENAN, f"{UNIVERSITY_ZH} 竞赛 OR 大赛 OR 创新创业", "zh", 45),
    (C, HENAN, f"{CITIES_ZH} OR 河南 人工智能 OR 大数据 大赛 OR 竞赛 报名", "zh", 45),
    (K, HENAN, f"{UNIVERSITY_ZH} {SCHOOL_ZH} 学术报告 OR 讲座 OR 论坛", "zh", 30),
    (K, HENAN, f"{CITIES_ZH} OR 河南 人工智能 OR 大数据 峰会 OR 大会 OR 论坛", "zh", 45),
    # ===== CHINA: nationwide =====
    (S, CN, "算法实习生 OR 大模型实习 OR 数据开发实习 硕士 招聘", "zh", 14),
    (S, CN, "人工智能 研究生 暑期实习 OR 日常实习 北京 OR 上海 OR 深圳 OR 杭州", "zh", 14),
    (C, CN, "人工智能 OR 大数据 大赛 研究生 报名", "zh", 30),
    (C, CN, "天池 OR 讯飞 AI开发者大赛 OR 飞桨 OR DataFountain OR CCF BDCI 比赛", "zh", 30),
    (C, CN, "网络安全 CTF 比赛 报名", "zh", 30),
    (K, CN, "人工智能 OR 大数据 大会 OR 峰会 2027", "zh", 45),
    (K, CN, "学术会议 征稿 人工智能 OR 机器学习 OR 大数据", "zh", 45),
    # ===== EUROPE =====
    (S, "Europe", "stage informatique OR \"stage développeur\" OR \"stage IA\" OR \"stage cybersécurité\"", "fr", 14),
    (S, "Europe", "Praktikum Informatik OR \"Praktikum KI\" OR \"Praktikum Data Science\"", "de", 14),
    (S, "Europe", "AI OR \"machine learning\" OR cybersecurity internship Europe", "en-gb", 14),
    (C, "Europe", "hackathon OR concours programmation OR concours cybersécurité", "fr", 21),
    (C, "Europe", "hackathon OR \"coding competition\" OR CTF Europe", "en-gb", 21),
    (K, "Europe", "conférence informatique OR conférence IA OR conférence cybersécurité", "fr", 30),
    (K, "Europe", "tech conference OR \"call for papers\" AI OR security Europe", "en-gb", 30),
    # ===== USA =====
    (S, "USA", "software engineering OR \"machine learning\" OR \"data science\" internship", "en-us", 14),
    (S, "USA", "cybersecurity OR AI research internship summer", "en-us", 14),
    (C, "USA", "hackathon OR Kaggle competition OR coding competition", "en-us", 21),
    (K, "USA", "tech conference OR \"call for papers\" AI OR machine learning OR security", "en-us", 30),
    # ===== CANADA =====
    (S, "Canada", "AI OR \"machine learning\" OR software internship Canada", "en-ca", 14),
    (S, "Canada", "stage informatique OR stage intelligence artificielle Montréal OR Québec", "fr-ca", 14),
    (C, "Canada", "hackathon Canada OR Toronto OR Montréal OR Waterloo", "en-ca", 21),
    (K, "Canada", "conférence OR conference AI Toronto OR Montréal OR Vancouver", "en-ca", 30),
    # ===== AFRICA =====
    (S, "Africa", "stage informatique OR \"stage développeur\" Dakar OR Abidjan OR Casablanca OR Tunis", "fr-af", 14),
    (S, "Africa", "tech internship OR graduate programme Nigeria OR Kenya OR Ghana OR \"South Africa\"", "en-ng", 14),
    (C, "Africa", "hackathon Afrique OR concours informatique Afrique", "fr-af", 21),
    (C, "Africa", "hackathon OR \"coding competition\" OR Zindi Africa", "en-ng", 21),
    (K, "Africa", "conférence tech Afrique OR sommet numérique Afrique", "fr-af", 30),
    (K, "Africa", "tech conference OR AI summit Africa", "en-za", 30),
]

for kind, region, query, locale, max_days in SEARCHES:
    SOURCES.append((f"{kind} — {region}", gnews(query, locale), 3, max_days))
    SOURCES.append((f"{kind} — {region}", bing(query, locale), 3, max_days))


# ---------- Your university's own pages (HAUT) ----------
# (page url, regex the link must match, max items, apply keyword filter)
UNIVERSITY_PAGES = [
    # Career centre: campus talks 宣讲会, job fairs 双选会, job briefs 招聘简章
    ("https://job.haut.edu.cn/", r"campustalkdetail|milkrounddetail|position_brief_detail", 14, False),
    # Career centre: notices 通知公告, events & competitions 赛事活动, innovation contests 双创大赛
    ("https://job.haut.edu.cn/module/newslist/id-931/nid-2078", r"newsdetail", 6, False),
    ("https://job.haut.edu.cn/module/newslist/id-2793/nid-8093", r"newsdetail", 4, False),
    ("https://job.haut.edu.cn/module/newslist/id-935/nid-2124", r"newsdetail", 4, False),
    # University: notices 通知公告 and academic talks 学术预告 (filtered by keywords)
    ("https://www.haut.edu.cn/xwzx/tzgg.htm", r"info/|content\.jsp", 10, True),
    ("https://www.haut.edu.cn/xwzx/xsdt/xsyg.htm", r"info/|content\.jsp", 6, True),
]
UNIVERSITY_KEYWORDS = (
    "竞赛", "大赛", "招聘", "实习", "双选", "宣讲", "就业", "学术报告", "讲座", "论坛",
    "人工智能", "大数据", "创新", "挑战杯", "研究生", "报名",
)
DATE_RE = re.compile(r"(20\d{2})[/\-.年](\d{1,2})[/\-.月](\d{1,2})")


def scrape_university():
    """Best-effort reading of HAUT pages. A failing page is skipped with a warning."""
    items, seen = [], set()
    now = datetime.now()
    for url, link_re, limit, use_filter in UNIVERSITY_PAGES:
        try:
            resp = requests.get(url, headers=HEADERS, timeout=30)
            resp.raise_for_status()
            resp.encoding = resp.apparent_encoding or "utf-8"
            page = resp.text
        except Exception as e:
            print(f"[warn] university page skipped ({url}): {e}", file=sys.stderr)
            continue
        count = 0
        pattern = r'<a[^>]+href=["\']([^"\'#][^"\']*)["\'][^>]*>(.*?)</a>(?=(.{0,200}))'
        for m in re.finditer(pattern, page, re.S):
            href, inner, after = m.groups()
            if not re.search(link_re, href):
                continue
            title = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", htmllib.unescape(inner))).strip()
            if len(title) < 4 or "更多" in title:
                continue
            if use_filter and not any(k in title for k in UNIVERSITY_KEYWORDS):
                continue
            link = urljoin(url, htmllib.unescape(href))
            if link in seen or title in seen:
                continue
            context = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", htmllib.unescape(after))).strip()[:100]
            d = DATE_RE.search(context)
            if d:
                try:
                    if now - datetime(int(d[1]), int(d[2]), int(d[3])) > timedelta(days=45):
                        continue  # skip old items
                except ValueError:
                    pass
            items.append({"title": title, "link": link, "summary": context})
            seen.add(link)
            seen.add(title)
            count += 1
            if count >= limit:
                break
    return items[:MAX_UNIVERSITY_ITEMS]


def fetch_items():
    """Fetch recent articles, grouped by category."""
    now = datetime.now(timezone.utc)
    result, seen_links, seen_titles = {}, set(), set()
    for category, url, limit, max_days in SOURCES:
        try:
            resp = requests.get(url, headers=HEADERS, timeout=20)
            resp.raise_for_status()
            feed = feedparser.parse(resp.content)
        except Exception as e:
            print(f"[warn] source skipped ({url[:70]}...): {e}", file=sys.stderr)
            continue
        count = 0
        for entry in feed.entries:
            link, title = entry.get("link"), entry.get("title", "").strip()
            if not link or not title or link in seen_links or title in seen_titles:
                continue
            ts = entry.get("published_parsed") or entry.get("updated_parsed")
            if ts:
                published = datetime(*ts[:6], tzinfo=timezone.utc)
                if now - published > timedelta(days=max_days):
                    continue
            summary = re.sub(r"<[^>]+>", "", entry.get("summary", ""))[:120]
            result.setdefault(category, []).append({"title": title, "link": link, "summary": summary})
            seen_links.add(link)
            seen_titles.add(title)
            count += 1
            if count >= limit:
                break
    # Cap each section to keep the prompt reasonable
    for category in result:
        cap = MAX_NEWS_PER_GROUP if category.startswith(("Tech news", "Security")) else MAX_OPPS_PER_GROUP
        result[category] = result[category][:cap]
    # Your university's own pages
    university = scrape_university()
    if university:
        result["University (HAUT) — announcements"] = university
    return result


def build_prompt(items: dict) -> str:
    blocks = []
    for category in sorted(items):
        lines = [f"- {e['title']} | {e['link']} | {e['summary']}" for e in items[category]]
        blocks.append(f"## {category}\n" + "\n".join(lines))
    today = datetime.now().strftime("%d %B %Y")
    return f"""You are writing the daily briefing of a Master's student in AI and big data at {UNIVERSITY_EN} (河南工业大学), in Henan, China. Date: {today}.
The student wants to follow internships, competitions, hackathons, conferences and tech news. Priority: the student's own university, then China (first Zhengzhou and Henan, then the rest of the country), then Europe, the USA, Canada and Africa.

Here are the collected items (title | link | excerpt), in several languages (Chinese, English, French, German...):

{chr(10).join(blocks)}

Instructions:
- Reply ONLY with simple HTML (h2, h3, ul, li, a, p, b), without html/body tags or code blocks.
- Write in clear, concise English. Translate foreign-language titles into English and keep the original name in parentheses for important organizations or events.
- Structure:
  1. "Top stories": the 3 most important items of the day (one sentence each).
  2. "From your university (HAUT)": from the section "University (HAUT) — announcements": campus recruitment talks (宣讲会), job fairs (双选会), job briefs, competitions, notices and academic talks. Group them (Recruitment, Competitions & contests, Talks & notices) and give the date or deadline when it appears. Prefer items relevant to AI, big data, computer science and engineering students; skip purely administrative or political notices.
  3. "Tech & AI news": subsections China, Europe, USA & world, Canada, Africa (2 to 4 bullets each; do not skip a region that has data). Add 1 to 2 cybersecurity bullets at the end.
  4. "Internships & jobs", "Competitions & hackathons" and "Conferences": for each, subsections in this order: China — Zhengzhou / Henan, China — nationwide, Europe, USA, Canada, Africa (and World for CTFs).
  5. "Tool of the day": one tool or project taken from the data.
- Keep only what is relevant for a Master's student in AI / big data / computer science. Give the registration deadline or event date when it appears in the data. Say whether an offer seems open to international students when this is stated.
- Every bullet contains an <a href> link to the provided source.
- Do NOT invent any information, date, company or link: use only the data above. If a subsection is empty or uninteresting, write "Nothing notable today"."""


def summarize(prompt: str) -> str:
    resp = requests.post(
        API_URL,
        headers={"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json"},
        json={"model": MODEL, "messages": [{"role": "user", "content": prompt}], "temperature": 0.3},
        timeout=180,
    )
    resp.raise_for_status()
    text = resp.json()["choices"][0]["message"]["content"]
    return re.sub(r"^```(?:html)?\s*|\s*```$", "", text.strip())


# ---------- Official links (hard-coded, never generated by the AI) ----------
LIENS = {
    "Your university (HAUT 河南工业大学)": [
        ("HAUT website", "https://www.haut.edu.cn/"),
        ("Career centre 就业创业网", "https://job.haut.edu.cn/"),
        ("Campus recruitment talks 宣讲会", "https://job.haut.edu.cn/module/campustalk/nid-8781"),
        ("Job fairs 双选会", "https://job.haut.edu.cn/module/milkround/nid-6014"),
        ("Job briefs 招聘简章", "https://job.haut.edu.cn/module/position_brief/nid-8782"),
        ("Career centre notices 通知公告", "https://job.haut.edu.cn/module/newslist/id-931/nid-2078"),
        ("University notices 通知公告", "https://www.haut.edu.cn/xwzx/tzgg.htm"),
        ("Academic talks 学术预告", "https://www.haut.edu.cn/xwzx/xsdt/xsyg.htm"),
        ("Graduate admissions 研究生招生", "http://yjszs.haut.edu.cn"),
        ("HAUT on 51job", "https://jobone.51job.com/School/HAUT"),
        ("Henan graduate employment platform", "https://hnbysjy.jyt.henan.gov.cn/bys/#/login"),
    ],
    "China — internships & jobs": [
        ("Shixiseng 实习僧", "https://www.shixiseng.com"),
        ("Nowcoder 牛客网", "https://www.nowcoder.com"),
        ("BOSS Zhipin 直聘", "https://www.zhipin.com"),
        ("Lagou 拉勾", "https://www.lagou.com"),
        ("Tencent Careers", "https://careers.tencent.com"),
        ("ByteDance Jobs", "https://jobs.bytedance.com"),
        ("Alibaba Talent", "https://talent.alibaba.com"),
        ("Baidu Talent", "https://talent.baidu.com"),
        ("Huawei Careers", "https://career.huawei.com"),
        ("BAAI 智源研究院", "https://www.baai.ac.cn"),
    ],
    "China — competitions & conferences": [
        ("Tianchi 天池", "https://tianchi.aliyun.com/competition"),
        ("DataFountain / CCF BDCI", "https://www.datafountain.cn"),
        ("iFLYTEK 讯飞 AI Developer Contest", "https://challenge.xfyun.cn"),
        ("Baidu AI Studio 飞桨", "https://aistudio.baidu.com/competition"),
        ("Kesci 和鲸", "https://www.kesci.com"),
        ("CCF (China Computer Federation)", "https://www.ccf.org.cn"),
        ("Huodongxing 活动行 (events)", "https://www.huodongxing.com"),
    ],
    "Europe": [
        ("LinkedIn Jobs", "https://www.linkedin.com/jobs/search/?keywords=internship%20AI"),
        ("Welcome to the Jungle", "https://www.welcometothejungle.com/fr/jobs"),
        ("JobTeaser", "https://www.jobteaser.com"),
        ("Hackathon.com", "https://www.hackathon.com"),
        ("European Cybersecurity Challenge", "https://ecsc.eu"),
    ],
    "USA": [
        ("LinkedIn Jobs (internships)", "https://www.linkedin.com/jobs/search/?keywords=machine%20learning%20intern"),
        ("Handshake", "https://joinhandshake.com"),
        ("SimplifyJobs (internship lists)", "https://github.com/SimplifyJobs"),
        ("Major League Hacking", "https://mlh.io"),
    ],
    "Canada": [
        ("Job Bank (Government of Canada)", "https://www.jobbank.gc.ca"),
        ("Mitacs (research internships)", "https://www.mitacs.ca"),
        ("Mila (AI research, Montréal)", "https://mila.quebec"),
        ("LinkedIn Jobs Canada", "https://www.linkedin.com/jobs/search/?keywords=AI%20intern&location=Canada"),
    ],
    "Africa": [
        ("Zindi (data science competitions)", "https://zindi.africa/competitions"),
        ("Jobberman (Nigeria)", "https://www.jobberman.com"),
        ("BrighterMonday (Kenya)", "https://www.brightermonday.co.ke"),
        ("Rekrute (Morocco)", "https://www.rekrute.com"),
        ("Emploitic (Algeria)", "https://www.emploitic.com"),
        ("Deep Learning Indaba", "https://deeplearningindaba.com"),
        ("Africa Tech Summit", "https://africatechsummit.com"),
    ],
    "World (competitions & conferences)": [
        ("CTFtime", "https://ctftime.org"),
        ("Kaggle Competitions", "https://www.kaggle.com/competitions"),
        ("Devpost Hackathons", "https://devpost.com/hackathons"),
        ("Codeforces", "https://codeforces.com/contests"),
        ("Confs.tech", "https://confs.tech"),
        ("AI Deadlines", "https://aideadlin.es"),
        ("WikiCFP", "http://wikicfp.com/cfp/"),
        ("Dev.events", "https://dev.events"),
    ],
}

# Ready-to-click Baidu searches targeting your university, Zhengzhou and Henan
LOCAL_SEARCHES = [
    (f"Announcements from {UNIVERSITY_ZH}", f"{UNIVERSITY_ZH} 招聘 实习 竞赛 通知"),
    (f"{SCHOOL_ZH} news and talks", f"{UNIVERSITY_ZH} {SCHOOL_ZH} 通知 竞赛 讲座"),
    ("AI / big data internships in Zhengzhou", "郑州 人工智能 大数据 实习"),
    ("AI / big data recruitment in Henan", "河南 人工智能 大数据 招聘 校园招聘"),
    ("AI / big data competitions in Henan", "河南 人工智能 大数据 大赛 报名"),
    ("AI / big data conferences in Henan", "河南 人工智能 大数据 大会 峰会"),
]


def build_links_html() -> str:
    parts = ["<hr><h2>Where to find the full announcements</h2>"]
    parts.append("<h3>Targeted searches (your university & Henan)</h3><ul>")
    for label, q in LOCAL_SEARCHES:
        parts.append(f'<li><a href="https://www.baidu.com/s?wd={quote_plus(q)}">{label}</a></li>')
    parts.append("</ul>")
    for title, links in LIENS.items():
        anchors = " · ".join(f'<a href="{url}">{name}</a>' for name, url in links)
        parts.append(f"<h3>{title}</h3><p>{anchors}</p>")
    return "".join(parts)


def send_mail(html_body: str):
    subject = f"Your daily tech briefing — {datetime.now().strftime('%d %B %Y')}"
    wrapper = (
        '<div style="font-family:Arial,sans-serif;max-width:640px;margin:auto;'
        f'line-height:1.5;color:#222">{html_body}</div>'
    )
    resp = requests.post(
        "https://api.resend.com/emails",
        headers={"Authorization": f"Bearer {RESEND_API_KEY}"},
        json={
            "from": "My briefing <onboarding@resend.dev>",
            "to": [MAIL_TO],
            "subject": subject,
            "html": wrapper,
        },
        timeout=30,
    )
    resp.raise_for_status()


if __name__ == "__main__":
    items = fetch_items()
    if not items:
        sys.exit("No source responded.")
    print({k: len(v) for k, v in items.items()})
    send_mail(summarize(build_prompt(items)) + build_links_html())
    print("Briefing sent.")