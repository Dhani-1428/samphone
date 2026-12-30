from openai_voice import is_meaningful_search_query, needs_llm_parse
from weighted_search import rewrite_shop_query


def test_short_product_words_are_searchable():
    assert is_meaningful_search_query("usb")
    assert is_meaningful_search_query("lcd")
    assert is_meaningful_search_query("चार्जर")
    assert not is_meaningful_search_query("you")
    assert not is_meaningful_search_query("a")


def test_other_languages_need_catalog_translation():
    assert needs_llm_parse("आईफोन 15 का कवर")
    assert needs_llm_parse("capa iphone 15")
    assert needs_llm_parse("ecrã samsung")
    assert not needs_llm_parse("iphone 15 screen")


def test_spoken_shop_words_rewrite_to_catalog_english():
    assert "iPhone" in rewrite_shop_query("आईफोन 15 का कवर")
    assert "cover" in rewrite_shop_query("आईफोन 15 का कवर").lower()
    assert rewrite_shop_query("चार्जर") == "charger"
    assert "screen" in rewrite_shop_query("ecrã iPhone 14").lower()
    assert "soft jelly" in rewrite_shop_query("capa iphone 15").lower()
