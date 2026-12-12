"""Generate the demo catalogue + locally-drawn SVG artwork.

Run once:  python3 seed.py
Everything it writes is synthetic (fictional titles, generated posters) and the
video URLs point at public test streams used by video.js/hls.js demos.
"""
from __future__ import annotations

import html
import json
import os
import random
import textwrap

BASE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(BASE, "data")
POSTERS = os.path.join(BASE, "static", "posters")
VTT = os.path.join(BASE, "static", "vtt")

TEST_STREAMS = [
    ("https://test-streams.mux.dev/x36xhzz/x36xhzz.m3u8", "720p"),
    ("https://demo.unified-streaming.com/k8s/features/stable/video/tears-of-steel/tears-of-steel.ism/.m3u8", "1080p"),
    ("https://test-streams.mux.dev/pts_shift/master.m3u8", "480p"),
]

PALETTES = [
    ("#1f1035", "#7b2ff7", "#f107a3"),
    ("#0b1220", "#1e3a8a", "#22d3ee"),
    ("#1a0d0d", "#7f1d1d", "#fb923c"),
    ("#071a14", "#065f46", "#6ee7b7"),
    ("#150a24", "#4c1d95", "#c084fc"),
    ("#101418", "#334155", "#94a3b8"),
    ("#1c1206", "#78350f", "#fbbf24"),
    ("#0d1526", "#0e7490", "#a5f3fc"),
]

# (title, country, kind, genres, year, seasons, eps_per_season, rating)
CATALOG = [
    ("Winter Sonata Reimagined", "South Korea", "series", ["Romance", "Melodrama"], 2024, 1, 16, 8.7),
    ("Seoul Night Shift", "South Korea", "series", ["Thriller", "Crime"], 2025, 1, 12, 8.9),
    ("The Prosecutor's Table", "South Korea", "series", ["Legal", "Drama"], 2023, 2, 10, 8.4),
    ("Han River Blues", "South Korea", "series", ["Slice of Life", "Romance"], 2022, 1, 16, 8.1),
    ("Crimson Joseon", "South Korea", "series", ["Historical", "Action"], 2024, 1, 20, 9.1),
    ("My Roommate Is A Ghost", "South Korea", "series", ["Comedy", "Fantasy"], 2023, 1, 14, 7.9),
    ("Ceo Next Door", "South Korea", "series", ["Romance", "Comedy"], 2025, 1, 12, 8.2),
    ("Reaper's Overtime", "South Korea", "series", ["Fantasy", "Drama"], 2024, 1, 10, 8.6),
    ("Tokyo Late Bloom", "Japan", "series", ["Romance", "Slice of Life"], 2024, 1, 11, 8.3),
    ("Sakura Precinct", "Japan", "series", ["Crime", "Mystery"], 2023, 2, 9, 8.5),
    ("Ramen Master", "Japan", "series", ["Food", "Drama"], 2022, 1, 12, 8.0),
    ("Zero Hour Tokyo", "Japan", "series", ["Action", "Thriller"], 2025, 1, 10, 8.8),
    ("Letters From Kyoto", "Japan", "movie", ["Romance", "Drama"], 2024, 1, 1, 8.4),
    ("The Last Shogun's Cook", "Japan", "series", ["Historical", "Food"], 2021, 1, 10, 8.2),
    ("Jade Court Conspiracy", "China", "series", ["Historical", "Political"], 2024, 1, 40, 8.9),
    ("Sword of the Ninth Heaven", "China", "series", ["Wuxia", "Fantasy"], 2023, 2, 24, 9.0),
    ("Shanghai 1937", "China", "series", ["Drama", "War"], 2022, 1, 32, 8.6),
    ("Immortal Alchemist", "China", "series", ["Xianxia", "Fantasy"], 2025, 1, 30, 8.7),
    ("Moonlit Pavilion", "China", "series", ["Romance", "Historical"], 2021, 1, 36, 8.3),
    ("Bangkok Undercover", "Thailand", "series", ["Crime", "Action"], 2024, 1, 14, 8.1),
    ("Tide of Hearts", "Thailand", "series", ["BL", "Romance"], 2023, 1, 12, 8.5),
    ("Chao Phraya Nights", "Thailand", "series", ["Mystery", "Drama"], 2022, 1, 10, 7.8),
    ("Manila Bay Stories", "Philippines", "series", ["Drama", "Family"], 2025, 1, 20, 8.4),
    ("Barangay Heroes", "Philippines", "series", ["Comedy", "Action"], 2023, 1, 16, 7.9),
    ("The Muse of Section E", "Philippines", "series", ["Teen", "Romance"], 2025, 1, 19, 8.6),
    ("Tubbataha", "Philippines", "movie", ["Adventure", "Drama"], 2024, 1, 1, 8.2),
    ("Taipei Rain", "Taiwan", "series", ["Romance", "Drama"], 2024, 1, 12, 8.3),
    ("Night Market Detective", "Taiwan", "series", ["Mystery", "Comedy"], 2023, 1, 13, 8.0),
    ("Island of Whispers", "Taiwan", "movie", ["Horror", "Mystery"], 2022, 1, 1, 7.7),
    ("Winter in Busan", "South Korea", "movie", ["Romance", "Drama"], 2023, 1, 1, 8.5),
    ("The Understudy", "South Korea", "series", ["Thriller", "Drama"], 2025, 1, 8, 8.8),
    ("K-Wave Rookies", "South Korea", "series", ["Music", "Comedy"], 2024, 1, 12, 7.6),
    ("Hanoi Letters", "Vietnam", "series", ["Romance", "Drama"], 2024, 1, 15, 8.0),
    ("Dragon Gate Heist", "Hong Kong", "movie", ["Action", "Heist"], 2023, 1, 1, 8.1),
    ("Mumbai Monsoon", "India", "series", ["Drama", "Romance"], 2024, 1, 18, 7.9),
    ("Signal From Jeju", "South Korea", "series", ["Sci-Fi", "Mystery"], 2025, 1, 10, 8.7),
]

