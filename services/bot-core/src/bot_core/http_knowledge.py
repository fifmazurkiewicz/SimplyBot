"""Kompatybilny import; transport Raggera jest w :mod:`bot_core.ragger_client`."""

from bot_core.ragger_client import HttpRaggerClient

HttpKnowledgeClient = HttpRaggerClient

__all__ = ["HttpKnowledgeClient"]
