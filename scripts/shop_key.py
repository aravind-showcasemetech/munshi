"""Create a shop, or give a shop a new access key, and print the owner's link.

    python -m scripts.shop_key demo --base-url https://<your service url>
    python -m scripts.shop_key sunita-kirana --name "Sunita Kirana"
    python -m scripts.shop_key demo --reset-demo     # put the made-up demo data back too

It writes to the store in your settings (MUNSHI_STORE): "file" on your laptop, "firestore" for
the deployed app (with GOOGLE_CLOUD_PROJECT set and `gcloud auth application-default login`).
The key is shown once and only its fingerprint is stored. Running it again for the same shop
replaces the key, so the old link stops working.
"""

from __future__ import annotations

import argparse
import sys

from munshi.access import fingerprint, new_key
from munshi.shop import Shop, demo_shop
from munshi.site import valid_shop_id
from munshi.state import REGISTRY, Registry


def make_link(
    registry: Registry, shop_id: str, base_url: str, name: str = "", reset_demo: bool = False
) -> str:
    if not valid_shop_id(shop_id):
        raise ValueError("Shop ids use lower-case letters, digits and hyphens, e.g. sunita-kirana")
    if reset_demo:
        shop = demo_shop(shop_id, registry.today)
    else:
        shop = registry.find_shop(shop_id) or Shop(shop_id, name or shop_id, today=registry.today)
    if name:
        shop.name = name
    key = new_key()
    shop.owner_key_hash = fingerprint(key)
    registry.shops[shop_id] = shop
    registry.store.save(shop_id, shop.to_dict())
    return f"{base_url.rstrip('/')}/app?shop={shop_id}&key={key}"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("shop", help="shop id, e.g. demo or sunita-kirana")
    ap.add_argument("--name", default="", help="the shop's name, shown on its website")
    ap.add_argument("--base-url", default="http://localhost:8080")
    ap.add_argument("--reset-demo", action="store_true", help="also reset it to the demo data")
    args = ap.parse_args()
    try:
        link = make_link(REGISTRY, args.shop, args.base_url, args.name, args.reset_demo)
    except ValueError as exc:
        sys.exit(str(exc))
    print(f"Owner link for {args.shop} (shown once; share it only with the owner):\n\n  {link}\n")
    print("Running this again makes a new key and the old link stops working.")


if __name__ == "__main__":
    main()
