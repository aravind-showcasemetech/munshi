"""The public landing page, with the demo video once there is one.

The video comes from one setting, MUNSHI_DEMO_VIDEO: a YouTube link (or its 11-character id),
or an https link to an .mp4 or .webm file. Until it is set, the page has no demo section and no
link to one. Nothing is loaded from YouTube until the visitor presses play.

The "Open the app" buttons go to the demo shop, which asks for its key. MUNSHI_APP_LINK can point
them at an owner link with its key instead (/app?shop=<id>&key=...), so visitors land in a working
shop; the shop-website links then follow that shop. Anyone who can see the page can then use that
shop, so the link lives in the deployment's settings, never in the code.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from functools import lru_cache
from html import escape
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .site import valid_shop_id

log = logging.getLogger(__name__)

PAGE = Path(__file__).parent / "static" / "landing.html"
YOUTUBE_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")
YOUTUBE_HOSTS = {
    "youtube.com",
    "www.youtube.com",
    "m.youtube.com",
    "youtu.be",
    "youtube-nocookie.com",
    "www.youtube-nocookie.com",
}
FILE_TYPES = (".mp4", ".webm")
APP_HREF = 'href="/app?shop=demo"'
SITE_HREF = 'href="/shop/demo"'


@dataclass(frozen=True)
class DemoVideo:
    kind: str  # "youtube" or "file"
    src: str  # the YouTube id, or the file's URL


def parse_demo_video(value: str) -> DemoVideo | None:
    """The demo video from the setting, or None when it is empty or not one we can show."""
    value = value.strip()
    if not value:
        return None
    if YOUTUBE_ID.match(value):
        return DemoVideo("youtube", value)
    url = urlparse(value)
    if url.scheme == "https" and url.hostname in YOUTUBE_HOSTS:
        parts = url.path.strip("/").split("/")
        if url.hostname == "youtu.be":
            candidate = parts[0]
        elif url.path == "/watch":
            candidate = parse_qs(url.query).get("v", [""])[0]
        elif len(parts) >= 2 and parts[0] in {"embed", "shorts", "live"}:
            candidate = parts[1]
        else:
            candidate = ""
        return DemoVideo("youtube", candidate) if YOUTUBE_ID.match(candidate) else None
    is_file = url.path.lower().endswith(FILE_TYPES)
    if is_file and (url.scheme == "https" or (not url.scheme and value.startswith("/static/"))):
        return DemoVideo("file", value)
    return None


@dataclass(frozen=True)
class AppLink:
    href: str  # where the "Open the app" buttons go
    shop: str  # the shop it opens, whose website the page links to


def parse_app_link(value: str) -> AppLink | None:
    """The app link from the setting, or None when it is empty or not a link to /app with a shop.
    Same-site links (/app?...) and https links are accepted; nothing else reaches the page."""
    value = value.strip()
    if not value:
        return None
    url = urlparse(value)
    same_site = not url.scheme and not url.netloc and value.startswith("/app?")
    if not (same_site or (url.scheme == "https" and url.netloc)) or url.path != "/app":
        return None
    shop = parse_qs(url.query).get("shop", [""])[0]
    return AppLink(value, shop) if valid_shop_id(shop) else None


def demo_section(video: DemoVideo) -> str:
    if video.kind == "youtube":
        watch = f"https://www.youtube.com/watch?v={video.src}"
        player = (
            f'<a class="player-poster" href="{escape(watch)}" target="_blank" rel="noopener" '
            f'data-youtube="{escape(video.src)}">'
            '<span class="player-btn" aria-hidden="true"><svg viewBox="0 0 24 24">'
            '<path d="M8 5.5v13l11-6.5z" fill="currentColor"/></svg></span>'
            '<span class="player-label">Play the demo'
            "<small>The video loads from YouTube when you press play</small></span></a>"
        )
    else:
        player = (
            f'<video class="player-video" src="{escape(video.src)}" controls '
            'preload="metadata" playsinline></video>'
        )
    return f"""<section id="demo" class="section full demo" aria-labelledby="demo-h">
    <div class="wrap demo-inner">
      <div class="demo-head">
        <p class="kicker">The demo</p>
        <h2 id="demo-h" class="h2">Two minutes at the counter.</h2>
        <p class="demo-lead">The working prototype: the owner speaks, Gemini Live answers, and
        nothing is saved until the owner says <b>haan</b>.</p>
      </div>
      <div class="player">{player}</div>
    </div>
  </section>"""


@lru_cache(maxsize=8)
def render_landing(setting: str, app_setting: str = "") -> str:
    """The landing page for these values of MUNSHI_DEMO_VIDEO and MUNSHI_APP_LINK."""
    page = PAGE.read_text(encoding="utf-8")
    app = parse_app_link(app_setting)
    if app_setting.strip() and app is None:
        log.warning("MUNSHI_APP_LINK is not a link to /app?shop=..., so it is not used")
    if app is not None:
        page = page.replace(APP_HREF, f'href="{escape(app.href)}" rel="nofollow"')
        page = page.replace(SITE_HREF, f'href="/shop/{app.shop}"')
    video = parse_demo_video(setting)
    if setting.strip() and video is None:
        log.warning(
            "MUNSHI_DEMO_VIDEO is not a YouTube link or an https .mp4/.webm link; "
            "the landing page shows no demo"
        )
    if video is None:
        return page
    page = page.replace("<!--demo:nav-->", '<li><a href="#demo">Demo</a></li>', 1)
    page = re.sub(
        r"<!--demo:cta-->.*?<!--/demo:cta-->",
        '<a class="link-play" href="#demo"><span class="play-dot" aria-hidden="true"></span>'
        "Watch the demo</a>",
        page,
        count=1,
        flags=re.S,
    )
    return page.replace("<!--demo:section-->", demo_section(video), 1)
