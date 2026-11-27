import os
from types import SimpleNamespace

import pytest

os.environ.setdefault("MUNSHI_LIVE_MODEL", "test-live-model")


@pytest.fixture
def ctx():
    """A stand-in for ADK's ToolContext: the tools only read session.id."""
    from munshi import shop

    session_id = "test-session"
    shop.forget(session_id)
    yield SimpleNamespace(session=SimpleNamespace(id=session_id))
    shop.forget(session_id)


def owner_speaks(ctx):
    from munshi.shop import shop_for

    shop_for(ctx.session.id).owner_turn += 1
