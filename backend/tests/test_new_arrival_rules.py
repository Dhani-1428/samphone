"""New Arrival membership: non-parts auto, parts only when admin flags."""
from new_arrival_rules import (
    collect_from_catalog_rows,
    product_is_part,
    select_new_arrivals,
)


def _p(wc_id: int, title: str, *, category: str, top: str, new: bool = False, created: str = "2026-06-01"):
    return {
        "id": f"id-{wc_id}",
        "wc_id": wc_id,
        "title": title,
        "category": category,
        "taxonomy_top": top,
        "new_arrival": new,
        "created_at": created,
    }


def test_parts_vs_non_parts():
    assert product_is_part(_p(1, "IPHONE 15 LCD", category="Phone Parts", top="parts"))
    assert product_is_part(_p(2, "IPHONE 17E CAMERA LENS PACK", category="Accessories", top="parts"))
    assert not product_is_part(_p(3, "IPHONE 15 SILICONE SOFT JELLY BLACK", category="Accessories", top="accessories"))
    assert not product_is_part(_p(4, "UZO SIM CARD", category="Cards", top="accessories"))
    assert not product_is_part(_p(5, "SCREWDRIVER SET", category="Repairing Tools", top="accessories"))


def test_unflagged_parts_are_excluded():
    newest = [
        _p(10, "IPHONE 15 LCD", category="Phone Parts", top="parts", created="2026-12-01"),
        _p(11, "MAGSAFE COVER BLACK", category="Accessories", top="accessories", created="2026-12-02"),
        _p(12, "POWER BANK 20000", category="Accessories", top="accessories", created="2026-12-03"),
    ]
    out = select_new_arrivals(newest_non_parts=newest, flagged_parts=[], cap=200)
    ids = [p["wc_id"] for p in out]
    assert 10 not in ids
    assert ids == [12, 11]


def test_admin_flagged_parts_are_included():
    newest = [
        _p(11, "MAGSAFE COVER BLACK", category="Accessories", top="accessories", created="2026-12-02"),
    ]
    flagged = [
        _p(10, "IPHONE 15 LCD", category="Phone Parts", top="parts", new=True, created="2026-11-01"),
    ]
    out = select_new_arrivals(newest_non_parts=newest, flagged_parts=flagged, cap=200)
    ids = [p["wc_id"] for p in out]
    assert 10 in ids
    assert 11 in ids


def test_cap_keeps_flagged_parts():
    auto = [
        _p(100 + i, f"COVER {i}", category="Accessories", top="accessories", created=f"2026-12-{i+1:02d}")
        for i in range(5)
    ]
    flagged = [
        _p(1, "OLD LCD", category="Phone Parts", top="parts", new=True, created="2024-01-01"),
    ]
    out = select_new_arrivals(newest_non_parts=auto, flagged_parts=flagged, cap=3)
    ids = [p["wc_id"] for p in out]
    assert 1 in ids
    assert len(out) == 3


def test_collect_from_memory_rows():
    rows = [
        _p(1, "IPHONE 15 BATTERY", category="Phone Parts", top="parts", new=False, created="2026-12-10"),
        _p(2, "IPHONE 15 BATTERY FLAGGED", category="Phone Parts", top="parts", new=True, created="2026-12-09"),
        _p(3, "USB C CABLE", category="Accessories", top="accessories", created="2026-12-08"),
        _p(4, "NATIONAL CARD", category="Cards", top="accessories", created="2026-12-07"),
        _p(5, "OPENING TOOL", category="Repairing Tools", top="accessories", created="2026-12-06"),
    ]
    out = collect_from_catalog_rows(rows, cap=200)
    ids = [p["wc_id"] for p in out]
    assert 1 not in ids
    assert ids == [2, 3, 4, 5]
