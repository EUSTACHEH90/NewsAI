"""Briefing IA quotidien : actu tech + stages, compétitions et conférences en informatique.
Sources RSS -> résumé par GLM (BigModel) -> envoi par mail.
"""

import os
import re
import sys
from datetime import datetime, timedelta, timezone
from urllib.parse import quote_plus
from dotenv import load_dotenv
load_dotenv()

import feedparser
import requests

# ---------- Configuration (variables d'environnement) ----------
API_KEY = os.environ["BIGMODEL_API_KEY"]
MODEL = os.environ.get("BIGMODEL_MODEL", "glm-4-flash")  # vérifie le nom du modèle dans ta console BigModel
API_URL = "https://open.bigmodel.cn/api/paas/v4/chat/completions"

RESEND_API_KEY = os.environ["RESEND_API_KEY"]
MAIL_TO = os.environ["MAIL_TO"]


def gnews(query: str, lang: str = "fr", country: str = "FR") -> str:
    """Flux RSS Google Actualités pour une recherche donnée."""
    return (
        f"https://news.google.com/rss/search?q={quote_plus(query)}"
        f"&hl={lang}&gl={country}&ceid={country}:{lang}"
    )


# ---------- Sources : (catégorie, url, nb max d'items, ancienneté max en jours) ----------
SOURCES = [
    # Actu tech / IA
    ("Actu tech & IA", "https://news.ycombinator.com/rss", 8, 2),
    ("Actu tech & IA", "https://techcrunch.com/category/artificial-intelligence/feed/", 6, 2),
    ("Actu tech & IA", "https://www.theverge.com/rss/index.xml", 5, 2),
    ("Actu tech & IA", "https://huggingface.co/blog/feed.xml", 4, 7),
    # Sécurité
    ("Sécurité informatique", "https://feeds.feedburner.com/TheHackersNews", 6, 2),
    ("Sécurité informatique", "https://www.bleepingcomputer.com/feed/", 5, 2),
    # Stages / emplois
    ("Stages & offres", gnews('stage informatique OR "stage développeur" OR "stage cybersécurité" OR "stage IA"'), 8, 10),
    ("Stages & offres", gnews('internship software engineering OR "machine learning internship" OR "cybersecurity internship"', "en", "US"), 8, 10),
    # Compétitions
    ("Compétitions & hackathons", "https://ctftime.org/event/list/upcoming/rss/", 8, 30),
    ("Compétitions & hackathons", gnews("hackathon informatique OR hackathon IA OR concours programmation"), 8, 14),
    ("Compétitions & hackathons", gnews("hackathon OR Kaggle competition OR coding competition", "en", "US"), 6, 14),
    # Conférences
    ("Conférences", gnews("conférence informatique OR conférence cybersécurité OR conférence intelligence artificielle"), 8, 14),
    ("Conférences", gnews('tech conference OR "call for papers" AI OR security OR developers', "en", "US"), 8, 14),
]

HEADERS = {"User-Agent": "Mozilla/5.0 (briefing-bot)"}


def fetch_items():
    """Récupère les articles récents, regroupés par catégorie."""
    now = datetime.now(timezone.utc)
    result, seen = {}, set()
    for category, url, limit, max_days in SOURCES:
        try:
            resp = requests.get(url, headers=HEADERS, timeout=20)
            resp.raise_for_status()
            feed = feedparser.parse(resp.content)
        except Exception as e:
            print(f"[warn] source ignorée ({url[:60]}...): {e}", file=sys.stderr)
            continue
        count = 0
        for entry in feed.entries:
            link, title = entry.get("link"), entry.get("title", "").strip()
            if not link or not title or link in seen:
                continue
            ts = entry.get("published_parsed") or entry.get("updated_parsed")
            if ts:
                published = datetime(*ts[:6], tzinfo=timezone.utc)
                if now - published > timedelta(days=max_days):
                    continue
            summary = re.sub(r"<[^>]+>", "", entry.get("summary", ""))[:300]
            result.setdefault(category, []).append(
                {"title": title, "link": link, "summary": summary}
            )
            seen.add(link)
            count += 1
            if count >= limit:
                break
    return result


def build_prompt(items: dict) -> str:
    blocks = []
    for category, entries in items.items():
        lines = [f"- {e['title']} | {e['link']} | {e['summary']}" for e in entries]
        blocks.append(f"## {category}\n" + "\n".join(lines))
    today = datetime.now().strftime("%d/%m/%Y")
    return f"""Tu rédiges le briefing quotidien d'un étudiant en informatique intéressé par l'IA, le développement et la cybersécurité. Date : {today}.

Voici les éléments collectés (titre | lien | extrait) :

{chr(10).join(blocks)}

Consignes :
- Réponds UNIQUEMENT en HTML simple (h2, h3, ul, li, a, p, b), sans balises html/body ni blocs de code.
- Rédige en français, de façon concise.
- Structure : 
  1. "À la une" : les 3 infos les plus importantes de la journée (1 phrase chacune).
  2. "Actu tech & IA" : 4 à 5 puces.
  3. "Sécurité" : 2 à 3 puces.
  4. "Stages & offres", "Compétitions & hackathons", "Conférences" : ne garde que les éléments réellement pertinents pour un étudiant (offres de stage, concours, événements). Indique quand c'est possible la date limite ou la date de l'événement si elle figure dans les données.
  5. "L'outil du jour à tester" : un outil ou projet tiré des données.
- Chaque puce contient un lien <a href> vers la source fournie.
- N'invente AUCUNE information, date ou lien : utilise uniquement les données ci-dessus. Si une catégorie est vide ou sans intérêt, écris « Rien de notable aujourd'hui »."""


def summarize(prompt: str) -> str:
    resp = requests.post(
        API_URL,
        headers={"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json"},
        json={
            "model": MODEL,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.3,
        },
        timeout=120,
    )
    resp.raise_for_status()
    text = resp.json()["choices"][0]["message"]["content"]
    return re.sub(r"^```(?:html)?\s*|\s*```$", "", text.strip())


def send_mail(html_body: str):
    subject = f"Ton briefing IA du {datetime.now().strftime('%d/%m/%Y')}"
    wrapper = (
        '<div style="font-family:Arial,sans-serif;max-width:640px;margin:auto;'
        f'line-height:1.5;color:#222">{html_body}</div>'
    )
    resp = requests.post(
        "https://api.resend.com/emails",
        headers={"Authorization": f"Bearer {RESEND_API_KEY}"},
        json={
            "from": "Mon briefing <onboarding@resend.dev>",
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
        sys.exit("Aucune source n'a répondu.")
    send_mail(summarize(build_prompt(items)))
    print("Briefing envoyé.")