import os

from dotenv import load_dotenv

load_dotenv()

# how many days back to search for papers
DAYS_BACK = 7

# cap results per keyword search; generous because claude_screen.py filters out the extras
MAX_RESULTS_PER_KEYWORD = 50

# file listing search keywords, one per line
KEYWORDS_FILE = "keywords.txt"

# file listing author names to track, one per line
AUTHORS_FILE = "authors.txt"

# file listing accepted publication venues, one per line
VENUES_FILE = "paper_venues.txt"

# Semantic Scholar API key is optional for low request volume
S2_API_KEY = os.environ.get("S2_API_KEY")

# OpenAlex doesn't require a key, but including a contact email gets faster,
# more reliable service ("polite pool")
OPENALEX_MAILTO = os.environ.get("OPENALEX_MAILTO")

# OpenAlex now meters requests: without a key, the free daily budget is shared by everyone on the
# same IP (GitHub Actions runners included). Free keys: https://help.openalex.org/api/authentication/
OPENALEX_API_KEY = os.environ.get("OPENALEX_API_KEY")

# Claude API key for claude_screen.py; screening is skipped (all papers sent) when unset
ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY")

# email settings (used once send_email.py is built)
SMTP_HOST = os.environ.get("SMTP_HOST")
SMTP_PORT = os.environ.get("SMTP_PORT")
SMTP_USER = os.environ.get("SMTP_USER")
SMTP_PASS = os.environ.get("SMTP_PASS")
EMAIL_TO = os.environ.get("EMAIL_TO")
