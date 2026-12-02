Sends a weekly email containing relevant, newly-published research papers given a set of keywords and a list of authors. 

## Keys and settings

Locally, put these in a `.env` file in the repo root (it is gitignored). For the weekly GitHub Actions run, add each one as a repository secret under Settings → Secrets and variables → Actions, using the same name.

```
SMTP_HOST=...
SMTP_PORT=...
SMTP_USER=...
SMTP_PASS=...
EMAIL_TO=...

# OpenAlex: a free key gives you your own daily budget. Without one, every request from your IP
# shares a small free budget that one digest run already exceeds. Get one at
# https://openalex.org/settings/api-key
OPENALEX_API_KEY=...

```

## Claude screening

`claude_screen.py` runs Claude Code (`claude -p`, Sonnet) on your Claude subscription to drop off-topic papers before the email goes out. If Claude Code is missing or fails, every paper is emailed instead.

- **Locally:** nothing to set up if `claude` is installed and logged in.
- **GitHub Actions:** run `claude setup-token` on your machine, then add the token it prints as a repository secret named `CLAUDE_CODE_OAUTH_TOKEN`. The workflow installs Claude Code itself. The token lasts a year and is tied to your subscription, so keep it private.

Don't also set `ANTHROPIC_API_KEY` in the workflow: Claude Code prefers an API key when one is present and would bill the API instead of your subscription.
