"""A copy of the credit book in the owner's own Google Sheet, so they can open it any time.

Firestore stays the source of truth; the sheet is rewritten after every confirmed change, in a
background thread so the owner never waits for it. The owner shares the sheet with the
service account Munshi runs as (README, "Google Sheet").
"""

from __future__ import annotations

import logging
import threading

from .shop import Shop

log = logging.getLogger("munshi.sheets")

KHATA_TAB = "Khata"
ENTRIES_TAB = "Entries"
SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]


def khata_rows(shop: Shop) -> list[list]:
    rows: list[list] = [["Customer", "Owes (₹)", "Due"]]
    for c, owed, due in shop.ledger.dues():
        rows.append([c.display(), owed, due.isoformat() if due else ""])
    return rows


def entry_rows(shop: Shop) -> list[list]:
    rows: list[list] = [["Date", "Customer", "Type", "Amount (₹)", "Due", "Note"]]
    names = {c.id: c.display() for c in shop.ledger.customers.values()}
    for e in sorted(shop.ledger.entries, key=lambda e: (e.day, e.id)):
        rows.append(
            [
                e.day.isoformat(),
                names.get(e.customer_id, "?"),
                e.kind,
                e.amount,
                e.due.isoformat() if e.due else "",
                e.note,
            ]
        )
    return rows


class SheetsMirror:
    def __init__(self, service=None, default_sheet_id: str = "", background: bool = True) -> None:
        self._service = service
        self.default_sheet_id = default_sheet_id
        self.background = background
        self._lock = threading.Lock()

    def _api(self):
        if self._service is None:
            import google.auth
            from googleapiclient.discovery import build

            credentials, _ = google.auth.default(scopes=SCOPES)
            self._service = build("sheets", "v4", credentials=credentials, cache_discovery=False)
        return self._service.spreadsheets()

    def sync(self, shop: Shop) -> None:
        sheet_id = shop.sheet_id or self.default_sheet_id
        if not sheet_id:
            return
        tables = {KHATA_TAB: khata_rows(shop), ENTRIES_TAB: entry_rows(shop)}
        if self.background:
            threading.Thread(target=self._write, args=(sheet_id, tables), daemon=True).start()
        else:
            self._write(sheet_id, tables)

    def _write(self, sheet_id: str, tables: dict[str, list[list]]) -> None:
        with self._lock:  # one write at a time, in order
            try:
                api = self._api()
                self._ensure_tabs(api, sheet_id, list(tables))
                for tab, rows in tables.items():
                    api.values().clear(spreadsheetId=sheet_id, range=tab).execute()
                    api.values().update(
                        spreadsheetId=sheet_id,
                        range=f"{tab}!A1",
                        valueInputOption="RAW",
                        body={"values": rows},
                    ).execute()
            except Exception:  # the sheet is a copy: never let it break a save
                log.exception("could not update the Google Sheet for a shop")

    @staticmethod
    def _ensure_tabs(api, sheet_id: str, tabs: list[str]) -> None:
        meta = api.get(spreadsheetId=sheet_id, fields="sheets.properties.title").execute()
        have = {s["properties"]["title"] for s in meta.get("sheets", [])}
        missing = [t for t in tabs if t not in have]
        if missing:
            requests = [{"addSheet": {"properties": {"title": t}}} for t in missing]
            api.batchUpdate(spreadsheetId=sheet_id, body={"requests": requests}).execute()
