import os
from types import SimpleNamespace

import pytest

os.environ.setdefault("MUNSHI_LIVE_MODEL", "test-live-model")
os.environ.setdefault("MUNSHI_TEXT_MODEL", "test-text-model")


@pytest.fixture
def ctx():
    """A stand-in for ADK's ToolContext: the tools read session.id (the conversation) and
    session.user_id (the shop)."""
    from munshi.state import REGISTRY
    from munshi.store import MemoryStore

    REGISTRY.reset()
    REGISTRY.store = MemoryStore()  # nothing saved by one test leaks into the next
    yield SimpleNamespace(session=SimpleNamespace(id="test-session", user_id="demo-test"))
    REGISTRY.reset()


def owner_speaks(ctx):
    from munshi.state import desk_for

    desk_for(ctx).owner_turn += 1


def desk(ctx):
    from munshi.state import desk_for

    return desk_for(ctx)
