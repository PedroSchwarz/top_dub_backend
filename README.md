# top_dub

Personal FastAPI backend for planning a move to Dublin:

- `GET /rentals/search` scrapes MyHome.ie and ranks listings by **value + location + reviews + perks**.
- `GET /jobs/search` searches LinkedIn's public job feed (plus Jooble if you add a key) and returns pre-filled
  search links for Indeed, IrishJobs, Jobs.ie and Glassdoor.
- `GET /news` merges the latest Irish headlines from RTÉ, The Irish Times, the Irish Independent, TheJournal.ie,
  the Irish Examiner and Dublin Live, newest first, optionally only Dublin stories.
- `GET /places` ranks a curated list of places to visit in Dublin or all of Ireland, with summaries and photos from
  Wikipedia.

## Run

Requires [uv](https://docs.astral.sh/uv/) (`brew install uv`). It installs Python 3.14 and every dependency for you.

```bash
make install     # uv sync
make dev         # auto-reloading server at http://localhost:8000; interactive docs at /docs
make test        # pytest
make lint        # ruff check + format check
make docker      # or run it in Docker: docker compose up --build
```

Without `make`, use `uv run fastapi dev app/main.py`, `uv run pytest`, etc.

Optional settings: copy `.env.example` to `.env` and fill in what you need.

| Var | Effect |
|---|---|
| `TOPDUB_CONTACT_EMAIL` | Added to the User-Agent for OpenStreetMap services (their usage policy asks for it) |
| `TOPDUB_GOOGLE_PLACES_API_KEY` | Enables the reviews score (Google rating of the letting agent) |
| `TOPDUB_JOOBLE_API_KEY` | Enables Jooble results (free key: https://jooble.org/api/about) |
| `TOPDUB_REQUEST_DELAY` | Seconds between requests to the same site (default 1.0) |
| `TOPDUB_NEWS_TTL` | Seconds news feeds are cached (default 600) |

## Stack

Python 3.14 · uv · FastAPI · Pydantic v2 + pydantic-settings · httpx · BeautifulSoup · pytest · ruff · Docker

## Examples

```bash
# 1–2 bed under €2,500, ranked for a commute to Grand Canal Dock, must have parking
curl 'localhost:8000/rentals/search?max_price=2500&min_beds=1&max_beds=2&target=Grand%20Canal%20Dock&must_have=parking'

# Care more about price than anything else
curl 'localhost:8000/rentals/search?max_price=2200&w_value=0.6&w_location=0.3&w_perks=0.1'

# Dublin headlines mentioning the Luas
curl 'localhost:8000/news?scope=dublin&q=luas'

# Top nature spots in the whole country
curl 'localhost:8000/places?region=ireland&category=nature'

# Hybrid/remote mid-senior Python jobs from the last week, no "principal" roles
curl 'localhost:8000/jobs/search?q=python&workplace=hybrid&workplace=remote&posted_within=week&experience=mid_senior&exclude=principal'
```

## How rentals are scored

Each component is 0–1. The final score is the weighted mean over the components that have data.

- **value**: price compared with the median of same-bedroom listings in the results (0.5 = at median,
  1.0 = half the median). It needs at least 3 listings per bedroom count, so scrape more `pages` for better medians.
- **location**: distance from the listing's area to your `target` (default O'Connell Bridge), blended with how many
  Luas/DART/bus stops are within 1 km (OpenStreetMap). MyHome has no exact coordinates, so this is per locality.
- **reviews**: Bayesian-smoothed Google rating of the letting agent. Private landlords have no score.
- **perks**: keyword matches in the description (parking, balcony, bills included, pets allowed, etc.) plus BER rating.
  Negations like "no pets" are handled.

## News and places

- **News** comes from the publishers' public RSS/Atom feeds (no scraping), cached for 10 minutes
  (`TOPDUB_NEWS_TTL`). `scope=dublin` keeps stories whose headline, summary or section mentions Dublin, a postal
  district (D8) or a Dublin area (Tallaght, Swords, Luas...). `sources` shows each feed's status, and one failing feed
  doesn't fail the request.
- **Places** are hand-picked in `app/places/catalog.py` (Wikipedia title, category, region). Summary, photo and
  coordinates come from Wikipedia and Wikidata and are cached for a week. Places are ranked by how many Wikipedia
  language editions cover them, a proxy for international fame. `popularity` is that count relative to the most-covered
  place, and `distance_km` is measured from O'Connell Bridge. Categories: history, museum, nature, landmark,
  experience.

## Sources and limits

- **Daft.ie, Rent.ie, Indeed, IrishJobs and Jobs.ie block plain HTTP** with bot checks, so they're links only.
  MyHome.ie and LinkedIn's guest feed work without a browser.
- Responses are cached in `.cache/` (searches for 30 minutes; geocodes and transit stops for 30 days).
  The first search is slow (~1 s per listing page); repeats are fast.
- Scrapers depend on page structure. If MyHome changes its layout, `/rentals/search` returns a 502 explaining why.
- Keep volumes low: this is for personal use, and the sites' terms don't permit scraping.
