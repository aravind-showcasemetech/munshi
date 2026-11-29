"""The shop's public website: what customers see at /shop/<id>.

Rendered on the server from the shop's data. Every value is escaped: item names and offers come
from speech, so they are treated as untrusted text.
"""

from __future__ import annotations

import re
from datetime import date
from html import escape
from typing import TYPE_CHECKING
from urllib.parse import quote

from .catalogue import WEEKDAY_NAMES

if TYPE_CHECKING:
    from .shop import Shop

SHOP_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")


def valid_shop_id(shop_id: str) -> bool:
    return bool(SHOP_ID.match(shop_id))


def whatsapp_link(phone: str, text: str) -> str:
    """A click-to-chat link. Without a number, WhatsApp asks whom to send it to."""
    digits = re.sub(r"\D", "", phone)
    base = f"https://wa.me/{digits}" if digits else "https://wa.me/"
    return f"{base}?text={quote(text)}"


LOGO = (
    '<svg viewBox="0 0 32 32" aria-hidden="true"><rect width="32" height="32" rx="9" '
    'fill="#0B1220"/><rect x="7" y="13" width="3" height="6" rx="1.5" fill="#fff"/><rect '
    'x="12" y="8.5" width="3" height="15" rx="1.5" fill="#fff"/><rect x="17" y="11" width="3" '
    'height="10" rx="1.5" fill="#fff"/><rect x="22" y="14" width="3" height="4" rx="1.5" '
    'fill="#fff"/><circle cx="25.5" cy="7.5" r="2.5" fill="#1A73E8"/></svg>'
)

FONTS = (
    "https://fonts.googleapis.com/css2?family=Manrope:wght@400;500;600;700;800"
    "&family=IBM+Plex+Mono:wght@400;500;600&display=swap"
)

SITE_CSS = """
.site-hero { background: var(--navy); color: #fff; padding: 36px 0 32px; }
.site-wrap { max-width: 720px; margin: 0 auto; padding: 0 20px; }
.site-hero h1 { font-size: var(--text-2xl); font-weight: 800; letter-spacing: -0.02em; }
.site-meta { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; margin-top: 12px; }
.site-meta .hours { color: #C9D2E3; font-size: var(--text-sm); }
.site-hero .btn { margin-top: 20px; }
main.site-wrap { padding-top: 24px; padding-bottom: 32px; display: grid; gap: 24px; }
.site-section h2 { font-size: var(--text-md); font-weight: 700; margin-bottom: 10px; }
.list-head { display: flex; justify-content: space-between; align-items: baseline; }
.list-head span { color: var(--muted); font-size: var(--text-sm); }
.offers { list-style: none; margin: 0; padding: 0; display: grid; gap: 8px; }
.offers li { padding: 14px 16px; border-radius: var(--radius-lg); background: var(--brand-50);
  color: var(--brand); font-weight: 600; border: 1px solid #F2D3DA; }
.items { list-style: none; margin: 0; padding: 4px 16px; }
.item { display: flex; align-items: center; justify-content: space-between; gap: 12px;
  padding: 14px 0; border-top: 1px solid var(--border); }
.item:first-child { border-top: 0; }
.item .name { font-weight: 500; }
.item .right { display: flex; align-items: center; gap: 10px; }
.item .price { font-weight: 700; font-variant-numeric: tabular-nums; }
.item.out .name, .item.out .price { color: var(--subtle); }
.site-foot { display: flex; align-items: center; justify-content: center; gap: 8px;
  color: var(--muted); font-size: var(--text-xs); padding: 8px 20px 40px; }
.site-foot svg { width: 18px; height: 18px; }
"""


def render_shop_page(shop: Shop, today: date) -> str:
    cat = shop.catalogue
    name = escape(shop.name)
    if cat.is_open(today):
        status = '<span class="chip chip-success"><span class="dot"></span>Open today</span>'
    else:
        day = WEEKDAY_NAMES[today.weekday()]
        status = (
            f'<span class="chip chip-danger"><span class="dot"></span>Closed today ({day})</span>'
        )
    active = cat.active_offers(today)
    offers = ""
    if active:
        cards = "".join(f"<li>{escape(o.describe())}</li>" for o in active)
        offers = (
            '<section class="site-section"><h2>Offers</h2>'
            f'<ul class="offers">{cards}</ul></section>'
        )
    items = sorted(cat.items.values(), key=lambda i: (not i.in_stock, i.name.lower()))
    rows = "".join(
        '<li class="item{cls}"><span class="name">{name}</span><span class="right">{badge}'
        '<span class="price">{price}</span></span></li>'.format(
            cls="" if i.in_stock else " out",
            name=escape(i.name),
            price=escape(i.price_label()),
            badge="" if i.in_stock else '<span class="chip chip-danger">Out of stock</span>',
        )
        for i in items
    )
    rows = rows or '<li class="item"><span class="name">No items yet</span></li>'
    order = ""
    if shop.phone:
        link = whatsapp_link(shop.phone, f"Namaste {shop.name}, I'd like to order: ")
        order = f'<a class="btn btn-success" href="{escape(link)}">Order on WhatsApp</a>'
    robots = '<meta name="robots" content="noindex">' if shop.id.startswith("demo") else ""
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{name}</title>
<meta name="description" content="{name}: prices, stock and offers, updated by the owner.">
{robots}
<link rel="icon" href="/static/favicon.svg" type="image/svg+xml">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="{FONTS}">
<link rel="stylesheet" href="/static/design.css">
<style>{SITE_CSS}</style>
</head>
<body>
<header class="site-hero">
  <div class="site-wrap">
    <h1>{name}</h1>
    <div class="site-meta">{status}<span class="hours">{escape(cat.closed_label())}</span></div>
    {order}
  </div>
</header>
<main class="site-wrap">
  {offers}
  <section class="site-section">
    <div class="list-head"><h2>Prices today</h2><span>{len(items)} items</span></div>
    <ul class="items card">{rows}</ul>
  </section>
</main>
<footer class="site-foot">{LOGO}
  <span>Prices and stock updated by the owner, by voice, with Munshi.</span>
</footer>
</body>
</html>"""
