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

# Claude API key for claude_screen.py. Without it, screening is skipped and every paper is emailed.
# Create one in the Claude Console (https://platform.claude.com, API keys). A Claude Pro/Max
# subscription can't be used here: API usage is billed per token, separately from the subscription.
ANTHROPIC_API_KEY=...
```

After pulling changes that touch `requirements.txt`, reinstall dependencies: `pip install -r requirements.txt`.
