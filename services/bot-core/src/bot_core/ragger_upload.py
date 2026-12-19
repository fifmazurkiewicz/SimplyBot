"""Kompatybilny import; transport Raggera jest w :mod:`bot_core.ragger_client`."""

from bot_core.group_documents import GROUP_ID as TARGET_GROUP
from bot_core.ragger_client import UPLOAD_TIMEOUT_S, upload_pdf

__all__ = ["TARGET_GROUP", "UPLOAD_TIMEOUT_S", "upload_pdf"]
