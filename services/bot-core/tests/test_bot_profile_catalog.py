"""Walidacja katalogu profili."""

import pytest
from bot_core.bot_profile.catalog import BotProfileCatalog, profiles_from_json


def test_fixture_catalog_has_single_default() -> None:
    raw = """[
      {"id": "prof_a", "name": "A", "elevenlabs_voice_id": "", "speech_rate": 1.0, "default": true},
      {"id": "prof_b", "name": "B", "elevenlabs_voice_id": "", "speech_rate": 1.0, "default": false}
    ]"""
    cat = BotProfileCatalog(profiles_from_json(raw))
    assert cat.default.id == "prof_a"


def test_rejects_duplicate_ids() -> None:
    raw = """[
      {"id": "prof_a", "name": "A", "elevenlabs_voice_id": "", "speech_rate": 1.0, "default": true},
      {"id": "prof_a", "name": "B", "elevenlabs_voice_id": "", "speech_rate": 1.0, "default": false}
    ]"""
    with pytest.raises(ValueError):
        profiles_from_json(raw)
