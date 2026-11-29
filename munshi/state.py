"""Where shops and desks live while the server runs.

Shops are keyed by shop id (the ADK session's user_id) and loaded from the store on first use;
desks are keyed by session id. A shop id that starts with "demo" and is not in the store gets
the made-up demo shop.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from datetime import date

from . import config
from .sheets import SheetsMirror
from .shop import Desk, Shop, demo_shop
from .store import MemoryStore, ShopStore, store_from_env

log = logging.getLogger("munshi.state")


class Registry:
    def __init__(
        self,
        store: ShopStore | None = None,
        mirror: SheetsMirror | None = None,
        today: Callable[[], date] = date.today,
    ) -> None:
        self.store = store or MemoryStore()
        self.mirror = mirror
        self.today = today
        self.shops: dict[str, Shop] = {}
        self.desks: dict[str, Desk] = {}
        self._visits_saved_at: dict[str, float] = {}

    def shop(self, shop_id: str) -> Shop:
        if shop_id not in self.shops:
            self.shops[shop_id] = self._load(shop_id)
        return self.shops[shop_id]

    def _load(self, shop_id: str) -> Shop:
        data = self.store.load(shop_id)
        if data is not None:
            return Shop.from_dict(data, self.today)
        if shop_id.startswith("demo"):
            return demo_shop(shop_id, self.today)
        return Shop(shop_id, shop_id, today=self.today)

    def find_shop(self, shop_id: str) -> Shop | None:
        """A shop that exists (or a demo shop), without creating one: for public pages."""
        if shop_id in self.shops:
            return self.shops[shop_id]
        if self.store.load(shop_id) is None and not shop_id.startswith("demo"):
            return None
        return self.shop(shop_id)

    def record_visit(self, shop: Shop, save_every: float = 60.0) -> None:
        """Count a website visit. Stored at most once a minute per shop, so a busy page does
        not mean a database write per visitor; a confirmed change also stores the count."""
        day = shop.today().isoformat()
        shop.visits[day] = shop.visits.get(day, 0) + 1
        now = time.monotonic()
        if now - self._visits_saved_at.get(shop.id, -save_every) >= save_every:
            self._visits_saved_at[shop.id] = now
            try:
                self.store.save(shop.id, shop.to_dict())
            except Exception:
                log.exception("could not store website visits")

    def shop_ids(self) -> list[str]:
        return sorted(set(self.store.shop_ids()) | set(self.shops))

    def desk(self, session_id: str, shop_id: str) -> Desk:
        if session_id not in self.desks:
            self.desks[session_id] = Desk(session_id, self.shop(shop_id), on_change=self.saved)
        return self.desks[session_id]

    def sync_key(self, shop: Shop) -> Shop:
        """Take the shop's key fingerprint from the store. scripts/shop_key.py can make or
        replace a key while the server runs; this makes a new link work at once, stops an old
        one at once, and keeps a save from writing an old fingerprint back."""
        data = self.store.load(shop.id)
        if data is not None:
            shop.owner_key_hash = data.get("owner_key_hash", "")
        return shop

    def saved(self, shop: Shop) -> None:
        """After every save or undo: write the shop to the store (raises if that fails, so the
        desk can roll back), then refresh the owner's Google Sheet in the background."""
        self.sync_key(shop)
        self.store.save(shop.id, shop.to_dict())
        if self.mirror:
            self.mirror.sync(shop)

    def close(self, session_id: str) -> None:
        self.desks.pop(session_id, None)

    def reset(self) -> None:
        self.shops.clear()
        self.desks.clear()


def registry_from_env() -> Registry:
    return Registry(
        store=store_from_env(config.store_kind(), config.data_dir(), config.firestore_project()),
        mirror=SheetsMirror(default_sheet_id=config.sheet_id()),
    )


REGISTRY = registry_from_env()


def desk_for(context) -> Desk:
    """The desk behind an ADK tool or callback context."""
    session = context.session
    return REGISTRY.desk(session.id, session.user_id)
