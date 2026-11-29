"""Eskalacja rozmowy (CORE-09, D-46): polityka sygnałów + magazyn zgłoszeń."""

from bot_core.escalation.policy import EscalationSignal, detect_escalation
from bot_core.escalation.store import EscalationRecord, EscalationStore, TranscriptLine

__all__ = [
    "EscalationRecord",
    "EscalationSignal",
    "EscalationStore",
    "TranscriptLine",
    "detect_escalation",
]
