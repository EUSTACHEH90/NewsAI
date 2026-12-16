# Daily Tech & Opportunities Briefing

[![Daily briefing](https://github.com/EUSTACHEH90/NewsAI/actions/workflows/briefing.yml/badge.svg)](https://github.com/EUSTACHEH90/NewsAI/actions/workflows/briefing.yml)
![Python](https://img.shields.io/badge/python-3.12-blue)
![Automation](https://img.shields.io/badge/automation-GitHub%20Actions-2088FF)
![LLM](https://img.shields.io/badge/LLM-GLM%20(BigModel)-purple)

An automated pipeline that, **every morning**, collects tech news and student opportunities from around the world, summarizes them with a large language model, and delivers a clean email digest. No server to maintain: it runs entirely on GitHub Actions.

I built it as a Master's student in **AI & Big Data** (Henan University of Technology, Zhengzhou, China) to stay on top of **internships, competitions, hackathons, conferences and tech news** across **China, Europe, the USA, Canada and Africa**, with my own university's announcements first.

<!-- Add a screenshot of a real email here, for example:
![Example email](docs/screenshot.png)
-->

## What the email contains

| Section | Content |
|---|---|
| **Top stories** | The 3 most useful items of the day for the student |
| **From your university** | Campus recruitment talks (宣讲会), job fairs (双选会), job briefs, contests, academic talks, scraped from the university's career centre and news pages |
| **Tech & AI news** | China, Europe, USA & world, Canada, Africa, security, and a "tool of the day" |
| **Internships & jobs** | Zhengzhou/Henan first, then nationwide China, Europe, USA, Canada, Africa |
| **Competitions & hackathons** | Same regional order, plus a world section for CTF (cybersecurity) events |
| **Conferences** | Same regional order |
| **Where to find the full announcements** | Hand-picked official links (job boards, contest platforms, conference lists) so nothing depends on the AI |

## How it works

```mermaid
flowchart LR
    A[GitHub Actions<br/>cron, daily] --> B[Collect]
    B --> B1[Tech RSS feeds]
    B --> B2[Google News + Bing News<br/>searches in 5+ languages]
    B --> B3[University pages<br/>scraping]
    B1 & B2 & B3 --> C[Filter by date,<br/>deduplicate, cap per section]
    C --> D[GLM via BigModel API<br/>one call per section]
    D --> E[Markdown to HTML]
    E --> F[Resend API<br/>email]
```

1. **Collect.** About 16 fixed RSS feeds (Chinese, European, North American and African tech media, security news, CTFtime) plus 35 targeted searches, each queried on Google News and Bing News in the local language (Chinese, English, French, German). The university's career centre and news pages are read directly.
2. **Clean.** Items are filtered by freshness (2 days for news, up to 45 days for events), deduplicated by link and title, and capped per section to keep prompts short.
3. **Summarize.** Each section is sent to a GLM model through the [BigModel](https://open.bigmodel.cn) API in a separate call, with strict rules: write in English, translate foreign titles, use only the supplied data, never guess dates.
4. **Deliver.** The Markdown output is converted to styled HTML and sent through the [Resend](https://resend.com) API. Hard-coded official links are appended below the AI text.

## Design decisions

- **One LLM call per section** instead of one giant prompt. Early versions produced truncated or badly formatted emails; short, focused calls fixed both problems.
- **Resilience first.** A feed that is down, blocked or renamed is skipped with a warning. If the model fails for a section, the email shows the raw list of links instead. Empty model answers (a known issue with reasoning models) are detected and retried.
- **No hallucinated links.** Every link in the AI-written text comes from the collected data, and the "where to look" section is written by hand.
- **Date handling.** Dates on the university site appear in two different formats; the scraper parses both and passes an explicit `date:` field to the model, so the model never has to guess.
- **Multilingual by design.** Queries are written in the language of each region, and the model translates results into English.
- **Zero infrastructure.** Scheduling, execution and secrets are all handled by GitHub Actions.

## Tech stack

Python 3.12 · `requests` · `feedparser` · `markdown` · `python-dotenv` · BigModel (GLM) API · Resend API · GitHub Actions

## Getting started

### Prerequisites

- Python 3.10+
- A [BigModel](https://open.bigmodel.cn) API key
- A [Resend](https://resend.com) API key (free tier is enough). With the default sender `onboarding@resend.dev`, emails can only be sent to the address of your Resend account.

### Run it locally

```bash
git clone https://github.com/EUSTACHEH90/NewsAI.git
cd NewsAI

python -m venv .venv
# Windows (PowerShell): .venv\Scripts\Activate.ps1
# macOS / Linux:        source .venv/bin/activate

python -m pip install -r requirements.txt

cp .env.example .env      # then edit .env with your own keys
python briefing.py
```

> On locked-down Windows machines where `pip.exe` is blocked, `python -m pip` works as shown above.

### Deploy the daily run on GitHub Actions

1. Push the repository to GitHub.
2. Go to **Settings → Secrets and variables → Actions** and add three repository secrets: `BIGMODEL_API_KEY`, `RESEND_API_KEY`, `MAIL_TO`.
3. Open the **Actions** tab, select **Briefing quotidien**, and click **Run workflow** to test it.
4. From then on it runs every day. The schedule is set in `.github/workflows/briefing.yml`:

```yaml
schedule:
  - cron: "10 0 * * *"   # 00:10 UTC = 08:10 in Zhengzhou (UTC+8)
```

GitHub cron uses **UTC** and runs can be delayed by a few minutes. Adjust the hour for your time zone.

## Configuration

Environment variables (`.env` locally, repository secrets on GitHub):

| Variable | Required | Description |
|---|---|---|
| `BIGMODEL_API_KEY` | yes | BigModel API key |
| `BIGMODEL_MODEL` | no | Model name, default `glm-4-flash`. Check your BigModel console for available models |
| `RESEND_API_KEY` | yes | Resend API key |
| `MAIL_TO` | yes | Recipient address |

Settings at the top of `briefing.py`:

| Setting | Purpose |
|---|---|
| `UNIVERSITY_EN`, `UNIVERSITY_ZH`, `SCHOOL_ZH`, `CITIES_ZH`, `CITIES_EN` | Your university, school and city, used in the prompts and local searches |
| `SOURCES` / `SEARCHES` | Add or remove RSS feeds and targeted searches (type, region, query, language, maximum age) |
| `UNIVERSITY_PAGES` | Career-centre and news pages to read directly |
| `LIENS` / `LOCAL_SEARCHES` | The hard-coded links shown at the bottom of the email |
| `MAX_NEWS_PER_GROUP`, `MAX_OPPS_PER_GROUP`, `MAX_UNIVERSITY_ITEMS` | Length of each section |

To adapt the project to **your own university**, change the five identity settings, then edit `UNIVERSITY_PAGES` to point to your school's announcement pages.

## Project structure

```
.
├── briefing.py                  # collection, summarization, email delivery
├── requirements.txt
├── .env.example                 # template for local secrets
└── .github/workflows/
    └── briefing.yml             # daily schedule on GitHub Actions
```

## Limitations

- News searches return **articles about** internships and events, not the official postings. This is why the email ends with direct links to the official platforms. Always confirm deadlines on the official page.
- Many opportunities in China are only published on closed platforms or WeChat official accounts, which a script cannot read.
- Feeds and websites change. Some sources may need updating over time; the script logs a warning for each source it cannot read.
- The university pages are read with a lightweight HTML parser. If the site layout changes, that section may come back empty until the parser is adjusted.
- Reading Chinese university sites from GitHub's servers (outside China) can be slow or blocked. The script then continues without that section.
- Summaries are generated by an LLM and can contain mistakes. Use the links to check the source.

## Roadmap

- Per-user keyword filters (for example "NLP", "reverse engineering")
- Deduplicate across days so the same announcement is not repeated
- Language option for the email (English / French / Chinese)
- Unit tests for the date parser and the university scraper
- Optional delivery through Telegram or WeChat

## What this project demonstrates

API integration (LLM and email), web scraping and RSS ingestion, multilingual text processing, prompt design with guardrails against hallucination, defensive error handling and fallbacks, secrets management, and CI/CD-style automation with GitHub Actions.

## Author

Eustache HEMA, Master's student in AI & Big Data, Henan University of Technology.
[LinkedIn](https://www.linkedin.com/in/eustache-hema-24a080253?utm_source=share_via&utm_content=profile&utm_medium=member_android) · [GitHub](https://github.com/EUSTACHEH90) · eustachehema119@gmail.com

## License

Released under the MIT License. See `LICENSE` (add one with GitHub: *Add file → Create new file → LICENSE → Choose a license template*).