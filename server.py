"""DramaHub - self-hosted K-drama / Asian drama streaming web app.

Run:  python3 server.py      (http://127.0.0.1:8787)
"""
from __future__ import annotations

import json
import os
import sqlite3
import time
from typing import Any

from fastapi import Cookie, Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import db
from providers import all_providers

BASE = os.path.dirname(os.path.abspath(__file__))
STATIC = os.path.join(BASE, "static")
MEDIA = os.path.join(BASE, "media")
COOKIE = "dh_session"

app = FastAPI(title="DramaHub", docs_url="/api/docs", openapi_url="/api/openapi.json")


# ------------------------------------------------------------------ auth helpers
def current_user(session: str | None = Cookie(default=None, alias=COOKIE)):
    if not session:
        return None
    with db.get_db() as conn:
        return db.user_from_token(conn, session)


def require_user(user=Depends(current_user)):
    if not user:
        raise HTTPException(status_code=401, detail="Sign in required")
    return user


def require_admin(user=Depends(require_user)):
    if not user.get("is_admin"):
        raise HTTPException(status_code=403, detail="Admin only")
    return user


class Credentials(BaseModel):
    email: str = Field(min_length=3, max_length=190)
    password: str = Field(min_length=6, max_length=200)
    name: str = Field(default="", max_length=80)


class ProgressIn(BaseModel):
    episode_id: int
    position: float = 0
    duration: float = 0


# ------------------------------------------------------------------ catalogue import
def import_catalog(payload: list[dict], provider: str) -> dict:
    added = updated = episodes = 0
    with db.get_db() as conn:
        for item in payload:
            slug = item.get("slug") or "".join(
                c.lower() if c.isalnum() else "-" for c in item["title"]
            ).strip("-")
            row = conn.execute("SELECT id FROM titles WHERE slug = ?", (slug,)).fetchone()
            fields = (
                item.get("title", slug),
                item.get("original_title", ""),
                item.get("synopsis", ""),
                item.get("poster", ""),
                item.get("backdrop", "") or item.get("poster", ""),
                item.get("year"),
                item.get("country", ""),
                item.get("kind", "series"),
                item.get("status", ""),
                json.dumps(item.get("genres", [])),
                json.dumps(item.get("people", [])),
                float(item.get("rating") or 0),
                item.get("trailer", ""),
                provider,
                str(item.get("provider_ref", "")),
                1 if item.get("featured") else 0,
                time.strftime("%Y-%m-%dT%H:%M:%S"),
            )
            if row:
                title_id = row["id"]
                conn.execute(
                    "UPDATE titles SET title=?, original_title=?, synopsis=?, poster=?, backdrop=?,"
                    " year=?, country=?, kind=?, status=?, genres=?, people=?, rating=?, trailer=?,"
                    " provider=?, provider_ref=?, featured=?, created_at=? WHERE id=?",
                    (*fields, title_id),
                )
                updated += 1
            else:
                cur = conn.execute(
                    "INSERT INTO titles (slug, title, original_title, synopsis, poster, backdrop,"
                    " year, country, kind, status, genres, people, rating, trailer, provider,"
                    " provider_ref, featured, created_at)"
                    " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (slug, *fields),
                )
                title_id = cur.lastrowid
                added += 1

            for ep in item.get("episodes", []):
                season = int(ep.get("season") or 1)
                number = int(ep.get("number") or 1)
                conn.execute(
                    "INSERT INTO episodes (title_id, season, number, name, runtime, air_date, provider_ref)"
                    " VALUES (?,?,?,?,?,?,?)"
                    " ON CONFLICT(title_id, season, number) DO UPDATE SET"
                    " name=excluded.name, runtime=excluded.runtime, air_date=excluded.air_date,"
                    " provider_ref=excluded.provider_ref",
                    (
                        title_id,
                        season,
                        number,
                        ep.get("name", ""),
                        int(ep.get("runtime") or 0),
                        ep.get("air_date", ""),
                        str(ep.get("provider_ref", "")),
                    ),
                )
                ep_row = conn.execute(
                    "SELECT id FROM episodes WHERE title_id=? AND season=? AND number=?",
                    (title_id, season, number),
                ).fetchone()
                episode_id = ep_row["id"]
                episodes += 1
                conn.execute("DELETE FROM sources WHERE episode_id=?", (episode_id,))
                conn.execute("DELETE FROM subtitles WHERE episode_id=?", (episode_id,))
                for src in ep.get("sources", []):
                    conn.execute(
                        "INSERT INTO sources (episode_id, label, quality, url, kind) VALUES (?,?,?,?,?)",
                        (
                            episode_id,
                            src.get("label", "auto"),
                            src.get("quality", "720p"),
                            src["url"],
                            src.get("kind", "hls"),
                        ),
                    )
                for sub in ep.get("subtitles", []):
                    conn.execute(
                        "INSERT INTO subtitles (episode_id, lang, label, url) VALUES (?,?,?,?)",
                        (
                            episode_id,
                            sub.get("lang", "en"),
                            sub.get("label", sub.get("lang", "en").upper()),
                            sub["url"],
                        ),
                    )
    return {"titles_added": added, "titles_updated": updated, "episodes": episodes}


