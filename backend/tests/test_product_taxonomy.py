from product_taxonomy import assign_taxonomy, public_taxonomy, validate_taxonomy


def test_parts_not_accessories():
    for title in (
        "iPhone 14 Pro Max Ear Speaker",
        "iPhone 14 Pro Max Flash Light Flex",
        "iPhone 14 Pro Max Vibrater",
        "Touch + LCD OLED iPhone 17 Pro Max",
        "Battery iPhone 17 Pro Max",
        "Charging Port Flex iPhone 17 Pro Max",
    ):
        asg = assign_taxonomy(title=title, category="Phone Parts")
        assert asg["top"] == "parts", title


def test_accessories_not_parts():
    for title in (
        "Silicon Soft Jelly Cover iPhone 14 Pro Max",
        "Tempered Glass iPhone 14 Pro Max",
        "USB-C Cable 1m",
        "Hoco Bluetooth Speaker",
        "MagSafe Case iPhone 17 Pro Max",
    ):
        asg = assign_taxonomy(title=title, category="Phone Parts")
        assert asg["top"] == "accessories", title


def test_validate_rejects_typos():
    try:
        validate_taxonomy("partss", "screens")
        assert False
    except ValueError:
        pass
    try:
        validate_taxonomy("parts", "case")
        assert False
    except ValueError:
        pass
    validate_taxonomy("parts", "screens")
    validate_taxonomy("accessories", "cases")
    validate_taxonomy("tools", "repair-tools")
    try:
        validate_taxonomy("tools", "holders")
        assert False
    except ValueError:
        pass


def test_oem_back_cover_housing_is_parts():
    for title in (
        "iPhone 16 Pro Max Back Cover + Frame Black Titanium",
        "iPhone 16 Pro Max Back Cover With Magnet +wireless Flash Black Titanium",
        "iPhone 16 Pro Max Back Cover With Magnet+wireless Flash White Titanium",
        "iPhone 16 Pro Max Back Cover With Magnet +wireless Flash Natural Titanium",
        "iPhone 16 Pro Max Back Cover+frame Natural Titanium",
        "iPhone 16 Pro Max Back Cover+frame Desert Titanium",
        "iPhone 15 Pro Back Cover + Frame Natural Titanium",
    ):
        asg = assign_taxonomy(title=title, category="Accessories")
        assert asg["top"] == "parts", title
        assert asg["sub"] == "housing", title
    plain = assign_taxonomy(title="Back Cover iPhone 17 Pro Max Black")
    assert plain["top"] == "parts"
    assert plain["sub"] == "housing"
    battery_cover = assign_taxonomy(title="iPhone 17 Pro Max Battery Cover Black")
    assert battery_cover["top"] == "parts"
    assert battery_cover["sub"] == "housing"
    jelly = assign_taxonomy(title="Silicon Soft Jelly iPhone 17 Pro Max", category="Phone Parts")
    assert jelly["top"] == "accessories"
    assert jelly["sub"] == "cases"


def test_cable_vs_port():
    cable = assign_taxonomy(title="Lightning Cable iPhone")
    port = assign_taxonomy(title="Charging Port Flex iPhone 14")
    assert cable["top"] == "accessories" and cable["sub"] == "chargers-cables"
    assert port["top"] == "parts" and port["sub"] == "charging-ports"


def test_open_camera_lenses_are_parts_boxed_kits_are_accessories():
    for title in (
        "XIAOMI MI 10 LITE 5G CAMERA LENS BLACK",
        "Xiaomi Mi 10 Lite 5g Camera Lens Black",
        "SAMSUNG A04S/A047 CAMERA LENS BLACK",
        "SAMSUNG GALAXY S24 FE/S721 CAMERA LENS BLACK",
        "IPHONE 17 PRO MAX CAMERA LENS PACK",
        "IPHONE 16 PRO MAX CAMERA LENS PACK",
        "IPHONE 15 CAMERA LENS PACK",
        "SAMSUNG A04S CAMERA LENS PACK",
    ):
        asg = assign_taxonomy(title=title, category="Accessories")
        assert asg["top"] == "parts", title
        assert asg["sub"] == "cameras", title
    packed = assign_taxonomy(
        title="IPHONE 18 PRO MAX CAMERA LENS - Blue",
        category="Phone Parts",
        wc_id=53327,
        image="https://www.samphone.pt/wp-content/uploads/2026/09/blue-2.png",
    )
    assert packed["top"] == "accessories"
    assert packed["reason"] == "camera-lens-packed"
    bare = assign_taxonomy(
        title="SAMSUNG A07/A075 CAMERA LENS BLACK",
        category="Phone Parts",
        wc_id=38080,
    )
    assert bare["top"] == "parts"
    assert bare["sub"] == "cameras"
    for title in (
        "XIAOMI MI 10 LITE 5G BACK COVER DREAM WHITE",
        "XIAOMI MI 10 LITE 5G BACK COVER COSMIC GRAY",
        "XIAOMI MI 10 LITE 5G BACK COVER AURORA BLUE",
    ):
        asg = assign_taxonomy(title=title, category="Accessories")
        assert asg["top"] == "parts", title
    cover = assign_taxonomy(title="XIAOMI MI 10 LITE 5G BACK COVER DREAM WHITE")
    assert cover["sub"] == "housing"
    # Internal camera modules remain Parts.
    rear = assign_taxonomy(title="iPhone 15 Pro Max Rear Camera")
    assert rear["top"] == "parts" and rear["sub"] == "cameras"
    # Packaged retail kits / protectors / covers stay Accessories.
    kit = assign_taxonomy(title="Xiaomi Mi 10 Lite 5G Camera Lens 3-IN-1", category="Phone Parts")
    assert kit["top"] == "accessories"
    protector = assign_taxonomy(title="iPhone 15 Camera Lens Protector Pack")
    assert protector["top"] == "accessories"
    boxed = assign_taxonomy(title="Samsung S24 Camera Lens Cover Black")
    assert boxed["top"] == "accessories"
    with_box = assign_taxonomy(title="IPHONE 16 CAMERA LENS WITH BOX", category="Phone Parts")
    assert with_box["top"] == "accessories"
    packaging = assign_taxonomy(title="SAMSUNG A56 CAMERA LENS PACKAGING BLACK", category="Phone Parts")
    assert packaging["top"] == "accessories"


def test_stored_tools_taxonomy_is_kept():
    asg = public_taxonomy(
        title="Precision Screwdriver Set",
        stored_top="tools",
        stored_sub="repair-tools",
    )
    assert asg["top"] == "tools"
    assert asg["sub"] == "repair-tools"