CAST_POOL = [
    "Kim Seo-yeon", "Park Ji-hoon", "Lee Da-eun", "Choi Min-jae", "Han Yu-ri",
    "Yuki Tanaka", "Aoi Nakamura", "Hiroshi Sato", "Lin Wei", "Zhang Mei",
    "Chen Hao", "Nattapong S.", "Ploy Sirin", "Mika Reyes", "Jomar Cruz",
    "Wei-Ting Hsu", "Kenji Ito", "Song Hye-rin", "Bae Jun-ho", "Ryu Soo-ah",
]

DESCRIPTIONS = [
    "A slow-burn story about second chances, told across one long winter.",
    "When a routine case goes sideways, an investigator has to choose between the badge and the truth.",
    "Two strangers share a city, a schedule, and eventually a secret.",
    "Ambition, loyalty and old money collide behind closed doors.",
    "A family recipe carries a hundred years of grudges and forgiveness.",
    "The past refuses to stay buried in a town built on silence.",
    "A race against the clock where every ally has a price.",
    "Growing up means learning which promises you can keep.",
    "One impossible choice ripples through three generations.",
    "A quiet romance that unfolds between the last train and the first light.",
]


def svg_poster(slug: str, title: str, year: int, palette: tuple[str, str, str], wide: bool) -> str:
    dark, mid, accent = palette
    rnd = random.Random(slug)
    if wide:
        w, h = 1280, 720
    else:
        w, h = 500, 750
    seed_x = rnd.randint(0, w)
    seed_y = rnd.randint(0, h)
    if wide:
        # Backdrops sit behind the real <h1>, so no baked-in title text.
        return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
                f'viewBox="0 0 {w} {h}">'
                f'<defs><linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">'
                f'<stop offset="0%" stop-color="{dark}"/><stop offset="55%" stop-color="{mid}"/>'
                f'<stop offset="100%" stop-color="{accent}"/></linearGradient>'
                f'<radialGradient id="glow" cx="{seed_x/w:.2f}" cy="{seed_y/h:.2f}" r="0.7">'
                f'<stop offset="0%" stop-color="#ffffff" stop-opacity="0.30"/>'
                f'<stop offset="100%" stop-color="#ffffff" stop-opacity="0"/></radialGradient></defs>'
                f'<rect width="{w}" height="{h}" fill="url(#bg)"/>'
                f'<rect width="{w}" height="{h}" fill="url(#glow)"/>'
                f'<g opacity="0.12" fill="none" stroke="#ffffff" stroke-width="1.5">'
                f'<circle cx="{seed_x}" cy="{seed_y}" r="{min(w,h)*0.42:.0f}"/>'
                f'<circle cx="{seed_x}" cy="{seed_y}" r="{min(w,h)*0.62:.0f}"/>'
                f'<circle cx="{seed_x}" cy="{seed_y}" r="{min(w,h)*0.82:.0f}"/></g>'
                f'</svg>')

    lines = textwrap.wrap(title.upper(), width=14)[:3]
    start_y = h * 0.62
    text_lines = "".join(
        f'<text x="{w*0.07:.0f}" y="{start_y + i*46:.0f}" font-family="Inter,Segoe UI,Arial,sans-serif" '
        f'font-size="{34 if not wide else 44}" font-weight="800" fill="#ffffff" '
        f'letter-spacing="-0.5">{html.escape(line)}</text>'
        for i, line in enumerate(lines)
    )
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="{dark}"/><stop offset="55%" stop-color="{mid}"/><stop offset="100%" stop-color="{accent}"/>
    </linearGradient>
    <radialGradient id="glow" cx="{seed_x/w:.2f}" cy="{seed_y/h:.2f}" r="0.75">
      <stop offset="0%" stop-color="#ffffff" stop-opacity="0.38"/>
      <stop offset="100%" stop-color="#ffffff" stop-opacity="0"/>
    </radialGradient>
    <linearGradient id="shade" x1="0" y1="0" x2="0" y2="1">
      <stop offset="45%" stop-color="#000000" stop-opacity="0"/>
      <stop offset="100%" stop-color="#000000" stop-opacity="0.82"/>
    </linearGradient>
  </defs>
  <rect width="{w}" height="{h}" fill="url(#bg)"/>
  <rect width="{w}" height="{h}" fill="url(#glow)"/>
  <g opacity="0.16" fill="none" stroke="#ffffff" stroke-width="1.5">
    <circle cx="{seed_x}" cy="{seed_y}" r="{min(w,h)*0.32:.0f}"/>
    <circle cx="{seed_x}" cy="{seed_y}" r="{min(w,h)*0.48:.0f}"/>
    <circle cx="{seed_x}" cy="{seed_y}" r="{min(w,h)*0.64:.0f}"/>
  </g>
  <rect width="{w}" height="{h}" fill="url(#shade)"/>
  {text_lines}
  <text x="{w*0.07:.0f}" y="{start_y + len(lines)*46 + 18:.0f}" font-family="Inter,Segoe UI,Arial,sans-serif"
        font-size="{18 if not wide else 22}" fill="#e5e7eb" opacity="0.85">{year}</text>
  <text x="{w*0.07:.0f}" y="{h*0.94:.0f}" font-family="Inter,Segoe UI,Arial,sans-serif"
        font-size="14" fill="#ffffff" opacity="0.5" letter-spacing="3">DRAMAHUB</text>
