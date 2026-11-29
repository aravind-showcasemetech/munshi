"""Saving shops: Firestore (faked here), surviving a restart, and the Google Sheet copy."""

from datetime import date
from types import SimpleNamespace

from conftest import owner_speaks

from munshi import tools
from munshi.ledger import Ledger
from munshi.sheets import SheetsMirror
from munshi.shop import Shop, demo_shop
from munshi.state import REGISTRY, Registry
from munshi.store import FirestoreStore, MemoryStore

TODAY = date(2026, 11, 28)


def test_ledger_round_trip_keeps_ids_moving_forward():
    ledger = demo_shop("demo", lambda: TODAY).ledger
    again = Ledger.from_dict(ledger.to_dict())
    assert again.to_dict() == ledger.to_dict()
    new = again.add_customer("Suresh")
    assert new.id not in ledger.customers and all(new.id != e.id for e in ledger.entries)


def test_shop_survives_a_restart(ctx):
    owner_speaks(ctx)
    tools.propose_credit("Kavita", 300, tool_context=ctx)
    owner_speaks(ctx)
    assert tools.confirm_plan(tool_context=ctx)["status"] == "saved"

    restarted = Registry(store=REGISTRY.store)  # a new process reading the same store
    shop = restarted.shop(ctx.session.user_id)
    kavita = shop.ledger.find("Kavita")[0]
    assert shop.ledger.balance(kavita.id) == 1500


class BrokenStore(MemoryStore):
    def __init__(self):
        super().__init__()
        self.fail = True

    def save(self, shop_id, data):
        if self.fail:
            raise ConnectionError("store down")
        super().save(shop_id, data)


def test_a_save_the_store_refuses_changes_nothing(ctx):
    broken = BrokenStore()
    REGISTRY.store = broken
    owner_speaks(ctx)
    tools.propose_credit("Kavita", 300, tool_context=ctx)
    owner_speaks(ctx)
    result = tools.confirm_plan(tool_context=ctx)
    assert result["status"] == "error" and "Nothing was changed" in result["message"]
    assert tools.find_customer("Kavita", tool_context=ctx)["owed"] == 1200
    broken.fail = False  # the owner says "haan" again once the store is back
    owner_speaks(ctx)
    assert tools.confirm_plan(tool_context=ctx)["status"] == "saved"
    assert tools.find_customer("Kavita", tool_context=ctx)["owed"] == 1500


class FakeDoc:
    def __init__(self, docs, key):
        self.docs, self.id = docs, key

    def get(self):
        data = self.docs.get(self.id)
        return SimpleNamespace(exists=data is not None, to_dict=lambda: dict(data))

    def set(self, data):
        self.docs[self.id] = data


class FakeFirestore:
    def __init__(self):
        self.docs = {}

    def collection(self, name):
        assert name == "shops"
        return SimpleNamespace(
            document=lambda key: FakeDoc(self.docs, key),
            list_documents=lambda: [FakeDoc(self.docs, k) for k in self.docs],
        )


def test_firestore_store_saves_one_document_per_shop():
    client = FakeFirestore()
    store = FirestoreStore(client=client)
    assert store.load("shop-1") is None
    shop = demo_shop("shop-1", lambda: TODAY)
    store.save("shop-1", shop.to_dict())
    assert Shop.from_dict(store.load("shop-1")).ledger.to_dict() == shop.ledger.to_dict()
    assert store.shop_ids() == ["shop-1"]


class FakeSheets:
    """Records the Google Sheets calls the mirror makes."""

    def __init__(self, tabs=("Sheet1",)):
        self.tabs = list(tabs)
        self.calls = []

    def spreadsheets(self):
        return self

    def values(self):
        return self

    def _call(self, name, **kwargs):
        self.calls.append((name, kwargs))
        return SimpleNamespace(execute=lambda: self._result(name, kwargs))

    def _result(self, name, kwargs):
        if name == "get":
            return {"sheets": [{"properties": {"title": t}} for t in self.tabs]}
        if name == "batchUpdate":
            self.tabs += [r["addSheet"]["properties"]["title"] for r in kwargs["body"]["requests"]]
        return {}

    def get(self, **kw):
        return self._call("get", **kw)

    def batchUpdate(self, **kw):  # noqa: N802 (the Google API's name)
        return self._call("batchUpdate", **kw)

    def clear(self, **kw):
        return self._call("clear", **kw)

    def update(self, **kw):
        return self._call("update", **kw)


def test_sheet_gets_the_khata_and_every_entry():
    api = FakeSheets()
    mirror = SheetsMirror(service=api, default_sheet_id="sheet-1", background=False)
    mirror.sync(demo_shop("demo", lambda: TODAY))
    assert {"Khata", "Entries"} <= set(api.tabs)
    updates = {kw["range"]: kw["body"]["values"] for name, kw in api.calls if name == "update"}
    khata = updates["Khata!A1"]
    assert khata[0] == ["Customer", "Owes (₹)", "Due"]
    assert ["Ramesh (driver)", 350, TODAY.isoformat()] in khata
    assert len(updates["Entries!A1"]) == 1 + 3


def test_no_sheet_means_no_calls_and_a_broken_sheet_never_breaks_a_save():
    api = FakeSheets()
    SheetsMirror(service=api, background=False).sync(demo_shop("demo", lambda: TODAY))
    assert api.calls == []

    class Exploding(FakeSheets):
        def get(self, **kw):
            raise RuntimeError("quota")

    SheetsMirror(service=Exploding(), default_sheet_id="x", background=False).sync(
        demo_shop("demo", lambda: TODAY)
    )  # logs, does not raise


def test_firestore_uses_the_project_it_is_given(monkeypatch):
    import google.cloud.firestore as firestore

    from munshi.store import store_from_env

    seen = {}

    class FakeClient:
        def __init__(self, project=None):
            seen["project"] = project

        def collection(self, name):
            return name

    monkeypatch.setattr(firestore, "Client", FakeClient)
    store_from_env("firestore", project="munshi-516118")
    assert seen["project"] == "munshi-516118"
    store_from_env("firestore")
    assert seen["project"] is None  # the environment's project, as on Cloud Run
