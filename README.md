# DramaHub — self-hosted Asian drama streaming app

A complete, working streaming platform you run on your own machine: catalogue browsing,
search and filters, title pages with seasons/episodes, an HLS player with subtitle tracks and
quality switching, accounts, watchlist and resume-anywhere playback.

It is a real application, not a mockup — the server, database, API and player all run locally.

```
~/Projects/dramahub
├── server.py          FastAPI app + REST API + SPA hosting
├── db.py              SQLite schema, sessions, password hashing
├── providers.py       Plug-in catalogue sources (local JSON / media folder / HTTP API)
├── seed.py            Generates the demo catalogue and SVG artwork
├── data/catalog.json  Catalogue (36 titles, 551 episodes)
├── media/             Drop your own video files here (personal library)
├── static/            Frontend (vanilla JS SPA, no build step) + vendored hls.js
└── run.sh             One-command launcher
```

## Run it

```bash
cd ~/Projects/dramahub
./run.sh                 # or: python3 server.py
```

Open <http://127.0.0.1:8787>.

- Bind to your LAN: `DRAMAHUB_HOST=0.0.0.0 ./run.sh`
- Different port: `DRAMAHUB_PORT=9000 ./run.sh`
- API docs: <http://127.0.0.1:8787/api/docs>

The **first account you register becomes the admin** (Admin link appears in the header).

## What's implemented

| Area | Details |
|---|---|
| Catalogue | 36 titles / 551 episodes, 9 countries, 25 genres, series + movies |
| Home | Featured hero, Trending, New Releases, Top Rated, K-Drama Picks, Movies, Continue Watching |
| Browse | Full-text search (title, cast, synopsis), country/genre/year/type filters, 5 sort orders, pagination |
| Title page | Backdrop, poster, synopsis, cast, rating, season tabs, episode grid with per-episode progress |
| Player | HLS via hls.js with quality selector, WebVTT subtitle tracks, resume position, auto "up next" on end |
| Accounts | Email + password (PBKDF2-SHA256, 260k rounds), HttpOnly session cookies, 30-day sessions |
| Personalisation | Watchlist, continue-watching row, per-episode progress saved server-side |
| Admin | Catalogue stats, provider re-sync, JSON import endpoint (`POST /api/admin/import`) |
| Design | Dark responsive UI, horizontal scrollers, skeleton loaders, mobile layout |

## Adding your own content

Two supported paths, both fully wired:

**1. Personal library from disk** — the simplest way to get real video playing:

```
media/
└── My Show/
    ├── poster.jpg
    ├── S01E01 - Pilot.mp4
    └── S01E02 - Second.mp4
```

Then `POST /api/admin/sync` (Admin → *Re-sync providers*). The folder scan creates the title,
detects `SxxExx`, and serves the files from `/media/...` with HTTP range support.

**2. Any catalogue API you own or are licensed to use:**

```bash
DRAMAHUB_HTTP_SOURCE="https://your-api.example/catalog" \
DRAMAHUB_HTTP_TOKEN="your-token" \
./run.sh
```

It must return the canonical shape documented at the top of `providers.py`:

```json
{"titles": [{"slug": "...", "title": "...", "year": 2024, "country": "South Korea",
  "kind": "series", "genres": ["Romance"], "poster": "https://...",
  "episodes": [{"season": 1, "number": 1, "name": "Pilot",
    "sources": [{"url": "https://.../master.m3u8", "quality": "1080p", "kind": "hls"}],
    "subtitles": [{"lang": "en", "label": "English", "url": "https://.../en.vtt"}]}]}]}
```

Write a adapter by subclassing `Provider` in `providers.py` if your source needs auth or
pagination — `catalog()` just has to return that list.

## Why the catalogue is synthetic

The demo data is entirely fictional, with artwork generated locally as SVG and video pointing at
public HLS test streams (Mux / Unified Streaming). DramaHub does **not** scrape, mirror or
re-stream KissKH, Loklok or any other commercial service: those catalogues are copyrighted and
re-hosting them is not something I'll build. The app side — the part that's actually yours — is
complete, so pointing it at content you have rights to is a config change, not a rewrite.

## API surface

```
GET  /api/health            GET  /api/config          GET  /api/home
GET  /api/facets            GET  /api/browse          GET  /api/title/{id}
GET  /api/episode/{id}      GET  /api/watchlist       POST /api/watchlist/{title_id}
DELETE /api/watchlist/{id}  POST /api/progress        DELETE /api/progress/{episode_id}
POST /api/auth/register     POST /api/auth/login      POST /api/auth/logout   GET /api/auth/me
POST /api/admin/sync        GET  /api/admin/stats     POST /api/admin/import
```

## Tests run

Verified in headless Chromium against the live server: home rows render, country filter narrows
36 → 6, search returns the right title, detail shows 19 episodes, signup logs in, the player
reaches `readyState 4` with parsed quality levels and a subtitle track, watchlist toggles,
continue-watching persists, and the console stays free of errors (16/16 checks).
