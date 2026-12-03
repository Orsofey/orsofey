"""Update profile cards from YouTube's Shorts tab, never the uploads feed."""

import html
import re
from pathlib import Path
from urllib.parse import urlencode

from yt_dlp import YoutubeDL


CHANNEL_URL = "https://www.youtube.com/channel/UC7R6Sw1N0EAePSOmF2cNiGg/shorts"
MAX_SHORTS = 3
BEGIN = "<!-- BEGIN YOUTUBE-CARDS -->"
END = "<!-- END YOUTUBE-CARDS -->"
README = Path(__file__).resolve().parents[2] / "README.md"


def select_shorts(feed):
    """Keep the newest-first Shorts tab order and reject other video URLs."""
    if not isinstance(feed, dict) or feed.get("webpage_url") != CHANNEL_URL:
        raise ValueError("YouTube did not return the requested Shorts tab")

    shorts = []
    seen = set()
    for entry in feed.get("entries") or []:
        if not isinstance(entry, dict):
            continue
        video_id = entry.get("id", "")
        if not re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id):
            continue
        if entry.get("url") != f"https://www.youtube.com/shorts/{video_id}":
            continue
        if not entry.get("title") or video_id in seen:
            continue
        seen.add(video_id)
        shorts.append(entry)
        if len(shorts) == MAX_SHORTS:
            break

    if not shorts:
        raise ValueError("No verified Shorts found; keeping the current README")
    return shorts


def render_cards(shorts):
    cards = []
    for short in shorts[:MAX_SHORTS]:
        params = urlencode({
            "id": short["id"],
            "title": short["title"],
            "lang": "en",
            "background_color": "#1a1b27",
            "title_color": "#c0caf5",
            "stats_color": "#7aa2f7",
            "max_title_lines": 2,
            "width": 320,
            "border_radius": 5,
        })
        title = html.escape(short["title"], quote=True)
        image_url = html.escape(f"https://ytcards.demolab.com/?{params}", quote=True)
        cards.append(
            f'<a href="https://www.youtube.com/shorts/{short["id"]}">'
            f'<img src="{image_url}" width="320" alt="{title}" title="{title}"/></a>'
        )
    return '\n'.join(['<p align="center">', *cards, '</p>'])


def update_readme(readme, cards):
    if readme.count(BEGIN) != 1 or readme.count(END) != 1:
        raise ValueError("README must contain exactly one pair of YouTube markers")
    before, content = readme.split(BEGIN)
    _, after = content.split(END)
    return f"{before}{BEGIN}\n{cards}\n{END}{after}"


def main():
    options = {
        "extract_flat": True,
        "playlistend": MAX_SHORTS,
        "skip_download": True,
        "socket_timeout": 20,
        "retries": 2,
        "extractor_retries": 2,
        "ignoreerrors": False,
    }
    with YoutubeDL(options) as youtube:
        feed = youtube.extract_info(CHANNEL_URL, download=False)
    shorts = select_shorts(feed)
    original = README.read_text(encoding="utf-8")
    updated = update_readme(original, render_cards(shorts))
    if updated != original:
        README.write_text(updated, encoding="utf-8")
    print(f"Latest Shorts ({len(shorts)}): {', '.join(short['id'] for short in shorts)}")


if __name__ == "__main__":
    main()
