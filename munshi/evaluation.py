"""Scoring for the text evaluation (scripts/eval_text.py, eval/cases.json).

A case is what the owner says (one or more messages) and what must be true afterwards:
  plan:    text that must be in the plan waiting for "haan"
  absent:  text that must not be in it (a corrected amount)
  empty:   true if nothing may be waiting
  ask:     words Munshi's last reply must contain (a question back); nothing may be waiting
  saved:   text that must be in the last saved change
  tools:   tools that must have been called
  balance: {customer: amount} owed afterwards ("Ramesh (driver)" style names)
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Observed:
    plan: list[str] = field(default_factory=list)
    reply: str = ""
    saved: list[str] = field(default_factory=list)
    tools: list[str] = field(default_factory=list)
    balances: dict[str, int] = field(default_factory=dict)


def check(case: dict, seen: Observed) -> list[str]:
    """The ways the case failed; empty when it passed."""
    problems = []
    plan = " ; ".join(seen.plan).lower()
    for text in case.get("plan", []):
        if text.lower() not in plan:
            problems.append(f"plan lacks {text!r}")
    for text in case.get("absent", []):
        if text.lower() in plan:
            problems.append(f"plan still has {text!r}")
    if (case.get("empty") or case.get("ask")) and seen.plan:
        problems.append(f"something is waiting: {seen.plan}")
    for word in case.get("ask", []):
        if word.lower() not in seen.reply.lower():
            problems.append(f"reply lacks {word!r}")
    saved = " ; ".join(seen.saved).lower()
    for text in case.get("saved", []):
        if text.lower() not in saved:
            problems.append(f"saved lacks {text!r}")
    for tool in case.get("tools", []):
        if tool not in seen.tools:
            problems.append(f"{tool} was not called")
    for name, owed in case.get("balance", {}).items():
        if seen.balances.get(name) != owed:
            problems.append(f"{name} owes {seen.balances.get(name)}, expected {owed}")
    return problems
