"""Settings, read from environment variables or a `.env` file (see `.env.example`)."""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", env_prefix="TOPDUB_", extra="ignore")

    cache_dir: Path = ROOT / ".cache"
    # Contact info is required by Nominatim's usage policy; set your own email.
    contact_email: str = ""
    # Seconds between requests to the same host, to stay polite.
    request_delay: float = 1.0
    # Search pages are cached this long; geocodes and transit data are cached for a month.
    search_ttl: int = 30 * 60
    # News feeds are re-read at most this often.
    news_ttl: int = 10 * 60
    google_places_api_key: str = ""
    jooble_api_key: str = ""
    jooble_api_url: str = "https://jooble.org/api/"


settings = Settings()

CACHE_DIR = settings.cache_dir
CONTACT_EMAIL = settings.contact_email
REQUEST_DELAY = settings.request_delay
SEARCH_TTL = settings.search_ttl
NEWS_TTL = settings.news_ttl
# Wikipedia summaries and photos for places change rarely.
PLACES_TTL = 7 * 24 * 3600
GEO_TTL = 30 * 24 * 3600
GOOGLE_PLACES_API_KEY = settings.google_places_api_key
JOOBLE_API_KEY = settings.jooble_api_key
JOOBLE_API_URL = settings.jooble_api_url

BROWSER_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36"
)
BOT_UA = f"top-dub/0.2 (personal rental research{'; ' + CONTACT_EMAIL if CONTACT_EMAIL else ''})"

# O'Connell Bridge, used when no commute target is given.
DEFAULT_TARGET = (53.3473, -6.2591)
