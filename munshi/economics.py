"""AI cost per shop against what a shop pays: the table for the jury's "unit economics" ask."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Plan:
    price_inr: float = 299.0  # per month, for shops above the free allowance (a suggestion)
    free_actions_per_day: int = 5


@dataclass
class Row:
    actions_per_day: int
    ai_cost_inr: float
    revenue_inr: float

    @property
    def margin_inr(self) -> float:
        return self.revenue_inr - self.ai_cost_inr

    @property
    def margin_pct(self) -> float | None:
        return None if self.revenue_inr == 0 else 100 * self.margin_inr / self.revenue_inr


def monthly(
    actions_per_day: int,
    cost_per_action_usd: float,
    summary_cost_usd: float,
    usd_inr: float,
    plan: Plan,
    days: int = 30,
) -> Row:
    """One shop for a month: AI cost of its voice actions plus a nightly summary."""
    usd = days * (actions_per_day * cost_per_action_usd + summary_cost_usd)
    pays = actions_per_day > plan.free_actions_per_day
    return Row(actions_per_day, usd * usd_inr, plan.price_inr if pays else 0.0)


def table(rows: list[Row], plan: Plan) -> str:
    lines = [
        f"Plan: free up to {plan.free_actions_per_day} voice actions a day, then "
        f"₹{plan.price_inr:,.0f} a month.",
        "",
        "| Voice actions a day | AI cost a month | Shop pays | Margin |",
        "|---|---|---|---|",
    ]
    for r in rows:
        margin = (
            "free tier" if r.margin_pct is None else f"₹{r.margin_inr:,.0f} ({r.margin_pct:.0f}%)"
        )
        lines.append(
            f"| {r.actions_per_day} | ₹{r.ai_cost_inr:,.0f} | ₹{r.revenue_inr:,.0f} | {margin} |"
        )
    return "\n".join(lines)
