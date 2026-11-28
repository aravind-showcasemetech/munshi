"""Where shops and desks live while the server runs.

Shops are keyed by shop id (the ADK session's user_id), desks by session id. A shop id that
starts with "demo" gets the made-up demo shop.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date

from .shop import Desk, Shop, demo_shop


class Registry:
    def __init__(self, today: Callable[[], date] = date.today) -> None:
        self.today = today
        self.shops: dict[str, Shop] = {}
        self.desks: dict[str, Desk] = {}

    def shop(self, shop_id: str) -> Shop:
        if shop_id not in self.shops:
            self.shops[shop_id] = self._load(shop_id)
        return self.shops[shop_id]

    def _load(self, shop_id: str) -> Shop:
        if shop_id.startswith("demo"):
            return demo_shop(shop_id, self.today)
        return Shop(shop_id, shop_id, today=self.today)

    def desk(self, session_id: str, shop_id: str) -> Desk:
        if session_id not in self.desks:
            self.desks[session_id] = Desk(session_id, self.shop(shop_id), on_change=self.saved)
        return self.desks[session_id]

    def saved(self, shop: Shop) -> None:
        """Called after every save or undo. Persistence plugs in here."""

    def close(self, session_id: str) -> None:
        self.desks.pop(session_id, None)

    def reset(self) -> None:
        self.shops.clear()
        self.desks.clear()


REGISTRY = Registry()


def desk_for(context) -> Desk:
    """The desk behind an ADK tool or callback context."""
    session = context.session
    return REGISTRY.desk(session.id, session.user_id)
