from contextlib import asynccontextmanager

import httpx
import pytest
from nicegui import ui
from nicegui.testing import general
from nicegui.testing.user import User

from markcom.own_origin import LOOPBACK
from markcom.ui_server import create_app

PORT = 8765


@pytest.fixture
def serve(monkeypatch):
    @asynccontextmanager
    async def serve_page(root):
        monkeypatch.setenv("NICEGUI_USER_SIMULATION", "true")
        # User swaps in own notify and navigate; restore NiceGUI's after.
        monkeypatch.setattr(ui, "notify", ui.notify)
        monkeypatch.setattr(ui, "navigate", ui.navigate)
        with general.nicegui_reset_globals():
            app = create_app(root, "App", LOOPBACK, PORT)
            async with (
                app.router.lifespan_context(app),
                httpx.AsyncClient(
                    transport=httpx.ASGITransport(app), base_url=f"http://{LOOPBACK}:{PORT}"
                ) as client,
            ):
                yield User(client)

    return serve_page
