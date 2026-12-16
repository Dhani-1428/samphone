from product_variants import drop_cover_group_parents


def test_drops_group_collage_when_single_colors_exist():
    products = [
        {"title": "IPHONE 17 PRO MAX SILICONE CASE WITH MAGSAFE", "image": "https://x/17-com.png", "leaf_category": "Cover"},
        {"title": "IPHONE 17 PRO MAX SILICONE CASE WITH MAGSAFE - Pink", "image": "https://x/17-pnk.png", "leaf_category": "Cover"},
        {"title": "IPHONE 17 PRO MAX SILICONE CASE WITH MAGSAFE - Black", "image": "https://x/17-blk.png", "leaf_category": "Cover"},
        {"title": "IPHONE 17 PRO MAX TOUCH+LCD OLED", "image": "https://x/lcd.png"},
    ]
    out = drop_cover_group_parents(products)
    titles = [p["title"] for p in out]
    assert "IPHONE 17 PRO MAX SILICONE CASE WITH MAGSAFE" not in titles
    assert "IPHONE 17 PRO MAX SILICONE CASE WITH MAGSAFE - Pink" in titles
    assert "IPHONE 17 PRO MAX SILICONE CASE WITH MAGSAFE - Black" in titles
    assert "IPHONE 17 PRO MAX TOUCH+LCD OLED" in titles


def test_keeps_group_when_no_color_siblings():
    products = [
        {"title": "IPHONE 17 PRO MAX MAGSAFE COVER", "image": "https://x/group.png", "leaf_category": "Cover"},
    ]
    out = drop_cover_group_parents(products)
    assert len(out) == 1
