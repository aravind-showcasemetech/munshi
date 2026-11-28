"""Where shops are kept between restarts: in memory (tests, local demo) or in Firestore."""

from __future__ import annotations

import copy
import logging
from typing import Protocol

log = logging.getLogger("munshi.store")


class ShopStore(Protocol):
    def load(self, shop_id: str) -> dict | None: ...

    def save(self, shop_id: str, data: dict) -> None: ...

    def shop_ids(self) -> list[str]: ...


class MemoryStore:
    """Keeps shops in this process only. Lost on restart."""

    def __init__(self) -> None:
        self._data: dict[str, dict] = {}

    def load(self, shop_id: str) -> dict | None:
        data = self._data.get(shop_id)
        return copy.deepcopy(data) if data is not None else None

    def save(self, shop_id: str, data: dict) -> None:
        self._data[shop_id] = copy.deepcopy(data)

    def shop_ids(self) -> list[str]:
        return list(self._data)


class FirestoreStore:
    """One Firestore document per shop, in the `shops` collection.

    Saves are whole-document writes after each confirmed change: simple, and fine for one owner
    per shop. Firestore caps a document at 1 MiB, roughly tens of thousands of khata entries;
    moving entries into a subcollection is the next step if a shop ever gets near that.
    """

    def __init__(self, client=None, collection: str = "shops") -> None:
        if client is None:
            from google.cloud import firestore  # imported here so tests never need credentials

            client = firestore.Client()
        self._shops = client.collection(collection)

    def load(self, shop_id: str) -> dict | None:
        snapshot = self._shops.document(shop_id).get()
        return snapshot.to_dict() if snapshot.exists else None

    def save(self, shop_id: str, data: dict) -> None:
        self._shops.document(shop_id).set(data)

    def shop_ids(self) -> list[str]:
        return [doc.id for doc in self._shops.list_documents()]


def store_from_env(kind: str) -> ShopStore:
    if kind == "firestore":
        return FirestoreStore()
    if kind in ("", "memory"):
        return MemoryStore()
    raise RuntimeError(f"MUNSHI_STORE must be 'memory' or 'firestore', not '{kind}'.")
