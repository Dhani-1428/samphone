from services.catalog_service import model_matches_brand_request


def test_honor_models_are_not_only_huawei():
    assert model_matches_brand_request("Honor 400", "Huawei", "honor")
    assert model_matches_brand_request("Huawei Honor 200 Pro", "Huawei", "honor")
    assert not model_matches_brand_request("Huawei P50", "Huawei", "honor")


def test_oppo_reno_slug_matches_oppo_catalog():
    assert model_matches_brand_request("Oppo Reno 8", "Oppo", "oppo-reno")
    assert model_matches_brand_request("Oppo A54", "Oppo", "oppo")


def test_mislabelled_iphone_and_oneplus_rows():
    assert model_matches_brand_request("15 PRO", "Other", "iphone")
    assert model_matches_brand_request("I PHONE 13", "Other", "apple")
    assert model_matches_brand_request("One Plus 13R", "Other", "oneplus")
    assert not model_matches_brand_request("15 PRO", "Other", "samsung")