def sync_providers() -> list[dict]:
    report = []
    for provider in all_providers():
        info = provider.describe()
        if not info.get("enabled", True):
            report.append({**info, "imported": 0})
            continue
        try:
            items = provider.catalog()
            result = import_catalog(items, provider.name)
            report.append({**info, "imported": result["titles_added"] + result["titles_updated"]})
        except Exception as exc:  # noqa: BLE001 - surfaced to the operator
            report.append({**info, "error": str(exc), "imported": 0})
    return report


# ------------------------------------------------------------------ startup
@app.on_event("startup")
def startup() -> None:
    db.init_db()
    with db.get_db() as conn:
        n = conn.execute("SELECT COUNT(*) AS c FROM titles").fetchone()["c"]
    if n == 0:
        sync_providers()


@app.get("/api/health")
def health():
    with db.get_db() as conn:
        titles = conn.execute("SELECT COUNT(*) c FROM titles").fetchone()["c"]
        eps = conn.execute("SELECT COUNT(*) c FROM episodes").fetchone()["c"]
    return {"ok": True, "titles": titles, "episodes": eps, "time": int(time.time())}


@app.get("/api/config")
def config():
    return {
        "name": "DramaHub",
        "providers": [p.describe() for p in all_providers()],
        "signed_in": False,
    }


@app.get("/api/home")
def home(user=Depends(current_user)):
    with db.get_db() as conn:
        base = (
            "SELECT t.*, (SELECT COUNT(*) FROM episodes e WHERE e.title_id=t.id) AS ep_count,"
            " (SELECT COUNT(*) FROM watchlist w WHERE w.title_id=t.id) AS saves FROM titles t"
        )

        def rows(sql: str, params: tuple = (), limit: int = 20):
            return [db.title_to_card(r) for r in conn.execute(sql + f" LIMIT {limit}", params)]

        featured = rows(base + " WHERE t.featured=1 ORDER BY t.rating DESC", limit=6)
        trending = rows(base + " ORDER BY saves DESC, t.rating DESC")
        newest = rows(base + " ORDER BY t.year DESC, t.id DESC")
        top = rows(base + " WHERE t.rating >= 8.4 ORDER BY t.rating DESC")
        korean = rows(base + " WHERE t.country='South Korea' ORDER BY t.rating DESC", limit=12)
        movies = rows(base + " WHERE t.kind='movie' ORDER BY t.year DESC", limit=12)
        continue_watching = []
        if user:
            for r in conn.execute(
                "SELECT p.position, p.duration, p.updated_at, e.id AS episode_id, e.number,"
                " e.season, t.* , (SELECT COUNT(*) FROM episodes e2 WHERE e2.title_id=t.id) AS ep_count"
                " FROM progress p JOIN episodes e ON e.id=p.episode_id"
                " JOIN titles t ON t.id=e.title_id WHERE p.user_id=?"
                " ORDER BY p.updated_at DESC LIMIT 10",
                (user["id"],),
            ):
                card = db.title_to_card(r)
                pct = int(100 * (r["position"] / r["duration"])) if r["duration"] else 0
                card.update(
                    {"episode_id": r["episode_id"], "episode": r["number"], "progress": min(pct, 99)}
                )
                continue_watching.append(card)

    return {
        "featured": featured,
        "rows": [
            {"title": "Continue Watching", "kind": "progress", "items": continue_watching},
            {"title": "Trending Now", "items": trending},
            {"title": "New Releases", "items": newest},
            {"title": "Top Rated", "items": top},
            {"title": "K-Drama Picks", "items": korean},
            {"title": "Movies", "items": movies},
        ],
    }


