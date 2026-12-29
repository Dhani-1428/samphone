"""Admin stock view must hide Woo placeholders and keep real counted qty."""

from stock import admin_stock_view


def test_placeholder_999_is_untracked_in_stock():
    p = admin_stock_view(
        {
            "manage_stock": True,
            "stock_tracked": True,
            "stock_quantity": 999,
            "in_stock": True,
            "stock_status": "instock",
        }
    )
    assert p["stock_quantity"] is None
    assert p["stock_tracked"] is False
    assert p["in_stock"] is True


def test_real_qty_is_kept():
    p = admin_stock_view(
        {
            "manage_stock": True,
            "stock_tracked": True,
            "stock_quantity": 12,
            "in_stock": True,
            "stock_status": "instock",
        }
    )
    assert p["stock_quantity"] == 12
    assert p["stock_tracked"] is True
    assert p["in_stock"] is True


def test_out_of_stock_stays_zero():
    p = admin_stock_view(
        {
            "manage_stock": False,
            "stock_quantity": 0,
            "in_stock": False,
            "stock_status": "outofstock",
        }
    )
    assert p["stock_quantity"] == 0
    assert p["in_stock"] is False
