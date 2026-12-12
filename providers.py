"""Content providers.

A provider's only job is to hand the app a *canonical catalogue*: a list of
dicts shaped like:

    {
      "slug": "my-show",
      "title": "My Show",
      "year": 2024, "country": "South Korea", "kind": "series",
      "genres": ["Romance"], "people": ["Actor A"],
      "synopsis": "...", "poster": "https://...",
      "episodes": [
          {"season": 1, "number": 1, "name": "Pilot",
           "sources": [{"url": "...", "quality": "720p", "kind": "hls"}],
           "subtitles": [{"lang": "en", "url": "..."}]}
      ]
    }

Shipping providers:
  LocalJsonProvider  - reads data/catalog.json (what the seeder writes)
  MediaFolderProvider- turns a folder of your own video files into a library
  HttpProvider       - generic adapter for ANY catalogue API you are allowed
                       to consume: you point it at a base URL, it expects the
                       canonical shape above. Nothing is hard-coded to a
                       third-party site.

Nothing in this file scrapes or re-hosts a commercial streaming service.
"""
from __future__ import annotations

import json
import os
import urllib.request

BASE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE, "data")
MEDIA_DIR = os.path.join(BASE, "media")

VIDEO_EXT = {".mp4", ".m4v", ".mkv", ".webm", ".mov", ".avi"}
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp"}


class Provider:
    name = "base"

    def catalog(self) -> list[dict]:  # pragma: no cover - interface
        raise NotImplementedError

    def describe(self) -> dict:
        return {"name": self.name, "enabled": True}


class LocalJsonProvider(Provider):
    """The app's own catalogue file. Always enabled."""

    name = "local"

    def __init__(self, path: str | None = None):
        self.path = path or os.path.join(DATA_DIR, "catalog.json")

    def catalog(self) -> list[dict]:
        if not os.path.exists(self.path):
            return []
        with open(self.path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        return data.get("titles", data if isinstance(data, list) else [])


class MediaFolderProvider(Provider):
    """Personal library from disk.

    media/<Show Name>/poster.jpg
    media/<Show Name>/S01E01 - Title.mp4
    """

    name = "media"

    def __init__(self, root: str | None = None):
        self.root = root or MEDIA_DIR

    def describe(self) -> dict:
        return {"name": self.name, "enabled": True, "root": self.root}

    def catalog(self) -> list[dict]:
        if not os.path.isdir(self.root):
            return []
        out: list[dict] = []
        for entry in sorted(os.listdir(self.root)):
            folder = os.path.join(self.root, entry)
            if not os.path.isdir(folder) or entry.startswith("."):
                continue
            files = sorted(os.listdir(folder))
            videos = [f for f in files if os.path.splitext(f)[1].lower() in VIDEO_EXT]
            if not videos:
                continue
            poster = next(
                (
                    f"/media/{urllib.request.quote(entry)}/{urllib.request.quote(f)}"
                    for f in files
                    if os.path.splitext(f)[1].lower() in IMAGE_EXT
                ),
                "",
            )
            episodes = []
            for idx, vid in enumerate(videos, start=1):
                season, number = _parse_episode(vid, idx)
                episodes.append(
                    {
                        "season": season,
                        "number": number,
                        "name": os.path.splitext(vid)[0],
                        "sources": [
                            {
                                "url": f"/media/{urllib.request.quote(entry)}/{urllib.request.quote(vid)}",
                                "quality": "auto",
                                "kind": "mp4",
                            }
                        ],
                        "subtitles": [],
                    }
                )
            out.append(
                {
                    "slug": _slugify(entry),
                    "title": entry,
                    "synopsis": "Local library title.",
                    "poster": poster,
                    "country": "Local",
                    "kind": "movie" if len(episodes) == 1 else "series",
                    "genres": [],
                    "episodes": episodes,
                    "provider": self.name,
                }
            )
        return out


class HttpProvider(Provider):
    """Generic adapter for a catalogue API you own or are licensed to use.

    Enable by setting DRAMAHUB_HTTP_SOURCE to a URL that returns either the
    canonical object {"titles": [...]} or a bare list of canonical titles.
    Optional DRAMAHUB_HTTP_TOKEN is sent as a Bearer token.
    """

    name = "http"

    def __init__(self):
        self.url = os.environ.get("DRAMAHUB_HTTP_SOURCE", "").strip()
        self.token = os.environ.get("DRAMAHUB_HTTP_TOKEN", "").strip()

    def describe(self) -> dict:
        return {"name": self.name, "enabled": bool(self.url), "configured": bool(self.url)}

    def catalog(self) -> list[dict]:
        if not self.url:
            return []
        req = urllib.request.Request(self.url, headers={"Accept": "application/json"})
        if self.token:
            req.add_header("Authorization", f"Bearer {self.token}")
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode())
        return data.get("titles", []) if isinstance(data, dict) else data


def _slugify(text: str) -> str:
    keep = [c.lower() if c.isalnum() else "-" for c in text.strip()]
    slug = "".join(keep)
    while "--" in slug:
        slug = slug.replace("--", "-")
    return slug.strip("-") or "title"


def _parse_episode(filename: str, fallback: int) -> tuple[int, int]:
    import re

    m = re.search(r"[Ss](\d{1,2})[\s._-]*[Ee](\d{1,3})", filename)
    if m:
        return int(m.group(1)), int(m.group(2))
    m = re.search(r"(?:^|\D)(\d{1,3})(?:\D|$)", os.path.splitext(filename)[0])
    if m:
        return 1, int(m.group(1))
    return 1, fallback


def all_providers() -> list[Provider]:
    return [LocalJsonProvider(), MediaFolderProvider(), HttpProvider()]
