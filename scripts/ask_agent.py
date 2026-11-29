"""Talk to the text agent deployed on Agent Runtime, from your computer.

    python -m scripts.ask_agent <reasoning engine id>          # type, press Enter; "exit" ends
    python -m scripts.ask_agent <id> --say "Kavita ne 300 liya" --say "haan"

The whole run is one session, so "haan" confirms what the turn before staged. The shop is the
user id: one starting with "demo" (the default, demo-text) gets the made-up demo shop. Needs
requirements-deploy.txt, `gcloud auth application-default login`, and GOOGLE_CLOUD_PROJECT
(from .env, or --project).
"""

from __future__ import annotations

import argparse
import os
import re

from dotenv import load_dotenv


def resource_name(engine: str, project: str, location: str) -> str:
    """Accepts the full resource name, "reasoningEngines/<id>" or just the id."""
    if engine.startswith("projects/"):
        return engine
    engine_id = engine.rsplit("/", 1)[-1]
    if not re.fullmatch(r"\d+", engine_id):
        raise SystemExit(f"Not a reasoning engine id: {engine}")
    return f"projects/{project}/locations/{location}/reasoningEngines/{engine_id}"


def lines_from_event(event: dict) -> list[str]:
    """What to print for one streamed event: the agent's words, and the tools it called."""
    author = event.get("author", "agent")
    out = []
    for part in (event.get("content") or {}).get("parts") or []:
        if part.get("text"):
            out.append(f"{author}: {part['text'].strip()}")
        elif part.get("function_call"):
            out.append(f"  [{author} calls {part['function_call'].get('name')}]")
    error = event.get("error_message") or event.get("error") or event.get("message")
    if error and not out:
        code = event.get("error_code") or event.get("code") or ""
        out.append(f"{author}: [error {code}] {error}".replace("error ]", "error]"))
    return out


def main() -> None:
    load_dotenv()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("engine", help="reasoning engine id (the number at the end of its name)")
    ap.add_argument("--user", default="demo-text", help="user id, which is also the shop id")
    ap.add_argument("--project", default=os.environ.get("GOOGLE_CLOUD_PROJECT", ""))
    ap.add_argument("--location", default="us-central1")
    ap.add_argument("--say", action="append", help="a message to send; repeat for several")
    ap.add_argument("--raw", action="store_true", help="also print every event as it arrives")
    args = ap.parse_args()
    if not args.project:
        raise SystemExit("Set GOOGLE_CLOUD_PROJECT or pass --project.")

    import agentplatform  # from requirements-deploy.txt

    client = agentplatform.Client(project=args.project, location=args.location)
    runtime = client.runtimes.get(name=resource_name(args.engine, args.project, args.location))
    session = runtime.create_session(user_id=args.user)
    session_id = session["id"] if isinstance(session, dict) else session.id
    print(f"Session {session_id} for shop {args.user}. Type a sentence; 'exit' ends.\n")

    messages = iter(args.say) if args.say else None
    while True:
        if messages is not None:
            text = next(messages, None)
            if text is None:
                break
            print(f"you: {text}")
        else:
            text = input("you: ").strip()
            if text.lower() in ("exit", "quit", ""):
                break
        events = 0
        for event in runtime.stream_query(user_id=args.user, session_id=session_id, message=text):
            events += 1
            if args.raw:
                print("  raw:", str(event)[:600])
            for line in lines_from_event(event if isinstance(event, dict) else {"raw": event}):
                print(line)
        if not events:
            print("(no reply; check the agent's logs)")
        print()


if __name__ == "__main__":
    main()
