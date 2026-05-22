import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = BASE_DIR / "data"
RAW_DIR = DATA_DIR / "raw"
REPORTS_DIR = DATA_DIR / "reports"

RAW_DIR.mkdir(parents=True, exist_ok=True)
REPORTS_DIR.mkdir(parents=True, exist_ok=True)

REPORT_VERSION_PREFIX = "report"

SETTINGS_FILE = BASE_DIR / ".env"

# Load backend-local settings from the gitignored .env file.
load_dotenv(SETTINGS_FILE)


def _get_setting(name: str, default: str = "") -> str:
	value = os.getenv(name)
	if value is None:
		return default
	value = value.strip()
	return value or default


def _get_int_setting(name: str, default: int) -> int:
	value = os.getenv(name)
	if value is None or not value.strip():
		return default
	return int(value)

# LLM settings. The analysis pipeline requires a working DeepSeek/OpenAI-compatible endpoint.
OPENAI_API_KEY: str = (
	_get_setting("OPENAI_API_KEY")
	or _get_setting("DEEPSEEK_API_KEY")
)
_base_url = _get_setting("OPENAI_BASE_URL", "https://api.deepseek.com").rstrip("/")
if _base_url.endswith("/anthropic"):
	_base_url = _base_url[: -len("/anthropic")]

OPENAI_BASE_URL: str = _base_url
OPENAI_MODEL: str = _get_setting("OPENAI_MODEL", "deepseek-v4-pro")

MYSQL_HOST: str = _get_setting("MYSQL_HOST")
MYSQL_PORT: int = _get_int_setting("MYSQL_PORT", 3306)
MYSQL_DATABASE: str = _get_setting("MYSQL_DATABASE")
MYSQL_USER: str = _get_setting("MYSQL_USER")
MYSQL_PASSWORD: str = _get_setting("MYSQL_PASSWORD")
MYSQL_TABLE_ANALYSIS_POST_DATA: str = _get_setting("MYSQL_TABLE_ANALYSIS_POST_DATA", "analysis_post_data")
