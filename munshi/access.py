"""Who may use a shop's owner app.

Each shop can have its own access key: a random token shown once (scripts/shop_key.py) and stored
only as its SHA-256 fingerprint. A shop with its own key opens with that key and nothing else.
MUNSHI_OWNER_KEY is a fallback for shops that have no key of their own (for example a demo shop
before its link is made). With no keys anywhere, the app is open: that is only for your laptop.

The key arrives as `?key=` (the link the owner taps), then lives in an httpOnly cookie so it
leaves the address bar; the `X-Munshi-Key` header also works. Phone sign-in (Firebase OTP) is
the step after the prototype.
"""

from __future__ import annotations

import hashlib
import os
import secrets
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .shop import Shop

COOKIE_PREFIX = "munshi_key_"
COOKIE_DAYS = 30


def owner_key() -> str:
    return os.environ.get("MUNSHI_OWNER_KEY", "").strip()


def new_key() -> str:
    """A fresh access key: 192 random bits, safe in a link."""
    return secrets.token_urlsafe(24)


def fingerprint(key: str) -> str:
    """What is stored instead of the key. Keys are long random tokens, so a plain SHA-256 is
    enough: there is nothing to guess."""
    return hashlib.sha256(key.encode()).hexdigest()


def _same(given: str | None, expected: str) -> bool:
    return secrets.compare_digest((given or "").encode(), expected.encode())


def key_required(shop: Shop) -> bool:
    return bool(shop.owner_key_hash or owner_key())


def owner_allowed(shop: Shop, given: str | None) -> bool:
    """A shop's own key opens only that shop; the deployment key opens only shops without one."""
    if shop.owner_key_hash:
        return bool(given) and _same(fingerprint(given), shop.owner_key_hash)
    expected = owner_key()
    if expected:
        return _same(given, expected)
    return True  # no keys configured anywhere: local use only


def cookie_name(shop_id: str) -> str:
    return COOKIE_PREFIX + shop_id  # shop ids are [a-z0-9-], safe in a cookie name


def task_allowed(given: str | None) -> bool:
    """The nightly job's token (MUNSHI_TASK_TOKEN). Without one set, the job is refused:
    unlike the owner app, this endpoint is never open."""
    expected = os.environ.get("MUNSHI_TASK_TOKEN", "").strip()
    if not expected:
        return False
    return _same(given, expected)
