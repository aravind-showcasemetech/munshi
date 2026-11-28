"""Who may use the owner's screens.

Prototype access: one owner key per deployment (MUNSHI_OWNER_KEY), sent as `?key=` or the
`X-Munshi-Key` header, compared in constant time. Without a key set, the owner screens are open,
which is only for running on your own laptop. Sign-in per owner (Firebase phone OTP) replaces
this after the prototype.
"""

from __future__ import annotations

import logging
import os
import secrets

log = logging.getLogger("munshi.access")


def owner_key() -> str:
    return os.environ.get("MUNSHI_OWNER_KEY", "").strip()


def task_allowed(given: str | None) -> bool:
    """The nightly job's token (MUNSHI_TASK_TOKEN). Without one set, the job is refused:
    unlike the owner screens, this endpoint is never open."""
    expected = os.environ.get("MUNSHI_TASK_TOKEN", "").strip()
    if not expected:
        return False
    return secrets.compare_digest((given or "").encode(), expected.encode())


def owner_allowed(given: str | None) -> bool:
    expected = owner_key()
    if not expected:
        return True
    return secrets.compare_digest((given or "").encode(), expected.encode())
