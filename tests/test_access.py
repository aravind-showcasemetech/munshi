"""Per-shop access keys: a key opens its own shop only, and moves from the link into a cookie."""

import pytest
from fastapi.testclient import TestClient

from munshi.access import cookie_name, fingerprint, new_key, owner_allowed
from munshi.shop import Shop, demo_shop
from munshi.state import REGISTRY, Registry
from munshi.store import FileStore, MemoryStore
from scripts.shop_key import make_link


@pytest.fixture
def client(ctx, monkeypatch):
    monkeypatch.delenv("MUNSHI_OWNER_KEY", raising=False)
    from munshi.server import app

    return TestClient(app)


def keyed(shop_id: str) -> str:
    """Give a shop its own key through the script, as an operator would."""
    link = make_link(REGISTRY, shop_id, "http://testserver")
    return link.split("key=")[1]


def test_a_shops_key_opens_that_shop_and_no_other(monkeypatch):
    a, b = Shop("shop-a", "A"), Shop("shop-b", "B")
    key_a = new_key()
    a.owner_key_hash = fingerprint(key_a)
    assert owner_allowed(a, key_a)
    assert not owner_allowed(a, None) and not owner_allowed(a, "wrong")
    b.owner_key_hash = fingerprint(new_key())
    assert not owner_allowed(b, key_a)


def test_the_deployment_key_never_opens_a_shop_with_its_own_key(monkeypatch):
    monkeypatch.setenv("MUNSHI_OWNER_KEY", "deployment-key")
    unkeyed, own = Shop("shop-a", "A"), Shop("shop-b", "B")
    own.owner_key_hash = fingerprint("its-own-key")
    assert owner_allowed(unkeyed, "deployment-key") and not owner_allowed(unkeyed, "nope")
    assert not owner_allowed(own, "deployment-key") and owner_allowed(own, "its-own-key")


def test_no_keys_anywhere_is_open_for_local_use(monkeypatch):
    monkeypatch.delenv("MUNSHI_OWNER_KEY", raising=False)
    assert owner_allowed(Shop("shop-a", "A"), None)


def test_the_link_sets_a_cookie_and_cleans_the_address_bar(client):
    key = keyed("demo-test")
    opened = client.get(f"/app?shop=demo-test&key={key}", follow_redirects=False)
    assert opened.status_code == 303 and opened.headers["location"] == "/app?shop=demo-test"
    cookie = opened.headers["set-cookie"]
    assert cookie.startswith(f"{cookie_name('demo-test')}=") and "HttpOnly" in cookie
    assert "SameSite=lax" in cookie or "samesite=lax" in cookie.lower()
    # the cookie now opens the shop's data; without it, nothing
    assert client.get("/api/state?shop=demo-test").status_code == 200  # TestClient kept it
    client.cookies.clear()
    assert client.get("/api/state?shop=demo-test").status_code == 403


def test_a_wrong_key_does_not_set_a_cookie(client):
    keyed("demo-test")
    page = client.get("/app?shop=demo-test&key=guess", follow_redirects=False)
    assert page.status_code == 200 and "set-cookie" not in page.headers
    assert client.get("/api/state?shop=demo-test&key=guess").status_code == 403


def test_one_shops_cookie_does_not_open_another(client):
    key = keyed("demo-test")
    keyed("demo-other")
    client.cookies.set(cookie_name("demo-other"), key)
    assert client.get("/api/state?shop=demo-other").status_code == 403


def test_a_new_key_stops_the_old_link_at_once(client):
    old = keyed("demo-test")
    assert client.get(f"/api/state?shop=demo-test&key={old}").status_code == 200
    new = keyed("demo-test")
    assert client.get(f"/api/state?shop=demo-test&key={old}").status_code == 403
    assert client.get(f"/api/state?shop=demo-test&key={new}").status_code == 200


def test_the_fingerprint_is_never_shown(client):
    key = keyed("demo-test")
    body = client.get(f"/api/state?shop=demo-test&key={key}").text
    assert fingerprint(key) not in body and "owner_key_hash" not in body


def test_unknown_shops_are_not_created_by_requests(client):
    assert client.get("/api/state?shop=nobody-here").status_code == 404
    assert "nobody-here" not in REGISTRY.shops


def test_the_voice_socket_refuses_a_wrong_key(client):
    from starlette.websockets import WebSocketDisconnect

    keyed("demo-test")
    with pytest.raises(WebSocketDisconnect), client.websocket_connect("/ws?shop=demo-test&key=x"):
        pass


def test_the_script_makes_a_shop_and_stores_only_the_fingerprint(tmp_path):
    registry = Registry(store=FileStore(str(tmp_path)))
    link = make_link(registry, "sunita-kirana", "https://munshi.example/", name="Sunita Kirana")
    key = link.split("key=")[1]
    assert link.startswith("https://munshi.example/app?shop=sunita-kirana&key=")
    saved = (tmp_path / "sunita-kirana.json").read_text()
    assert key not in saved and fingerprint(key) in saved and "Sunita Kirana" in saved
    with pytest.raises(ValueError):
        make_link(registry, "Bad Id", "http://x")


def test_file_store_round_trip(tmp_path):
    store = FileStore(str(tmp_path))
    shop = demo_shop("demo")
    store.save("demo", shop.to_dict())
    assert store.load("demo") == shop.to_dict() and store.shop_ids() == ["demo"]
    assert store.load("missing") is None
    assert isinstance(MemoryStore().load("x"), type(None))
