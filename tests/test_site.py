"""The shop's public website."""

from datetime import date

from conftest import owner_speaks
from fastapi.testclient import TestClient

from munshi import tools
from munshi import tools_catalogue as cat
from munshi.shop import Shop, demo_shop
from munshi.site import render_shop_page, valid_shop_id, whatsapp_link
from munshi.state import REGISTRY

SAT = date(2026, 11, 28)
SUN = date(2026, 11, 29)


def client():
    from munshi.server import app

    return TestClient(app)


def test_page_shows_prices_stock_and_offers():
    shop = demo_shop("demo", lambda: SAT)
    paneer = shop.catalogue.find("Paneer")[0]
    shop.catalogue.set_stock(paneer.id, False)
    shop.catalogue.add_offer("Diwali pe 10% off")
    html = render_shop_page(shop, SAT)
    assert "Sunita Kirana" in html and "Open today" in html
    assert "₹90/200g" in html and "Out of stock" in html
    assert "Diwali pe 10% off" in html
    assert html.index("Atta") < html.index("Paneer")  # in-stock items first


def test_closed_today_is_shown():
    shop = demo_shop("demo", lambda: SUN)
    shop.catalogue.closed_days = [6]
    assert "Closed today (Sunday)" in render_shop_page(shop, SUN)


def test_spoken_text_is_escaped():
    shop = Shop("s1", "<b>Shop</b>")
    shop.catalogue.add_item('<script>alert("x")</script>', 10)
    shop.catalogue.add_offer("<img src=x onerror=alert(1)>")
    html = render_shop_page(shop, SAT)
    assert "<script>alert" not in html and "<img src=x" not in html
    assert "&lt;script&gt;" in html


def test_whatsapp_link_only_with_a_number():
    shop = demo_shop("demo", lambda: SAT)
    assert "wa.me" not in render_shop_page(shop, SAT)
    shop.phone = "+91 90000 00000"
    assert "https://wa.me/919000000000?text=" in render_shop_page(shop, SAT)
    assert whatsapp_link("", "hi") == "https://wa.me/?text=hi"


def test_shop_ids_are_checked():
    assert valid_shop_id("demo-1") and valid_shop_id("sunita-kirana")
    assert not valid_shop_id("../etc") and not valid_shop_id("A b") and not valid_shop_id("")


def test_public_route_and_visits(ctx):
    c = client()
    assert c.get("/shop/demo-test").status_code == 200
    c.get("/shop/demo-test")
    assert REGISTRY.shop("demo-test").visits[REGISTRY.today().isoformat()] == 2
    assert c.get("/shop/nobody-here").status_code == 404
    assert c.get("/shop/Bad..Id").status_code == 404


def test_a_confirmed_change_shows_on_the_site(ctx):
    owner_speaks(ctx)
    cat.propose_stock("Paneer", False, tool_context=ctx)
    assert "Out of stock" not in client().get("/shop/demo-test").text  # not before "haan"
    owner_speaks(ctx)
    tools.confirm_plan(tool_context=ctx)
    assert "Out of stock" in client().get("/shop/demo-test").text
