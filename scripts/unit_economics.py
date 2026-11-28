"""Print AI cost per shop a month against the plan price, as a Markdown table.

    python -m scripts.unit_economics                      # list-price estimate
    python -m scripts.unit_economics --cost-per-action 0.0041 --price 299 --free 5
    python -m scripts.unit_economics --from-bench bench-results.csv   # measured cost

The default cost per action (US$0.0055) is the deck's estimate: about 10 s spoken in, 6 s spoken
back and 2,000 tokens of instructions and context, at Live API list prices. Replace it with the
measured number from scripts/bench_voice.py.
"""

from __future__ import annotations

import argparse
import csv

from munshi.costs import usd_inr
from munshi.economics import Plan, monthly, table


def measured_cost(path: str) -> float:
    with open(path, newline="", encoding="utf-8") as f:
        costs = [float(r["cost_usd"]) for r in csv.DictReader(f) if r.get("cost_usd")]
    if not costs:
        raise SystemExit(f"No cost_usd values in {path}")
    return sum(costs) / len(costs)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--cost-per-action", type=float, default=0.0055, help="US$ per voice action")
    ap.add_argument("--from-bench", help="results CSV from scripts/bench_voice.py")
    ap.add_argument("--summary-cost", type=float, default=0.024, help="US$ per nightly summary")
    ap.add_argument("--actions", default="5,10,20,40", help="voice actions a day, comma-separated")
    ap.add_argument("--price", type=float, default=299.0, help="₹ a month for paying shops")
    ap.add_argument("--free", type=int, default=5, help="free voice actions a day")
    ap.add_argument("--usd-inr", type=float, default=None, help="rupees per US$")
    args = ap.parse_args()

    per_action = measured_cost(args.from_bench) if args.from_bench else args.cost_per_action
    rate = args.usd_inr or usd_inr()
    plan = Plan(args.price, args.free)
    rows = [
        monthly(int(n), per_action, args.summary_cost, rate, plan) for n in args.actions.split(",")
    ]
    print(f"Cost per voice action: US${per_action:.4f} (₹{per_action * rate:.2f}) at ₹{rate}/US$\n")
    print(table(rows, plan))


if __name__ == "__main__":
    main()
