"""Never let a unit/API test reach a live HTTP provider, even with a local key."""

import httpx
import pytest


@pytest.fixture(autouse=True)
def forbid_live_http(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    # Opt-in live Ragger smoke (skip without env) must reach the network.
    if request.node.get_closest_marker("live_network"):
        return

    def forbidden(*args: object, **kwargs: object) -> httpx.Response:
        raise AssertionError("Live HTTP forbidden in tests; inject MockTransport")

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", forbidden)
    # Async transport would also bypass the sync guard (CORE-08 / network regression).
    if hasattr(httpx, "AsyncHTTPTransport"):

        async def async_forbidden(*args: object, **kwargs: object) -> httpx.Response:
            raise AssertionError("Live async HTTP forbidden in tests; inject MockTransport")

        monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", async_forbidden)
