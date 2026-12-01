from bot_core.knowledge import Hit
from bot_core.knowledge_grounding import hits_cover_query, salient_query_terms

HIT_SEPA = Hit(
    "fees",
    "Przelewy",
    "Przelew SEPA w euro: prowizja 9,90 PLN.",
    "§ 2",
    1.0,
)


def test_blik_missing_from_hits() -> None:
    assert not hits_cover_query("ile kosztuje przelew blik?", [HIT_SEPA])
    assert salient_query_terms("ile kosztuje przelew blik?") == frozenset({"blik"})


def test_blik_present_in_hits() -> None:
    hit = Hit("blik", "BLIK", "Przelew BLIK: 0 PLN.", "§ 1", 1.0)
    assert hits_cover_query("ile kosztuje przelew blik?", [hit])
