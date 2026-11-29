import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
SEARCHES_DIR = DATA_DIR / "searches"
PDFS_DIR = DATA_DIR / "pdfs"
TEXT_DIR = DATA_DIR / "text"
SUMMARIES_DIR = DATA_DIR / "summaries"
RUNS_DIR = DATA_DIR / "runs"

# Reads PROJECT_ROOT/.env (if it exists) into environment variables.
load_dotenv(PROJECT_ROOT / ".env")

GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
GROQ_MODEL = os.getenv("GROQ_MODEL", "")
