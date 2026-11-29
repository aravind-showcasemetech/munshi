"""Which Gemini models answer for this project, and where: one short prompt to each.

    python -m scripts.check_models --project <id> --models <model> <model> ... [--locations ...]

A model can be in the catalogue and still not be served in a region for your project; this says
which ones reply, so MUNSHI_TEXT_MODEL and MUNSHI_LIVE_MODEL can be chosen with certainty. Text
models only (the live model is checked by the voice app). Uses your application default
credentials; each check is one tiny request.
"""

from __future__ import annotations

import argparse
import os
import time

from dotenv import load_dotenv


def main() -> None:
    load_dotenv()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--project", default=os.environ.get("GOOGLE_CLOUD_PROJECT", ""))
    ap.add_argument("--locations", nargs="+", default=["us-central1", "global"])
    ap.add_argument("--models", nargs="+", required=True)
    args = ap.parse_args()
    if not args.project:
        raise SystemExit("Set GOOGLE_CLOUD_PROJECT or pass --project.")

    from google import genai

    for location in args.locations:
        client = genai.Client(vertexai=True, project=args.project, location=location)
        for model in args.models:
            start = time.monotonic()
            try:
                reply = client.models.generate_content(model=model, contents="Reply with: OK")
                ms = (time.monotonic() - start) * 1000
                text = (reply.text or "").strip().replace("\n", " ")[:20]
                print(f"OK    {location:12} {model:28} {ms:6.0f} ms  {text}")
            except Exception as exc:  # noqa: BLE001  (report every failure the same way)
                reason = getattr(exc, "status", None) or type(exc).__name__
                print(f"FAIL  {location:12} {model:28} {reason}")


if __name__ == "__main__":
    main()
