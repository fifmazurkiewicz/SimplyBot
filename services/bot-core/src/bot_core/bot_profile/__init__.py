"""Katalog profili bota (CORE-13, D-60): głos, tempo, prompt głosowy."""

from bot_core.bot_profile.catalog import BotProfile, BotProfileCatalog, load_default_profiles
from bot_core.bot_profile.store import BotProfileStore

__all__ = ["BotProfile", "BotProfileCatalog", "BotProfileStore", "load_default_profiles"]
