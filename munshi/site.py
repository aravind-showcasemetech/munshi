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


def render_shop_page(shop: Shop, today: date) -> str:
    cat = shop.catalogue
    name = escape(shop.name)
    if cat.is_open(today):
        status = '<span class="open">Open today</span>'
    else:
        status = f'<span class="closed">Closed today ({WEEKDAY_NAMES[today.weekday()]})</span>'
    offers = "".join(
        f'<li class="offer">{escape(o.describe())}</li>' for o in cat.active_offers(today)
    )
    items = sorted(cat.items.values(), key=lambda i: (not i.in_stock, i.name.lower()))
    rows = "".join(
        '<li class="item{cls}"><span>{name}</span><span>{price}{badge}</span></li>'.format(
            cls="" if i.in_stock else " out",
            name=escape(i.name),
            price=escape(i.price_label()),
            badge="" if i.in_stock else ' <em class="badge">Out of stock</em>',
        )
        for i in items
    )
    order = ""
    if shop.phone:
        link = whatsapp_link(shop.phone, f"Namaste {shop.name}, I'd like to order: ")
        order = f'<a class="order" href="{escape(link)}">Order on WhatsApp</a>'
    robots = '<meta name="robots" content="noindex">' if shop.id.startswith("demo") else ""
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{name}</title>
<meta name="description" content="{name}: prices, stock and offers, updated by the owner.">
{robots}
<style>
  :root {{ --ink:#0F1016; --muted:#5F6368; --line:#E3E5EA; --bg:#F4F6FA; --green:#1E8E3E;
          --red:#B3261E; --maroon:#8C2A3C; --blue:#1A73E8; }}
  * {{ box-sizing: border-box; }}
  body {{ margin:0; font-family: Inter, system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
         background: var(--bg); color: var(--ink); }}
  header {{ background: #0F1016; color: #fff; padding: 24px 16px; }}
  header h1 {{ margin: 0 0 6px; font-size: 26px; }}
  .open {{ color: #81C995; font-weight: 600; }} .closed {{ color: #F28B82; font-weight: 600; }}
  .hours {{ color: #B9BDCC; font-size: 14px; margin-left: 8px; }}
  main {{ max-width: 640px; margin: 0 auto; padding: 16px; }}
  ul {{ list-style: none; margin: 0; padding: 0; }}
  .offer {{ background: #FBEDEF; color: var(--maroon); border-radius: 12px; padding: 12px 14px;
           margin-bottom: 10px; font-weight: 600; }}
  .items {{ background: #fff; border-radius: 16px; padding: 4px 16px; }}
  .item {{ display: flex; justify-content: space-between; gap: 12px; padding: 12px 0;
          border-top: 1px solid var(--line); }}
  .item:first-child {{ border-top: 0; }}
  .item.out span:first-child {{ color: var(--muted); }}
  .badge {{ font-style: normal; font-size: 12px; color: var(--red); margin-left: 6px; }}
  .order {{ display: block; text-align: center; margin: 16px 0; padding: 14px; border-radius: 999px;
           background: var(--green); color: #fff; font-weight: 700; text-decoration: none; }}
  footer {{ text-align: center; color: var(--muted); font-size: 12px; padding: 16px; }}
</style>
</head>
<body>
<header>
  <h1>{name}</h1>
  {status}<span class="hours">{escape(cat.closed_label())}</span>
</header>
<main>
  <ul>{offers}</ul>
  <ul class="items">{rows or '<li class="item"><span>No items yet</span></li>'}</ul>
  {order}
</main>
<footer>Prices and stock updated by the owner, by voice.</footer>
</body>
</html>"""
