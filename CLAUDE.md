# CLAUDE.md

## Project
A Python script that searches Semantic Scholar for recent papers matching keywords, and emails a weekly digest via SMTP, automated with GitHub Actions.

## Stack
- Semantic Scholar API (no key required for low volume; support optional `S2_API_KEY` env var)
- `smtplib` + `email.mime` for sending
- GitHub Actions `schedule` trigger for automation
- Python 3.11+, only stdlib + `requests`

## File structure
```
paper_alert/
├── keywords.txt            # one keyword/phrase per line, user-edited
├── config.py                # constants: days_back, max_results_per_keyword, email addresses
├── fetch_papers.py          # Semantic Scholar API calls + date filtering
├── format_email.py          # builds HTML email body from paper list
├── send_email.py            # SMTP sending logic
├── main.py                  # orchestration entrypoint
├── requirements.txt
└── .github/workflows/weekly-digest.yml
```

## Module responsibilities

**config.py**
- `DAYS_BACK = 14`
- `MAX_RESULTS_PER_KEYWORD = 20`
- Reads secrets from env vars: `SMTP_USER`, `SMTP_PASS`, `SMTP_HOST`, `SMTP_PORT`, `EMAIL_TO`, `S2_API_KEY` (optional)
- No hardcoded credentials, ever.

**fetch_papers.py**
- `load_keywords(path) -> list[str]`: reads `keywords.txt`, strips blank lines/comments (`#`).
- `search_semantic_scholar(keyword, days_back) -> list[dict]`: hits `/graph/v1/paper/search` with `fields=title,url,publicationDate,authors`, sorts by date, filters results to `publicationDate >= today - days_back`.
- `dedupe_papers(papers) -> list[dict]`: dedupe by `paperId` or URL across keyword queries, merge matched keywords per paper.
- Handle rate limits (429) with backoff/retry.

**format_email.py**
- `build_html(papers: list[dict]) -> str`: groups by matched keyword or lists flat, each entry = title (linked), authors, published date.
- Keep it simple HTML (no external CSS dependencies) so it renders in any email client.
- Handle empty case ("No new papers this week") gracefully — don't fail silently.

**send_email.py**
- `send_email(subject: str, html_body: str)`: builds `MIMEMultipart`, connects via `smtplib.SMTP_SSL` or `starttls`, sends using `config.py` env vars.
- Raise clear errors on auth/connection failure — don't swallow exceptions.

**main.py**
- Sequence: `load_keywords` → `search_semantic_scholar` per keyword → `dedupe_papers` → `build_html` → `send_email`.
- Wrap in try/except that still sends a failure notification email or at minimum logs clearly to stdout (GitHub Actions captures logs).
- No CLI args needed; all config via `config.py`/env vars.

## GitHub Actions (.github/workflows/weekly-digest.yml)
- Trigger: `schedule` (weekly cron) + `workflow_dispatch` (manual test runs).
- Steps: checkout → setup-python → `pip install -r requirements.txt` → `python main.py`.
- Pass secrets (`SMTP_USER`, `SMTP_PASS`, `SMTP_HOST`, `SMTP_PORT`, `EMAIL_TO`) via `env:` sourced from GitHub repo Secrets — never commit them.

## Build order (do in this sequence)
1. `fetch_papers.py` — get keyword search + date filter working, print results to console.
2. `format_email.py` — build HTML string, print/save to a local file to eyeball it.
3. `send_email.py` — test sending to yourself using local env vars (`.env` file, gitignored).
4. `main.py` — wire the three together, run locally end-to-end.
5. Add `requirements.txt`, `.gitignore` (must ignore `.env`).
6. Add the GitHub Actions workflow, test via manual `workflow_dispatch` before trusting the cron schedule.

## Conventions
- Type-hint all function signatures.
- No hardcoded secrets or emails in source — env vars only.
- Keep each module independently testable (importable functions, no top-level side effects except in `main.py`).
- Log progress to stdout at each major step (keyword being searched, papers found, email sent) so GitHub Actions logs are useful for debugging.

## Syntax Requirements
- put a line space before every if/for/while/with block
- put a line space before every return statement