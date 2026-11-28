"""Where shops and desks live while the server runs.

Shops are keyed by shop id (the ADK session's user_id) and loaded from the store on first use;
desks are keyed by session id. A shop id that starts with "demo" and is not in the store gets
the made-up demo shop.
"""

from __future__ import annotations

import logging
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

    def shop_ids(self) -> list[str]:
        return sorted(set(self.store.shop_ids()) | set(self.shops))

    def desk(self, session_id: str, shop_id: str) -> Desk:
        if session_id not in self.desks:
            self.desks[session_id] = Desk(session_id, self.shop(shop_id), on_change=self.saved)
        return self.desks[session_id]

    def saved(self, shop: Shop) -> None:
        """After every save or undo: write the shop to the store (raises if that fails, so the
        desk can roll back), then refresh the owner's Google Sheet in the background."""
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
        store=store_from_env(config.store_kind()),
        mirror=SheetsMirror(default_sheet_id=config.sheet_id()),
    )


REGISTRY = registry_from_env()


def desk_for(context) -> Desk:
    """The desk behind an ADK tool or callback context."""
    session = context.session
    return REGISTRY.desk(session.id, session.user_id)
