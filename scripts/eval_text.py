"""Text evaluation: run the shop sentences in eval/cases.json through Munshi's agents with a
text model, and check what Munshi staged, asked, saved and called.

    python -m scripts.eval_text                    # the four-specialist text agent
    python -m scripts.eval_text --agent single     # one agent with every tool, like voice
    python -m scripts.eval_text --only hero --verbose

Needs MUNSHI_TEXT_MODEL and Google Cloud access (README, "Set up"). Each case starts from a
fresh demo shop. Exits with status 1 when fewer than --min percent of cases pass.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import uuid
from pathlib import Path

from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

from munshi.agent import build_single_agent, build_text_agent
from munshi.config import text_model
from munshi.evaluation import Observed, check
from munshi.state import REGISTRY
from munshi.store import MemoryStore

APP = "munshi-eval"


async def run_case(
    runner: Runner, sessions: InMemorySessionService, case: dict, verbose: bool
) -> tuple[list[str], Observed]:
    shop_id = f"demo-eval-{case['id']}"
    session = await sessions.create_session(
        app_name=APP, user_id=shop_id, session_id=str(uuid.uuid4())
    )
    seen = Observed()
    for said in case["say"]:
        if verbose:
            print(f"  owner : {said}")
        message = types.Content(role="user", parts=[types.Part(text=said)])
        reply = []
        async for event in runner.run_async(
            user_id=shop_id, session_id=session.id, new_message=message
        ):
            seen.tools += [c.name for c in event.get_function_calls()]
            if event.content and event.content.parts and event.author != "user":
                reply += [p.text for p in event.content.parts if p.text]
        seen.reply = " ".join(reply)
        if verbose:
            print(f"  munshi: {seen.reply}")
    desk = REGISTRY.desk(session.id, shop_id)
    seen.plan = [a.describe() for a in desk.plan.actions] if desk.plan else []
    seen.saved = [text for text, _ in desk.history[-1]] if desk.history else []
    ledger = desk.shop.ledger
    seen.balances = {c.display(): ledger.balance(c.id) for c in ledger.customers.values()}
    return check(case, seen), seen


async def main_async(args) -> int:
    cases = json.loads(Path(args.cases).read_text(encoding="utf-8"))
    if args.only:
        cases = [c for c in cases if c["id"] in args.only.split(",")]
    agent = build_text_agent() if args.agent == "team" else build_single_agent(text_model())
    sessions = InMemorySessionService()
    runner = Runner(app_name=APP, agent=agent, session_service=sessions)
    REGISTRY.store = MemoryStore()  # never write evaluation shops to a real store
    passed = 0
    for case in cases:
        REGISTRY.reset()
        print(f"{case['id']}: {' / '.join(case['say'])}")
        problems, _ = await run_case(runner, sessions, case, args.verbose)
        if problems:
            print("  FAIL " + "; ".join(problems))
        else:
            passed += 1
            print("  PASS")
    pct = 100 * passed / max(len(cases), 1)
    print(f"\n{passed}/{len(cases)} passed ({pct:.0f}%) with the {args.agent} agent")
    return 0 if pct >= args.min else 1


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--cases", default="eval/cases.json")
    ap.add_argument("--agent", choices=["team", "single"], default="team")
    ap.add_argument("--only", help="comma-separated case ids")
    ap.add_argument("--min", type=float, default=90.0, help="pass mark in percent")
    ap.add_argument("--verbose", action="store_true")
    sys.exit(asyncio.run(main_async(ap.parse_args())))


if __name__ == "__main__":
    main()
