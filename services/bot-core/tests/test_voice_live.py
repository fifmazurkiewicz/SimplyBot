"""D-109: Gemini Live — sesja, narzędzie ask_simplybot, transkrypty, tryb w ustawieniach."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import httpx
import pytest
from bot_core import gemini_live
from bot_core.routers import voice_live
from fastapi.testclient import TestClient

from .auth_helpers import authed_client, settings

SETTINGS_URL = "/v1/me/voice-settings"


@pytest.fixture(autouse=True)
def _reset_throttle() -> None:
    voice_live._recent_sessions.clear()


def _client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, **overrides: Any) -> TestClient:
    minted: list[dict[str, Any]] = []

    def fake_mint(api_key: str, model: str, *, max_call_s: int, **extra: Any) -> dict[str, str]:
        minted.append({"key": api_key, "model": model, "max_call_s": max_call_s, **extra})
        return {"token": "auth_tokens/ephemeral-1", "expires_at": "2030-01-01T00:00:00Z"}

    monkeypatch.setattr(gemini_live, "mint_token", fake_mint)
    app_settings = settings(tmp_path, gemini_api_key="server-side-key", **overrides)
    client = authed_client(tmp_path, role="user", app_settings=app_settings)
    client.minted = minted
    return client


def _start(client: TestClient) -> dict[str, Any]:
    response = client.post("/v1/live/sessions")
    assert response.status_code == 201, response.text
    body: dict[str, Any] = response.json()
    return body


def test_voice_mode_defaults_to_chained_and_is_saved_per_account(tmp_path: Path) -> None:
    user = authed_client(tmp_path, role="user")
    assert user.get(SETTINGS_URL).json()["voice_mode"] == "chained_elevenlabs"
    assert user.get(f"{SETTINGS_URL}/effective").json()["voice_mode"] == "chained_elevenlabs"

    saved = user.put(SETTINGS_URL, json={"voice_mode": "gemini_live", "speech_rate": 1.1})
    assert saved.status_code == 200
    assert user.get(SETTINGS_URL).json()["voice_mode"] == "gemini_live"
    assert user.get(f"{SETTINGS_URL}/effective").json()["voice_mode"] == "gemini_live"

    assert user.put(SETTINGS_URL, json={"voice_mode": "bogus"}).status_code == 422
    user.delete(SETTINGS_URL)
    assert user.get(SETTINGS_URL).json()["voice_mode"] == "chained_elevenlabs"


def test_session_returns_ephemeral_token_and_never_the_api_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = _client(tmp_path, monkeypatch, voice_max_call_s=45)
    body = _start(client)
    assert body["token"] == "auth_tokens/ephemeral-1"
    assert body["model"] == "gemini-4-live"
    assert body["max_call_s"] == 45
    assert "server-side-key" not in client.post("/v1/live/sessions").text
    assert client.minted[0]["max_call_s"] == 45
    stored = client.app.state.store.get(body["conversation_id"])  # type: ignore[attr-defined]
    assert stored.channel == "voice" and stored.live


def test_prompt_forbids_own_knowledge_and_requires_tool(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    body = _start(_client(tmp_path, monkeypatch))
    prompt = body["system_instruction"]
    assert "ask_simplybot" in prompt
    assert "Nie masz własnej wiedzy" in prompt
    assert "nie zakładaj, o który produkt chodzi" in prompt
    assert "przekażę sprawę konsultantowi" in prompt
    assert body["tool"]["name"] == "ask_simplybot"


def test_session_without_gemini_key_is_503(tmp_path: Path) -> None:
    client = authed_client(tmp_path, role="user", app_settings=settings(tmp_path))
    assert client.post("/v1/live/sessions").status_code == 503


def test_session_requires_login(tmp_path: Path) -> None:
    from bot_core.main import create_app

    client = TestClient(create_app(settings(tmp_path, gemini_api_key="k")))
    assert client.post("/v1/live/sessions").status_code == 401


def test_token_failure_is_502_without_provider_details(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def boom(*_a: Any, **_k: Any) -> dict[str, str]:
        raise gemini_live.LiveTokenError("token request rejected (status=403)")

    app_settings = settings(tmp_path, gemini_api_key="k")
    client = authed_client(tmp_path, role="user", app_settings=app_settings)
    monkeypatch.setattr(gemini_live, "mint_token", boom)
    response = client.post("/v1/live/sessions")
    assert response.status_code == 502
    assert "403" not in response.text


def test_sessions_are_rate_limited_per_account(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = _client(tmp_path, monkeypatch)
    for _ in range(voice_live.SESSIONS_PER_MINUTE):
        assert client.post("/v1/live/sessions").status_code == 201
    assert client.post("/v1/live/sessions").status_code == 429


def test_ask_runs_the_text_turn_and_clarifies_product_instead_of_guessing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = _client(tmp_path, monkeypatch)
    cid = _start(client)["conversation_id"]
    result = client.post(f"/v1/live/{cid}/ask", json={"query": "ile kosztuje przelew?"})
    assert result.status_code == 200, result.text
    body = result.json()
    assert body["answer"].strip()
    conversation = client.app.state.store.get(cid)  # type: ignore[attr-defined]
    roles = [t.role for t in conversation.turns]
    assert roles == ["user", "bot"]
    assert conversation.turns[0].text == "ile kosztuje przelew?"
    # Ścieżka tury zapisuje ślad dla Debug, jak w czacie.
    assert conversation.turns[1].debug_trace is not None


def test_transcripts_of_both_sides_are_stored_for_conversations_and_debug(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = _client(tmp_path, monkeypatch)
    cid = _start(client)["conversation_id"]
    assert (
        client.post(
            f"/v1/live/{cid}/transcript", json={"role": "user", "text": "dzień dobry"}
        ).status_code
        == 204
    )
    assert (
        client.post(
            f"/v1/live/{cid}/transcript", json={"role": "bot", "text": "Słucham."}
        ).status_code
        == 204
    )
    conversation = client.app.state.store.get(cid)  # type: ignore[attr-defined]
    assert [(t.role, t.text, t.intent) for t in conversation.turns] == [
        ("user", "dzień dobry", "live_speech"),
        ("bot", "Słucham.", "live_speech"),
    ]
    assert (
        client.post(f"/v1/live/{cid}/transcript", json={"role": "x", "text": "a"}).status_code
        == 422
    )


def test_ordinary_voice_and_text_conversations_are_not_reachable_via_live_endpoints(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = _client(tmp_path, monkeypatch)
    text_id = client.post("/v1/conversations", json={"channel": "text"}).json()["conversation_id"]
    assert client.post(f"/v1/live/{text_id}/ask", json={"query": "hej"}).status_code == 404
    assert (
        client.post(
            f"/v1/live/{text_id}/transcript", json={"role": "user", "text": "a"}
        ).status_code
        == 404
    )


def test_other_accounts_live_conversation_is_404(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    owner = _client(tmp_path, monkeypatch)
    cid = _start(owner)["conversation_id"]
    from .auth_helpers import ADMIN_LOGIN, ADMIN_PASSWORD, login

    other = TestClient(owner.app)
    login(other, ADMIN_LOGIN, ADMIN_PASSWORD)
    assert other.post(f"/v1/live/{cid}/ask", json={"query": "hej"}).status_code == 404


def test_call_limit_closes_the_tool_and_transcript_endpoints(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = _client(tmp_path, monkeypatch, voice_max_call_s=10)
    cid = _start(client)["conversation_id"]
    conversation = client.app.state.store.get(cid)  # type: ignore[attr-defined]
    conversation.created_at = "2000-01-01T00:00:00+00:00"
    assert client.post(f"/v1/live/{cid}/ask", json={"query": "hej"}).status_code == 409
    assert (
        client.post(f"/v1/live/{cid}/transcript", json={"role": "user", "text": "a"}).status_code
        == 409
    )


def test_ask_count_is_capped_per_call(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    client = _client(tmp_path, monkeypatch)
    cid = _start(client)["conversation_id"]
    client.app.state.store.get(cid).live_asks = voice_live.MAX_ASKS_PER_CALL  # type: ignore[attr-defined]
    assert client.post(f"/v1/live/{cid}/ask", json={"query": "hej"}).status_code == 429


def test_mint_token_sends_locked_config_and_hides_provider_body() -> None:
    seen: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["key"] = request.headers.get("x-goog-api-key")
        seen["body"] = request.read().decode()
        return httpx.Response(200, json={"name": "auth_tokens/abc"})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    out = gemini_live.mint_token("k", "gemini-4-live", max_call_s=60, client=client)
    assert out["token"] == "auth_tokens/abc"
    assert seen["key"] == "k"
    assert "ask_simplybot" in seen["body"] and "models/gemini-4-live" in seen["body"]

    failing = httpx.Client(
        transport=httpx.MockTransport(lambda _r: httpx.Response(403, text="secret provider body"))
    )
    with pytest.raises(gemini_live.LiveTokenError) as info:
        gemini_live.mint_token("k", "m", max_call_s=60, client=failing)
    assert "secret" not in str(info.value)


def test_mode_is_stored_per_conversation_and_visible_to_admin(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = _client(tmp_path, monkeypatch)
    # Domyślny tryb konta = chained; jawny tryb rozmowy wygrywa z ustawieniem konta.
    client.put(SETTINGS_URL, json={"voice_mode": "gemini_live"})
    default_id = client.post("/v1/conversations", json={"channel": "voice"}).json()[
        "conversation_id"
    ]
    explicit_id = client.post(
        "/v1/conversations", json={"channel": "voice", "voice_mode": "chained_elevenlabs"}
    ).json()["conversation_id"]
    text_id = client.post("/v1/conversations", json={"channel": "text"}).json()["conversation_id"]
    live_id = _start(client)["conversation_id"]
    store = client.app.state.store  # type: ignore[attr-defined]
    assert store.get(default_id).voice_mode == "gemini_live"
    assert store.get(explicit_id).voice_mode == "chained_elevenlabs"
    assert store.get(text_id).voice_mode is None
    assert store.get(live_id).voice_mode == "gemini_live"

    from .auth_helpers import ADMIN_LOGIN, ADMIN_PASSWORD, login

    admin = TestClient(client.app)
    login(admin, ADMIN_LOGIN, ADMIN_PASSWORD)
    assert admin.get(f"/v1/admin/conversations/{live_id}").json()["voice_mode"] == "gemini_live"
    assert (
        admin.get(f"/v1/admin/conversations/{explicit_id}/debug").json()["voice_mode"]
        == "chained_elevenlabs"
    )
    listed = {
        i["conversation_id"]: i
        for i in admin.get("/v1/admin/conversations").json()["conversations"]
    }
    assert listed[explicit_id]["voice_mode"] == "chained_elevenlabs"


def test_live_session_uses_profile_chosen_for_this_conversation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = _client(tmp_path, monkeypatch)
    response = client.post("/v1/live/sessions", json={"profile_id": "prof_casual"})
    assert response.status_code == 201
    stored = client.app.state.store.get(response.json()["conversation_id"])  # type: ignore[attr-defined]
    assert stored.profile_id == "prof_casual"
    assert client.post("/v1/live/sessions", json={"profile_id": "nope"}).status_code == 422


def test_goodbye_via_ask_ends_the_call_and_farewell_is_still_stored(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = _client(tmp_path, monkeypatch)
    cid = _start(client)["conversation_id"]
    result = client.post(f"/v1/live/{cid}/ask", json={"query": "to wszystko, do widzenia"})
    assert result.json()["end_conversation"] is True
    conversation = client.app.state.store.get(cid)  # type: ignore[attr-defined]
    assert conversation.ended is True
    # Pożegnanie padło głosem już po ended: musi się jeszcze zapisać.
    assert (
        client.post(
            f"/v1/live/{cid}/transcript", json={"role": "bot", "text": "Do widzenia!"}
        ).status_code
        == 204
    )
    assert client.post(f"/v1/live/{cid}/ask", json={"query": "jeszcze"}).status_code == 409


def test_thanks_followed_by_a_question_does_not_end_the_call(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = _client(tmp_path, monkeypatch)
    cid = _start(client)["conversation_id"]
    result = client.post(f"/v1/live/{cid}/ask", json={"query": "dziękuję, a ile kosztuje przelew?"})
    assert result.json()["end_conversation"] is False
    assert client.app.state.store.get(cid).ended is False  # type: ignore[attr-defined]


def test_end_call_tool_marks_conversation_ended_and_is_idempotent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = _client(tmp_path, monkeypatch)
    cid = _start(client)["conversation_id"]
    assert client.post(f"/v1/live/{cid}/end").status_code == 204
    assert client.post(f"/v1/live/{cid}/end").status_code == 204
    assert client.app.state.store.get(cid).ended is True  # type: ignore[attr-defined]


def test_end_call_is_not_available_for_foreign_or_ordinary_conversations(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = _client(tmp_path, monkeypatch)
    assert client.post("/v1/live/nie-ma/end").status_code == 404


def test_session_locks_end_call_tool_and_prompt_requires_it_after_farewell(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    session = _start(_client(tmp_path, monkeypatch))
    assert [t["name"] for t in session["tools"]] == ["ask_simplybot", "end_call"]
    prompt = session["system_instruction"]
    assert "end_call" in prompt and "dziękuję, a ile kosztuje" in prompt
    config = gemini_live.live_config("gemini-4-live")
    assert config["tools"][0]["functionDeclarations"] == gemini_live.TOOL_DECLARATIONS