</svg>
"""


SAMPLE_VTT = """WEBVTT

1
00:00:00.000 --> 00:00:06.000
Demo subtitle track - subtitles are served straight from your own app.

2
00:00:06.000 --> 00:00:14.000
Hook up a real .vtt (or .srt converted to .vtt) per episode in the dashboard.

3
00:00:14.000 --> 00:00:24.000
Playback position is saved per episode for every signed-in account.
"""


def build() -> None:
    os.makedirs(DATA, exist_ok=True)
    os.makedirs(POSTERS, exist_ok=True)
    os.makedirs(VTT, exist_ok=True)
    with open(os.path.join(VTT, "demo-en.vtt"), "w", encoding="utf-8") as fh:
        fh.write(SAMPLE_VTT)

    rnd = random.Random(2026)
    titles = []
    for idx, (title, country, kind, genres, year, seasons, eps, rating) in enumerate(CATALOG):
        slug = "".join(c.lower() if c.isalnum() else "-" for c in title)
        while "--" in slug:
            slug = slug.replace("--", "-")
        slug = slug.strip("-")
        palette = PALETTES[idx % len(PALETTES)]

        with open(os.path.join(POSTERS, f"{slug}.svg"), "w", encoding="utf-8") as fh:
            fh.write(svg_poster(slug, title, year, palette, wide=False))
        with open(os.path.join(POSTERS, f"{slug}-wide.svg"), "w", encoding="utf-8") as fh:
            fh.write(svg_poster(slug, title, year, PALETTES[(idx + 3) % len(PALETTES)], wide=True))

        people = rnd.sample(CAST_POOL, k=rnd.randint(3, 5))
        episodes = []
        for s in range(1, seasons + 1):
            for n in range(1, eps + 1):
                stream, quality = TEST_STREAMS[(idx + n) % len(TEST_STREAMS)]
                episodes.append(
                    {
                        "season": s,
                        "number": n,
                        "name": f"Episode {n}" if kind == "series" else title,
                        "runtime": rnd.choice([58, 62, 65, 70, 95, 110]),
                        "sources": [{"url": stream, "quality": quality, "kind": "hls"}],
                        "subtitles": [
                            {"lang": "en", "label": "English", "url": "/static/vtt/demo-en.vtt"}
                        ],
                    }
                )

        desc = rnd.choice(DESCRIPTIONS)
        titles.append(
            {
                "slug": slug,
                "title": title,
                "original_title": "",
                "synopsis": f"{desc} A {genres[0].lower()} {kind} from {country}, "
                f"first released in {year}.",
                "poster": f"/static/posters/{slug}.svg",
                "backdrop": f"/static/posters/{slug}-wide.svg",
                "year": year,
                "country": country,
                "kind": kind,
                "status": rnd.choice(["Completed", "Ongoing", "Completed"]),
                "genres": genres,
                "people": people,
                "rating": rating,
                "trailer": "",
                "provider": "local",
                "provider_ref": slug,
                "featured": 1 if idx in (4, 8, 15, 23) else 0,
                "episodes": episodes,
            }
        )

    with open(os.path.join(DATA, "catalog.json"), "w", encoding="utf-8") as fh:
        json.dump({"titles": titles}, fh, indent=1)
    total_eps = sum(len(t["episodes"]) for t in titles)
    print(f"catalog.json: {len(titles)} titles, {total_eps} episodes")


if __name__ == "__main__":
    build()