@app.get("/api/facets")
def facets():
    with db.get_db() as conn:
        countries = [r["country"] for r in conn.execute(
            "SELECT DISTINCT country FROM titles WHERE country<>'' ORDER BY country")]
        years = [r["year"] for r in conn.execute(
            "SELECT DISTINCT year FROM titles WHERE year IS NOT NULL ORDER BY year DESC")]
        genres: set[str] = set()
        for r in conn.execute("SELECT genres FROM titles"):
            try:
                genres.update(json.loads(r["genres"] or "[]"))
            except json.JSONDecodeError:
                pass
    return {"countries": countries, "years": years, "genres": sorted(genres)}


@app.get("/api/browse")
def browse(
    q: str = "",
    country: str = "",
    genre: str = "",
    kind: str = "",
    year: int | None = None,
    sort: str = "newest",
    page: int = Query(default=1, ge=1),
    per_page: int = Query(default=24, ge=1, le=60),
):
    where, params = ["1=1"], []
    if q:
        where.append("(t.title LIKE ? OR t.original_title LIKE ? OR t.people LIKE ? OR t.synopsis LIKE ?)")
        params += [f"%{q}%"] * 4
    if country:
        where.append("t.country = ?")
        params.append(country)
    if genre:
        where.append("t.genres LIKE ?")
        params.append(f'%"{genre}"%')
    if kind:
        where.append("t.kind = ?")
        params.append(kind)
    if year:
        where.append("t.year = ?")
        params.append(year)

    order = {
        "newest": "t.year DESC, t.id DESC",
        "oldest": "t.year ASC, t.id ASC",
        "rating": "t.rating DESC",
        "title": "t.title ASC",
        "popular": "(SELECT COUNT(*) FROM watchlist w WHERE w.title_id=t.id) DESC, t.rating DESC",
    }.get(sort, "t.year DESC, t.id DESC")

    clause = " AND ".join(where)
    with db.get_db() as conn:
        total = conn.execute(f"SELECT COUNT(*) c FROM titles t WHERE {clause}", params).fetchone()["c"]
        rows = conn.execute(
            "SELECT t.*, (SELECT COUNT(*) FROM episodes e WHERE e.title_id=t.id) AS ep_count,"
            " (SELECT COUNT(*) FROM watchlist w WHERE w.title_id=t.id) AS saves"
            f" FROM titles t WHERE {clause} ORDER BY {order} LIMIT ? OFFSET ?",
            (*params, per_page, (page - 1) * per_page),
        ).fetchall()
    return {
        "items": [db.title_to_card(r) for r in rows],
        "total": total,
        "page": page,
        "per_page": per_page,
        "pages": max(1, (total + per_page - 1) // per_page),
    }


@app.get("/api/title/{title_id}")
def title_detail(title_id: int, user=Depends(current_user)):
    with db.get_db() as conn:
        row = conn.execute("SELECT * FROM titles WHERE id=?", (title_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Title not found")
        eps = conn.execute(
            "SELECT id, season, number, name, runtime, air_date FROM episodes"
            " WHERE title_id=? ORDER BY season, number",
            (title_id,),
        ).fetchall()
        saved = bool(
            user
            and conn.execute(
                "SELECT 1 FROM watchlist WHERE user_id=? AND title_id=?", (user["id"], title_id)
            ).fetchone()
        )
        watched: dict[int, dict] = {}
        if user:
            for p in conn.execute(
                "SELECT episode_id, position, duration FROM progress WHERE user_id=?", (user["id"],)
            ):
                watched[p["episode_id"]] = {"position": p["position"], "duration": p["duration"]}

    episodes = []
    for ep in eps:
        prog = watched.get(ep["id"])
        episodes.append(
            {
                "id": ep["id"],
                "season": ep["season"],
                "number": ep["number"],
                "name": ep["name"],
                "runtime": ep["runtime"],
                "progress": int(100 * prog["position"] / prog["duration"])
                if prog and prog["duration"]
                else 0,
            }
        )
    seasons = sorted({e["season"] for e in episodes}) or [1]
    return {
        "id": row["id"],
        "slug": row["slug"],
        "title": row["title"],
        "original_title": row["original_title"],
        "synopsis": row["synopsis"],
        "poster": row["poster"],
        "backdrop": row["backdrop"] or row["poster"],
        "year": row["year"],
        "country": row["country"],
        "kind": row["kind"],
        "status": row["status"],
        "genres": json.loads(row["genres"] or "[]"),
        "people": json.loads(row["people"] or "[]"),
        "rating": row["rating"],
        "provider": row["provider"],
        "saved": saved,
        "episodes": episodes,
        "seasons": seasons,
    }


@app.get("/api/episode/{episode_id}")
def episode(episode_id: int, user=Depends(current_user)):
    with db.get_db() as conn:
        ep = conn.execute(
            "SELECT e.*, t.id AS title_id, t.title, t.poster, t.backdrop FROM episodes e"
            " JOIN titles t ON t.id=e.title_id WHERE e.id=?",
            (episode_id,),
        ).fetchone()
        if not ep:
            raise HTTPException(404, "Episode not found")
        sources = [
            {"url": r["url"], "quality": r["quality"], "kind": r["kind"], "label": r["label"]}
            for r in conn.execute("SELECT * FROM sources WHERE episode_id=?", (episode_id,))
        ]
        subs = [
            {"lang": r["lang"], "label": r["label"], "url": r["url"]}
            for r in conn.execute("SELECT * FROM subtitles WHERE episode_id=?", (episode_id,))
        ]
        siblings = conn.execute(
            "SELECT id, season, number, name FROM episodes WHERE title_id=? ORDER BY season, number",
            (ep["title_id"],),
        ).fetchall()
        resume = None
        if user:
            row = conn.execute(
                "SELECT position, duration FROM progress WHERE user_id=? AND episode_id=?",
                (user["id"], episode_id),
            ).fetchone()
            if row:
                resume = {"position": row["position"], "duration": row["duration"]}
    return {
        "id": ep["id"],
        "title_id": ep["title_id"],
        "title": ep["title"],
        "poster": ep["poster"],
        "backdrop": ep["backdrop"],
        "season": ep["season"],
        "number": ep["number"],
        "name": ep["name"],
        "runtime": ep["runtime"],
        "sources": sources,
        "subtitles": subs,
        "resume": resume,
        "siblings": [dict(s) for s in siblings],
    }


# ------------------------------------------------------------------ auth
@app.post("/api/auth/register")
def register(payload: Credentials, response: Response):
    email = payload.email.strip().lower()
    with db.get_db() as conn:
        if conn.execute("SELECT 1 FROM users WHERE email=?", (email,)).fetchone():
            raise HTTPException(409, "That email is already registered")
        first = conn.execute("SELECT COUNT(*) c FROM users").fetchone()["c"] == 0
        cur = conn.execute(
            "INSERT INTO users (email, name, pw_hash, is_admin, created_at) VALUES (?,?,?,?,?)",
            (
                email,
                payload.name.strip() or email.split("@")[0],
                db.hash_password(payload.password),
                1 if first else 0,
                time.strftime("%Y-%m-%dT%H:%M:%S"),
            ),
        )
        token = db.create_session(conn, cur.lastrowid)
        user = {"id": cur.lastrowid, "email": email, "name": payload.name or email.split("@")[0],
                "is_admin": 1 if first else 0}
    response.set_cookie(COOKIE, token, httponly=True, samesite="lax", max_age=db.SESSION_TTL)
    return {"user": user}


@app.post("/api/auth/login")
def login(payload: Credentials, response: Response):
    email = payload.email.strip().lower()
    with db.get_db() as conn:
        row = conn.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
        if not row or not db.verify_password(payload.password, row["pw_hash"]):
            raise HTTPException(401, "Wrong email or password")
        token = db.create_session(conn, row["id"])
        user = {"id": row["id"], "email": row["email"], "name": row["name"], "is_admin": row["is_admin"]}
    response.set_cookie(COOKIE, token, httponly=True, samesite="lax", max_age=db.SESSION_TTL)
    return {"user": user}


@app.post("/api/auth/logout")
def logout(response: Response, session: str | None = Cookie(default=None, alias=COOKIE)):
    if session:
        with db.get_db() as conn:
            conn.execute("DELETE FROM sessions WHERE token=?", (session,))
    response.delete_cookie(COOKIE)
    return {"ok": True}


@app.get("/api/auth/me")
def me(user=Depends(current_user)):
    return {"user": user}


# ------------------------------------------------------------------ watchlist
@app.get("/api/watchlist")
def get_watchlist(user=Depends(require_user)):
    with db.get_db() as conn:
        rows = conn.execute(
            "SELECT t.*, (SELECT COUNT(*) FROM episodes e WHERE e.title_id=t.id) AS ep_count"
            " FROM watchlist w JOIN titles t ON t.id=w.title_id WHERE w.user_id=?"
            " ORDER BY w.added_at DESC",
            (user["id"],),
        ).fetchall()
    return {"items": [db.title_to_card(r) for r in rows]}


@app.post("/api/watchlist/{title_id}")
def add_watchlist(title_id: int, user=Depends(require_user)):
    with db.get_db() as conn:
        if not conn.execute("SELECT 1 FROM titles WHERE id=?", (title_id,)).fetchone():
            raise HTTPException(404, "Title not found")
        conn.execute(
            "INSERT OR IGNORE INTO watchlist (user_id, title_id, added_at) VALUES (?,?,?)",
            (user["id"], title_id, time.strftime("%Y-%m-%dT%H:%M:%S")),
        )
    return {"saved": True}


@app.delete("/api/watchlist/{title_id}")
def remove_watchlist(title_id: int, user=Depends(require_user)):
    with db.get_db() as conn:
        conn.execute("DELETE FROM watchlist WHERE user_id=? AND title_id=?", (user["id"], title_id))
    return {"saved": False}


# ------------------------------------------------------------------ progress
@app.post("/api/progress")
def save_progress(payload: ProgressIn, user=Depends(current_user)):
    if not user:
        return {"ok": False, "reason": "anonymous"}
    if not (0 <= payload.position <= 60 * 60 * 6):
        raise HTTPException(400, "Bad position")
    with db.get_db() as conn:
        conn.execute(
            "INSERT INTO progress (user_id, episode_id, position, duration, updated_at)"
            " VALUES (?,?,?,?,?) ON CONFLICT(user_id, episode_id) DO UPDATE SET"
            " position=excluded.position, duration=excluded.duration, updated_at=excluded.updated_at",
            (user["id"], payload.episode_id, payload.position, payload.duration, time.time()),
        )
    return {"ok": True}


@app.delete("/api/progress/{episode_id}")
def clear_progress(episode_id: int, user=Depends(require_user)):
    with db.get_db() as conn:
        conn.execute(
            "DELETE FROM progress WHERE user_id=? AND episode_id=?", (user["id"], episode_id)
        )
    return {"ok": True}


# ------------------------------------------------------------------ admin
@app.post("/api/admin/sync")
def admin_sync(_=Depends(require_admin)):
    return {"providers": sync_providers()}


@app.get("/api/admin/stats")
def admin_stats(_=Depends(require_admin)):
    with db.get_db() as conn:
        counts = {
            table: conn.execute(f"SELECT COUNT(*) c FROM {table}").fetchone()["c"]
            for table in ("titles", "episodes", "users", "watchlist")
        }
        by_country = [
            {"country": r["country"], "titles": r["c"]}
            for r in conn.execute(
                "SELECT country, COUNT(*) c FROM titles GROUP BY country ORDER BY c DESC"
            )
        ]
    return {"counts": counts, "by_country": by_country}


@app.post("/api/admin/import")
async def admin_import(request: Request, _=Depends(require_admin)):
    payload = await request.json()
    items = payload.get("titles", payload) if isinstance(payload, dict) else payload
    if not isinstance(items, list):
        raise HTTPException(400, "Expected a list of titles")
    return import_catalog(items, "manual")


# ------------------------------------------------------------------ static app
@app.get("/media/{path:path}")
def media_file(path: str):
    return _serve(MEDIA, path)


@app.get("/")
def index():
    return FileResponse(os.path.join(STATIC, "index.html"))


def _serve(root: str, path: str):
    target = os.path.realpath(os.path.join(root, path))
    if not target.startswith(os.path.realpath(root)) or not os.path.isfile(target):
        raise HTTPException(404, "Not found")
    return FileResponse(target)


app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.exception_handler(404)
def spa_fallback(request: Request, exc):
    if request.url.path.startswith(("/api", "/static", "/media")):
        return JSONResponse({"detail": "Not found"}, status_code=404)
    return FileResponse(os.path.join(STATIC, "index.html"))


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "server:app",
        host=os.environ.get("DRAMAHUB_HOST", "127.0.0.1"),
        port=int(os.environ.get("DRAMAHUB_PORT", "8787")),
        reload=False,
    )
