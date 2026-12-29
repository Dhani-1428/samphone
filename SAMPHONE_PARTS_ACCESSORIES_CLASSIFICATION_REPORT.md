# SAMPHONE Parts vs Accessories classification report

Date: 29 December 2026
Status: inspection and proposal only. Production launch remains NO-GO.
Approval required before any catalogue change.

This report inspects the live catalogue and prepares a reversible classification plan. No product category, price, stock, image, SKU, WooCommerce ID, database row, website file, or mobile app build was changed.

## Business rule used

ACCESSORIES are finished retail consumer camera-protection products sold in retail packaging: lens film, tempered camera glass protectors, coloured protector sets, protection rings in blister or box, and complete retail protector kits.

PARTS are replacement repair components: unpackaged replacement camera lens glass, replacement rear camera lenses, camera modules, camera flex cables, and other camera spare parts.

A spare part in a plain shipping bag remains a PART. Retail accessory packaging means a consumer blister, branded box, or protector kit pack. Title, description, SKU, existing category, and product image were used together. Image packaging alone was not enough.

The same rule was applied to every brand in the inspected set, including iPhone, Samsung, Xiaomi, Redmi, Poco, Oppo, Honor, Google Pixel, TCL, LG, Alcatel, and Huawei.

Confidence:
- HIGH: clear retail accessory or clear replacement repair component. Prepared as a proposal only.
- MEDIUM: title and image disagree, or packaging cannot be confirmed. Left for manual review.
- LOW: placeholder or stock image. Left for manual review.

## Totals

| Measure | Count |
| --- | ---: |
| Live EU catalogue products observed | 16850 |
| Camera-lens shopping SKUs inspected | 832 |
| Incidental non-lens search hits excluded from the lens proposal | 3 |
| Front-camera products inspected | 305 |
| Back-camera products inspected | 300 |
| Camera flex products, already inside the front-camera set | 2 |
| Unique camera-related products inspected | 1437 |
| Camera-lens SKUs already correctly classified | 466 |
| HIGH-confidence proposals to move from Parts to Accessories | 315 |
| HIGH-confidence proposals to move from Accessories to Parts | 0 |
| Camera-lens SKUs requiring manual review | 51 |
| HIGH-confidence Accessories after the proposed moves | 369 |
| HIGH-confidence Parts among camera-lens SKUs | 412 |

Of the 466 already correct camera-lens SKUs:
- 412 bare replacement lens glass / CAMERA LENS PACK products are already Parts.
- 54 CAMERA LENS COMPLETE retail protector kits are already Accessories on samphone.eu.

The 315 proposed Accessories moves are all currently Phone Parts on samphone.eu. No HIGH-confidence product needs to move from Accessories to Parts.

Proposed Accessories moves by brand:

| Brand | Proposed move to Accessories |
| --- | ---: |
| IPHONE | 193 |
| SAMSUNG | 78 |
| XIAOMI | 25 |
| OPPO | 17 |
| HONOR | 2 |

Already-correct bare lens Parts by brand:

| Brand | Already Parts |
| --- | ---: |
| XIAOMI | 175 |
| SAMSUNG | 164 |
| IPHONE | 43 |
| GOOGLE | 16 |
| OPPO | 6 |
| TCL | 6 |
| OTHER | 1 |
| ALCATEL | 1 |

## Current catalogue findings

Live website API `https://samphone.eu/cloud-api` and app API `https://samphone.cloud` currently classify open `CAMERA LENS` titles and `CAMERA LENS PACK` titles as Phone Parts. `CAMERA LENS COMPLETE` and `CAMERA LENS 3 IN 1 PACK` are Accessories on samphone.eu.

Live VPS taxonomy files do not include the local packaging classifier:
- `/var/www/samphone-main/backend/camera_lens_packaging.py` is missing
- `/var/www/myapi/camera_lens_packaging.py` is missing
- both live `product_taxonomy.py` files treat open CAMERA LENS and CAMERA LENS PACK as Parts by title

Local source already contains a packaging map, but that map is not live and was used only as background, not as the classification authority for this report. This report classified from live titles plus downloaded product images.

Product listing descriptions for the 832 camera-lens SKUs were empty. Product-detail descriptions sampled during inspection repeated the title. Classification therefore relied on title, leaf, SKU where present, current category, and image.

Search and leaf filters are inconsistent:
- `q=camera lens` returned 656 on samphone.eu and 655 on samphone.cloud
- leaf `Camera Lens` returned 773 in the earlier full dump and 386 in a later live probe
- leaf `Camera Lens Pack`, `Camera Lens 3-IN-1`, and `Rear Camera` returned 0 even though products carry those leaves
- `q=lens protector`, `q=camera glass`, and `q=camera module` returned 0 because titles use CAMERA LENS, BACK CAMERA, and FRONT CAMERA

samphone.pt WooCommerce does not currently present a clean Parts vs Accessories split for these SKUs:
- `camera lens` category id 1584, count 140
- `Camera Lens Complete` category id 1590, count 48
- many camera-lens SKUs sit only under a phone-model category
- sampled retail protectors such as REDMI POCO C81X CAMERA LENS BLACK and IPHONE 14 CAMERA LENS BLACK are in `camera lens`, not Accessories
- sampled bare parts such as SAMSUNG A07 CAMERA LENS BLACK and IPHONE 17E CAMERA LENS PACK are under model categories
- some variants, including Woo ID 53327, returned an empty PT category list

App API complete kits are inconsistent with the website: samphone.eu lists CAMERA LENS COMPLETE as Accessories, while samphone.cloud lists the same kits as Phone Parts with `taxonomy_top=accessories`.

Front camera 305, back camera 300, and camera flex 2 are already Parts. That matches the PARTS rule. Four front-camera and four back-camera products use category Multi-Brand while remaining taxonomy Parts.

One camera-flex product, IPHONE 8 FRONT CAMERA+SENSOR FLEX, is taxonomy Parts / Front Camera but subcategory `charging-ports`. That is a subcategory inconsistency, not a Parts vs Accessories error.

## Duplicate or conflicting categories

- Woo leaves `Camera Lens`, `Camera Lens Pack`, `Camera Lens Complete`, and `Camera Lens 3-IN-1` mix retail protectors and repair glass under similar names.
- Title `CAMERA LENS` is used for both retail blister protectors and bare replacement glass.
- Title `CAMERA LENS PACK` is used for bare spare glass and currently sits in Parts, which matches the image evidence.
- Title `CAMERA LENS COMPLETE` is used for retail protector kits on most models, but TCL 10SE CAMERA LENS COMPLETE uses a photo of a replacement camera housing.
- Title `CAMERA LENS 3 IN 1 PACK` is currently Accessories, while the product photos show unpackaged rings.
- samphone.pt `camera lens` count 140 does not match the EU Camera Lens set.
- PT top-level `Accessories` count is 3, so PT shoppers do not currently see a usable Accessories camera-protection section.
- App complete kits remain tagged Phone Parts.
- Local frontend tests still treat many open CAMERA LENS titles as Parts unless a packed id or accessories taxonomy is already stored.

No duplicate product IDs were created. Variant requests can resolve to a parent: Woo ID 53327 returned parent 53325, title IPHONE 18 PRO MAX CAMERA LENS - Blue.

## Classification method

1. Collected live EU products for camera lens, front camera, back camera, and camera flex.
2. Unwrapped cover-recolor image URLs to the original product photo.
3. Downloaded unique source images and read packaging text from the photos.
4. Treated retail packaging text such as LENS FILM, LENS SHIELD, CAMERA PROTECTOR, CAMERA LENS PROTECTOR, FULL-COVER, and WELEMENT as ACCESSORIES evidence.
5. Treated isolated replacement glass, rings, frames, and camera housings with no retail pack as PARTS evidence.
6. Sent placeholder images and title/image conflicts to manual review.
7. Did not auto-move MEDIUM or LOW products.

Visual QA confirmed both sides of the rule:
- IPHONE 18 PRO MAX CAMERA LENS photos are green LENS FILM retail blisters.
- IPHONE 13 / 14 / 15 colour CAMERA LENS photos are boxed CAMERA PROTECTOR retail packs.
- SAMSUNG A07, POCO F1, GALAXY S7, and IPHONE 15 PRO MAX CAMERA LENS photos are bare replacement glass.
- CAMERA LENS PACK photos are bare rings or loose glass, with no retail blister.
- CAMERA LENS COMPLETE photos for the 54 HIGH kits are retail LENS SHIELD or FULL-COVER protector boxes.

## Test results

These tests describe the proposed classification. Live catalogues were not changed, so several tests currently fail on the live shops.

| Example | Expected | Proposed result | Live result today |
| --- | --- | --- | --- |
| Packaged iPhone camera lens protector, Woo 53325 / 53327 IPHONE 18 PRO MAX CAMERA LENS | ACCESSORIES | HIGH ACCESSORIES | FAIL: Phone Parts on EU and app |
| Packaged tempered camera glass protector, Woo 23622 IPHONE 16 PRO MAX CAMERA LENS COMPLETE | ACCESSORIES | HIGH ACCESSORIES | PARTIAL: Accessories on samphone.eu; Phone Parts on samphone.cloud; PT category Camera Lens Complete |
| Individual replacement camera lens glass, Woo 38080 SAMSUNG A07 CAMERA LENS BLACK | PARTS | HIGH PARTS | PASS on EU and app |
| Replacement camera module, Woo 55628 FRONT CAMERA and Woo 55627 BACK CAMERA | PARTS | HIGH PARTS | PASS on EU and app |
| Camera flex cable, Woo 29981 IPHONE 8 FRONT CAMERA+SENSOR FLEX | PARTS | HIGH PARTS | PASS as Parts; subcategory is charging-ports |
| Spare part without retail packaging, Woo 50670 IPHONE 17E CAMERA LENS PACK | PARTS | HIGH PARTS | PASS on EU and app |
| Unclear purpose, Woo 55642 REDMI NOTE 17 PRO 5G CAMERA LENS with placeholder image | MANUAL REVIEW | LOW review | Currently Phone Parts; not proposed for automatic move |

Cross-platform consistency today:
- samphone.eu: complete kits Accessories; retail open CAMERA LENS protectors still Parts
- samphone.pt: model categories plus mixed camera lens categories; no clean Parts/Accessories split
- Android/iOS app API: complete kits still Phone Parts; retail open CAMERA LENS protectors Parts

After an approved staging apply, the same backend assignment must drive website, app, search, filters, homepage sections, related products, and admin.

## Products proposed for Accessories

HIGH-confidence Accessories already correct: 54 CAMERA LENS COMPLETE kits.

| Woo ID | Title | SKU | Current | Leaf | Confidence | Reason |
| --- | --- | --- | --- | --- | --- | --- |
| 38177 | GOOGLE PIXEL 10 CAMERA LENS COMPLETE | 3667075213727 | Accessories | Camera Lens Complete | HIGH | complete kit title + retail protector packaging |
| 38176 | GOOGLE PIXEL 10 PRO CAMERA LENS COMPLETE | 3667075213710 | Accessories | Camera Lens Complete | HIGH | complete kit title + retail protector packaging |
| 38182 | GOOGLE PIXEL 10 PRO XL CAMERA LENS COMPLETE | 3667075213703 | Accessories | Camera Lens Complete | HIGH | complete kit title + retail protector packaging |
| 38180 | GOOGLE PIXEL 7A CAMERA LENS COMPLETE | 3667075213642 | Accessories | Camera Lens Complete | HIGH | complete kit title + retail protector packaging |
| 38179 | GOOGLE PIXEL 8 CAMERA LENS COMPLETE | 3667075213659 | Accessories | Camera Lens Complete | HIGH | complete kit title + retail protector packaging |
| 38178 | GOOGLE PIXEL 8 PRO CAMERA LENS COMPLETE | 3667075213666 | Accessories | Camera Lens Complete | HIGH | complete kit title + retail protector packaging |
| 38181 | GOOGLE PIXEL 9 CAMERA LENS COMPLETE | 3667075213673 | Accessories | Camera Lens Complete | HIGH | complete kit title + retail protector packaging |
| 38175 | GOOGLE PIXEL 9 PRO CAMERA LENS COMPLETE | 3667075213680 | Accessories | Camera Lens Complete | HIGH | complete kit title + retail protector packaging |
| 38183 | GOOGLE PIXEL 9 PRO XL CAMERA LENS COMPLETE | 3667075213697 | Accessories | Camera Lens Complete | HIGH | complete kit title + retail protector packaging |
| 23645 | IPHONE 11 G CAMERA LENS COMPLETE |  | Accessories | Camera Lens Complete | HIGH | complete kit title + retail protector packaging |
| 23644 | IPHONE 11 PRO CAMERA LENS COMPLETE |  | Accessories | Camera Lens Complete | HIGH | complete kit title + retail protector packaging |
| 23643 | IPHONE 11 PRO MAX CAMERA LENS COMPLETE |  | Accessories | Camera Lens Complete | HIGH | complete kit title + retail protector packaging |
| 23641 | IPHONE 12 G CAMERA LENS COMPLETE |  | Accessories | Camera Lens Complete | HIGH | complete kit title + retail protector packaging |
| 23642 | IPHONE 12 MINI CAMERA LENS COMPLETE |  | Accessories | Camera Lens Complete | HIGH | complete kit title + retail protector packaging |
| 23640 | IPHONE 12 PRO CAMERA LENS COMPLETE |  | Accessories | Camera Lens Complete | HIGH | complete kit title + retail protector packaging |
| 23639 | IPHONE 12 PRO MAX CAMERA LENS COMPLETE |  | Accessories | Camera Lens Complete | HIGH | complete kit title + retail protector packaging |
| 23637 | IPHONE 13 G CAMERA LENS COMPLETE |  | Accessories | Camera Lens Complete | HIGH | complete kit title + retail protector packaging |
| 23638 | IPHONE 13 MINI CAMERA LENS COMPLETE |  | Accessories | Camera Lens Complete | HIGH | complete kit title + retail protector packaging |
| 23636 | IPHONE 13 PLUS CAMERA LENS COMPLETE |  | Accessories | Camera Lens Complete | HIGH | complete kit title + retail protector packaging |
| 23635 | IPHONE 13 PRO CAMERA LENS COMPLETE |  | Accessories | Camera Lens Complete | HIGH | complete kit title + retail protector packaging |
| 23634 | IPHONE 13 PRO MAX CAMERA LENS COMPLETE |  | Accessories | Camera Lens Complete | HIGH | complete kit title + retail protector packaging |
| 23633 | IPHONE 14 G CAMERA LENS COMPLETE |  | Accessories | Camera Lens Complete | HIGH | complete kit title + retail protector packaging |
| 23632 | IPHONE 14 PLUS CAMERA LENS COMPLETE |  | Accessories | Camera Lens Complete | HIGH | complete kit title + retail protector packaging |
| 23631 | IPHONE 14 PRO CAMERA LENS COMPLETE |  | Accessories | Camera Lens Complete | HIGH | complete kit title + retail protector packaging |
| 23630 | IPHONE 14 PRO MAX CAMERA LENS COMPLETE |  | Accessories | Camera Lens Complete | HIGH | complete kit title + retail protector packaging |
| 23629 | IPHONE 15 G CAMERA LENS COMPLETE |  | Accessories | Camera Lens Complete | HIGH | complete kit title + retail protector packaging |
| 23628 | IPHONE 15 PLUS CAMERA LENS COMPLETE |  | Accessories | Camera Lens Complete | HIGH | complete kit title + retail protector packaging |
| 23627 | IPHONE 15 PRO CAMERA LENS COMPLETE |  | Accessories | Camera Lens Complete | HIGH | complete kit title + retail protector packaging |
| 23626 | IPHONE 15 PRO MAX CAMERA LENS COMPLETE |  | Accessories | Camera Lens Complete | HIGH | complete kit title + retail protector packaging |
| 23625 | IPHONE 16 G CAMERA LENS COMPLETE |  | Accessories | Camera Lens Complete | HIGH | complete kit title + retail protector packaging |
| 23624 | IPHONE 16 PLUS CAMERA LENS COMPLETE |  | Accessories | Camera Lens Complete | HIGH | complete kit title + retail protector packaging |
| 23623 | IPHONE 16 PRO CAMERA LENS COMPLETE |  | Accessories | Camera Lens Complete | HIGH | complete kit title + retail protector packaging |
| 23622 | IPHONE 16 PRO MAX CAMERA LENS COMPLETE |  | Accessories | Camera Lens Complete | HIGH | complete kit title + retail protector packaging |
| 49911 | IPHONE 17 AIR CAMERA LENS COMPLETE SPACE BLACK |  | Accessories | Camera Lens Complete | HIGH | complete kit title + retail protector packaging |
| 49892 | IPHONE 17 AIR CAMERA LENS COMPLETE TITANIUM GREY |  | Accessories | Camera Lens Complete | HIGH | complete kit title + retail protector packaging |
| 49902 | IPHONE 17 AIRCAMERA LENS COMPLETE LIGHT GOLD |  | Accessories | Camera Lens Complete | HIGH | complete kit title + retail protector packaging |
| 49898 | IPHONE 17 PRO CAMERA LENS COMPLETE COSMIC ORANGE |  | Accessories | Camera Lens Complete | HIGH | complete kit title + retail protector packaging |
| 49900 | IPHONE 17 PRO CAMERA LENS COMPLETE DEEP BLUE |  | Accessories | Camera Lens Complete | HIGH | complete kit title + retail protector packaging |
| 49894 | IPHONE 17 PRO MAX CAMERA LENS COMPLETE COSMIC ORANGE |  | Accessories | Camera Lens Complete | HIGH | complete kit title + retail protector packaging |
| 49890 | IPHONE 17 PRO MAX CAMERA LENS COMPLETE DEEP BLUE |  | Accessories | Camera Lens Complete | HIGH | complete kit title + retail protector packaging |
| 49896 | IPHONE 17 PRO MAX CAMERA LENS COMPLETE SILVER |  | Accessories | Camera Lens Complete | HIGH | complete kit title + retail protector packaging |
| 49916 | IPHONE 17G CAMERA LENS COMPLETE BLACK |  | Accessories | Camera Lens Complete | HIGH | complete kit title + retail protector packaging |
| 49908 | IPHONE 17G CAMERA LENS COMPLETE LAVENDER |  | Accessories | Camera Lens Complete | HIGH | complete kit title + retail protector packaging |
| 49918 | IPHONE 17G CAMERA LENS COMPLETE MIST BLUE |  | Accessories | Camera Lens Complete | HIGH | complete kit title + retail protector packaging |
| 49914 | IPHONE 17G CAMERA LENS COMPLETE SAGE |  | Accessories | Camera Lens Complete | HIGH | complete kit title + retail protector packaging |
| 49906 | IPHONE 17G CAMERA LENS COMPLETE WHITE |  | Accessories | Camera Lens Complete | HIGH | complete kit title + retail protector packaging |
| 53322 | IPHONE 18 PRO CAMERA LENS COMPLETE - Black |  | Accessories | Camera Lens Complete | HIGH | complete kit title + retail protector packaging |
| 53321 | IPHONE 18 PRO CAMERA LENS COMPLETE - Blue |  | Accessories | Camera Lens Complete | HIGH | complete kit title + retail protector packaging |
| 53324 | IPHONE 18 PRO CAMERA LENS COMPLETE - Burgandy |  | Accessories | Camera Lens Complete | HIGH | complete kit title + retail protector packaging |
| 53323 | IPHONE 18 PRO CAMERA LENS COMPLETE - Silver |  | Accessories | Camera Lens Complete | HIGH | complete kit title + retail protector packaging |
| 53310 | IPHONE 18 PRO MAX CAMERA LENS COMPLETE - Black |  | Accessories | Camera Lens Complete | HIGH | complete kit title + retail protector packaging |
| 53312 | IPHONE 18 PRO MAX CAMERA LENS COMPLETE - Blue |  | Accessories | Camera Lens Complete | HIGH | complete kit title + retail protector packaging |
| 53311 | IPHONE 18 PRO MAX CAMERA LENS COMPLETE - Burgandy |  | Accessories | Camera Lens Complete | HIGH | complete kit title + retail protector packaging |
| 53313 | IPHONE 18 PRO MAX CAMERA LENS COMPLETE - Silver |  | Accessories | Camera Lens Complete | HIGH | complete kit title + retail protector packaging |

HIGH-confidence proposed moves from Parts to Accessories: 315.

| Woo ID | Title | SKU | Current | Leaf | Confidence | Reason |
| --- | --- | --- | --- | --- | --- | --- |
| 50003 | HONOR 400 PRO 5G CAMERA LENS BLACK |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53603 | HONOR 400 PRO CAMERA LENS SILVER |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29681 | IPHONE 11 PRO CAMERA LENS - Matte Gold |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29680 | IPHONE 11 PRO CAMERA LENS - Matte Silver |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29679 | IPHONE 11 PRO CAMERA LENS - Matte Space Gray-Black |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29684 | IPHONE 11 PRO CAMERA LENS - Ocean Blue |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29683 | IPHONE 11 PRO CAMERA LENS - Peak Blue |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29682 | IPHONE 11 PRO CAMERA LENS - Pink |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29674 | IPHONE 11 PRO MAX CAMERA LENS - Matte Gold |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29673 | IPHONE 11 PRO MAX CAMERA LENS - Matte Silver |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29672 | IPHONE 11 PRO MAX CAMERA LENS - Matte Space Gray-Black |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29677 | IPHONE 11 PRO MAX CAMERA LENS - Ocean Blue |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29676 | IPHONE 11 PRO MAX CAMERA LENS - Peak Blue |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29675 | IPHONE 11 PRO MAX CAMERA LENS - Pink |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29825 | IPHONE 11G CAMERA LENS - Black |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29827 | IPHONE 11G CAMERA LENS - Golden |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29831 | IPHONE 11G CAMERA LENS - Light Gray |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29830 | IPHONE 11G CAMERA LENS - Ocean Blue |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29829 | IPHONE 11G CAMERA LENS - Peak Blue |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29828 | IPHONE 11G CAMERA LENS - Pink |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29826 | IPHONE 11G CAMERA LENS - Silver |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29816 | IPHONE 12 MINI CAMERA LENS - Black |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29820 | IPHONE 12 MINI CAMERA LENS - Golden |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29822 | IPHONE 12 MINI CAMERA LENS - Light Gray |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29818 | IPHONE 12 MINI CAMERA LENS - Ocean Blue |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29821 | IPHONE 12 MINI CAMERA LENS - Peak Blue |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29819 | IPHONE 12 MINI CAMERA LENS - Pink |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29817 | IPHONE 12 MINI CAMERA LENS - Silver |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29648 | IPHONE 12 PRO CAMERA LENS - Black |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29653 | IPHONE 12 PRO CAMERA LENS - Golden |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29649 | IPHONE 12 PRO CAMERA LENS - Ocean Blue |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29652 | IPHONE 12 PRO CAMERA LENS - Peak Blue |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29650 | IPHONE 12 PRO CAMERA LENS - Pink |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29647 | IPHONE 12 PRO CAMERA LENS - Silver |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29628 | IPHONE 12 PRO MAX CAMERA LENS - Gold |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29627 | IPHONE 12 PRO MAX CAMERA LENS - Graphite-Black |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29632 | IPHONE 12 PRO MAX CAMERA LENS - Light Gray |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29631 | IPHONE 12 PRO MAX CAMERA LENS - Ocean Blue |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29629 | IPHONE 12 PRO MAX CAMERA LENS - Peak Blue |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29630 | IPHONE 12 PRO MAX CAMERA LENS - Pink |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29626 | IPHONE 12 PRO MAX CAMERA LENS - Silver |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29777 | IPHONE 12G CAMERA LENS - Black |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29773 | IPHONE 12G CAMERA LENS - Golden |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29774 | IPHONE 12G CAMERA LENS - Light Gray |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29772 | IPHONE 12G CAMERA LENS - Ocean Blue |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29776 | IPHONE 12G CAMERA LENS - Peak Blue |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29775 | IPHONE 12G CAMERA LENS - Pink |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29771 | IPHONE 12G CAMERA LENS - Silver |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29699 | IPHONE 13 MINI CAMERA LENS - Black |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29703 | IPHONE 13 MINI CAMERA LENS - Golden |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29700 | IPHONE 13 MINI CAMERA LENS - Ocean Blue |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29702 | IPHONE 13 MINI CAMERA LENS - Peak Blue |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29701 | IPHONE 13 MINI CAMERA LENS - Pink |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29698 | IPHONE 13 MINI CAMERA LENS - Silver |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29580 | IPHONE 13 PRO CAMERA LENS - Gold |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29579 | IPHONE 13 PRO CAMERA LENS - Graphite Black |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29584 | IPHONE 13 PRO CAMERA LENS - Light Gray |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29583 | IPHONE 13 PRO CAMERA LENS - Ocean Blue |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29582 | IPHONE 13 PRO CAMERA LENS - Sierra Blue-Peak Blue |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29581 | IPHONE 13 PRO CAMERA LENS - Silver |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29573 | IPHONE 13 PRO MAX CAMERA LENS - Gold |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29572 | IPHONE 13 PRO MAX CAMERA LENS - Graphite Black |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29577 | IPHONE 13 PRO MAX CAMERA LENS - Light Gray |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29576 | IPHONE 13 PRO MAX CAMERA LENS - Ocean Blue |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29575 | IPHONE 13 PRO MAX CAMERA LENS - Sierra Blue-Peak Blue |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29574 | IPHONE 13 PRO MAX CAMERA LENS - Silver |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29692 | IPHONE 13G CAMERA LENS - Black |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29696 | IPHONE 13G CAMERA LENS - Golden |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29693 | IPHONE 13G CAMERA LENS - Ocean Blue |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29695 | IPHONE 13G CAMERA LENS - Peak Blue |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29694 | IPHONE 13G CAMERA LENS - Pink |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29691 | IPHONE 13G CAMERA LENS - Silver |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53643 | IPHONE 14 CAMERA LENS BLACK |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29610 | IPHONE 14 PLUS CAMERA LENS - Golden |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29612 | IPHONE 14 PLUS CAMERA LENS - Light Gray |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29606 | IPHONE 14 PLUS CAMERA LENS - Midnight-Black |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29611 | IPHONE 14 PLUS CAMERA LENS - Ocean Blue |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29609 | IPHONE 14 PLUS CAMERA LENS - Peak Blue |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29607 | IPHONE 14 PLUS CAMERA LENS - Pink |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29608 | IPHONE 14 PLUS CAMERA LENS - Silver |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53645 | IPHONE 14 PLUS CAMERA LENS BLACK |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29555 | IPHONE 14 PRO CAMERA LENS - Gold |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29559 | IPHONE 14 PRO CAMERA LENS - Light Gray |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29557 | IPHONE 14 PRO CAMERA LENS - Ocean Blue |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29558 | IPHONE 14 PRO CAMERA LENS - Peak Blue |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29556 | IPHONE 14 PRO CAMERA LENS - Pink |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29553 | IPHONE 14 PRO CAMERA LENS - Space Black |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29554 | IPHONE 14 PRO CAMERA LENS - silver |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29547 | IPHONE 14 PRO MAX CAMERA LENS - Gold |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29551 | IPHONE 14 PRO MAX CAMERA LENS - Light Gray |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29549 | IPHONE 14 PRO MAX CAMERA LENS - Ocean Blue |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29550 | IPHONE 14 PRO MAX CAMERA LENS - Peak Blue |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29548 | IPHONE 14 PRO MAX CAMERA LENS - Pink |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29545 | IPHONE 14 PRO MAX CAMERA LENS - Space Black |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29546 | IPHONE 14 PRO MAX CAMERA LENS - silver |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29618 | IPHONE 14G CAMERA LENS - Golden |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29620 | IPHONE 14G CAMERA LENS - Light Gray |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29614 | IPHONE 14G CAMERA LENS - Midnight-Black |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29619 | IPHONE 14G CAMERA LENS - Ocean Blue |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29617 | IPHONE 14G CAMERA LENS - Peak Blue |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29615 | IPHONE 14G CAMERA LENS - Pink |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29616 | IPHONE 14G CAMERA LENS - Silver |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29485 | IPHONE 15 PLUS CAMERA LENS - Black |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29490 | IPHONE 15 PLUS CAMERA LENS - Golden |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29489 | IPHONE 15 PLUS CAMERA LENS - Light Gray |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29488 | IPHONE 15 PLUS CAMERA LENS - Ocean Blue |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29486 | IPHONE 15 PLUS CAMERA LENS - Peak Blue |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29487 | IPHONE 15 PLUS CAMERA LENS - Purple |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29491 | IPHONE 15 PLUS CAMERA LENS - Silver |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29475 | IPHONE 15 PRO CAMERA LENS - Black Titanium |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29477 | IPHONE 15 PRO CAMERA LENS - Blue Titanium- Peak Blue |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29480 | IPHONE 15 PRO CAMERA LENS - Golden |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29478 | IPHONE 15 PRO CAMERA LENS - Natural Titanium- Light Gray |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29479 | IPHONE 15 PRO CAMERA LENS - Pink |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29476 | IPHONE 15 PRO CAMERA LENS - White Titanium-Silvery |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29449 | IPHONE 15 PRO MAX CAMERA LENS - Black Titanium |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29451 | IPHONE 15 PRO MAX CAMERA LENS - Blue Titanium- Peak Blue |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29462 | IPHONE 15 PRO MAX CAMERA LENS - Golden |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29452 | IPHONE 15 PRO MAX CAMERA LENS - Natural Titanium- Light Gray |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29453 | IPHONE 15 PRO MAX CAMERA LENS - Pink |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29450 | IPHONE 15 PRO MAX CAMERA LENS - White Titanium-Silvery |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29529 | IPHONE 15G CAMERA LENS - Black |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29534 | IPHONE 15G CAMERA LENS - Golden |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29533 | IPHONE 15G CAMERA LENS - Light Gray |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29532 | IPHONE 15G CAMERA LENS - Ocean Blue |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29530 | IPHONE 15G CAMERA LENS - Peak Blue |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29531 | IPHONE 15G CAMERA LENS - Purple |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29535 | IPHONE 15G CAMERA LENS - Silver |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29389 | IPHONE 16 PLUS CAMERA LENS - Black |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29391 | IPHONE 16 PLUS CAMERA LENS - Red |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29392 | IPHONE 16 PLUS CAMERA LENS - Teal-Azure |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29393 | IPHONE 16 PLUS CAMERA LENS - Ultramarine-Sky Blue |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29390 | IPHONE 16 PLUS CAMERA LENS - White-Silver |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 26522 | IPHONE 16 PRO CAMERA LENS - Black Titanium |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53411 | IPHONE 16 PRO CAMERA LENS - Black Titanium |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 26525 | IPHONE 16 PRO CAMERA LENS - Desert Natural Brown |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53408 | IPHONE 16 PRO CAMERA LENS - Desert Titanium |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 26524 | IPHONE 16 PRO CAMERA LENS - Natural Gray |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53409 | IPHONE 16 PRO CAMERA LENS - Natural Titanium |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53410 | IPHONE 16 PRO CAMERA LENS - White Titanium |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 26523 | IPHONE 16 PRO CAMERA LENS - White Titanium Silver |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 24406 | IPHONE 16 PRO MAX CAMERA LENS - Black Titanium | 6519741112254 | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53403 | IPHONE 16 PRO MAX CAMERA LENS - Black Titanium |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 24409 | IPHONE 16 PRO MAX CAMERA LENS - Desert Natural Brown | 6519741112254 | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53400 | IPHONE 16 PRO MAX CAMERA LENS - Desert Titanium |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 24408 | IPHONE 16 PRO MAX CAMERA LENS - Natural Gray | 6519741112254 | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53401 | IPHONE 16 PRO MAX CAMERA LENS - Natural Titanium |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53402 | IPHONE 16 PRO MAX CAMERA LENS - White Titanium |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 24407 | IPHONE 16 PRO MAX CAMERA LENS - White Titanium Silver | 6519741112254 | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 49924 | IPHONE 16E CAMERA LENS BLACK |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29436 | IPHONE 16G CAMERA LENS - Black |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29438 | IPHONE 16G CAMERA LENS - Pink-rose |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29439 | IPHONE 16G CAMERA LENS - Teal Azure |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29440 | IPHONE 16G CAMERA LENS - Ultramarine-sky Blue |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29437 | IPHONE 16G CAMERA LENS - White-silver |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 35726 | IPHONE 17 AIR CAMERA LENS - Cloud White |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 35727 | IPHONE 17 AIR CAMERA LENS - Light Gold |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 35728 | IPHONE 17 AIR CAMERA LENS - Sky Blue |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 35725 | IPHONE 17 AIR CAMERA LENS - Space Black |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 49920 | IPHONE 17 AIR CAMERA LENS BLACK |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53375 | IPHONE 17 CAMERA LENS - Grey |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53377 | IPHONE 17 CAMERA LENS - Light Blue |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53379 | IPHONE 17 CAMERA LENS - Light Green |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53378 | IPHONE 17 CAMERA LENS - Light Purple |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53376 | IPHONE 17 CAMERA LENS - Silver |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 35721 | IPHONE 17 PRO CAMERA LENS - Cosmic Orange |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53425 | IPHONE 17 PRO CAMERA LENS - Dark Blue |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 35723 | IPHONE 17 PRO CAMERA LENS - Deep Blue |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53424 | IPHONE 17 PRO CAMERA LENS - Orange |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 35722 | IPHONE 17 PRO CAMERA LENS - Silver |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53426 | IPHONE 17 PRO CAMERA LENS - Titanium Silver |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 35714 | IPHONE 17 PRO MAX CAMERA LENS - Cosmic Orange |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53392 | IPHONE 17 PRO MAX CAMERA LENS - Dark Blue |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 35716 | IPHONE 17 PRO MAX CAMERA LENS - Deep Blue |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53391 | IPHONE 17 PRO MAX CAMERA LENS - Orange |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 35715 | IPHONE 17 PRO MAX CAMERA LENS - Silver |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53393 | IPHONE 17 PRO MAX CAMERA LENS - Titanium Silver |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 49886 | IPHONE 17 PRO MAX CAMERA LENS SILVER |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 35731 | IPHONE 17G NEW CAMERA LENS - Black |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 35734 | IPHONE 17G NEW CAMERA LENS - Lavender |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 35733 | IPHONE 17G NEW CAMERA LENS - Mist Blue |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 35732 | IPHONE 17G NEW CAMERA LENS - White |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53363 | IPHONE 18 FOLD CAMERA LENS - Black |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53364 | IPHONE 18 FOLD CAMERA LENS - Dark Blue |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53365 | IPHONE 18 FOLD CAMERA LENS - Silver |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53334 | IPHONE 18 PRO CAMERA LENS - Black |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53335 | IPHONE 18 PRO CAMERA LENS - Blue |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53337 | IPHONE 18 PRO CAMERA LENS - Burgandy |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53336 | IPHONE 18 PRO CAMERA LENS - Silver |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53326 | IPHONE 18 PRO MAX CAMERA LENS - Black |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53327 | IPHONE 18 PRO MAX CAMERA LENS - Blue |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53329 | IPHONE 18 PRO MAX CAMERA LENS - Burgandy |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53328 | IPHONE 18 PRO MAX CAMERA LENS - Silver |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53370 | IPHONE AIR CAMERA LENS - Black |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53371 | IPHONE AIR CAMERA LENS - Silver |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 50001 | OPPO RENO 12 5G CAMERA LENS BLACK |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53600 | OPPO RENO 12 5G CAMERA LENS SILVER |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 49989 | OPPO RENO 13 CAMERA LENS BLACK |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53598 | OPPO RENO 13 CAMERA LENS SILVER |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 50009 | OPPO RENO 13 PRO CAMERA LENS BLACK |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53590 | OPPO RENO 13 PRO CAMERA LENS BLACK |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 50005 | OPPO RENO 13F CAMERA LENS BLACK |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53596 | OPPO RENO 13F CAMERA LENS BLACK |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 50007 | OPPO RENO 14 5G CAMERA LENS BLACK |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53594 | OPPO RENO 14 5G CAMERA LENS BLACK |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53592 | OPPO RENO 14 PRO 5G CAMERA LENS BLACK |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53576 | OPPO RENO 15 CAMERA LENS BLACK |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53587 | OPPO RENO 15 PRO CAMERA LENS BLACK |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53678 | OPPO RENO 15 PRO MAX CAMERA LENS BLACK |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53581 | OPPO RENO 15F CAMERA LENS BLACK |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53583 | OPPO RENO 16 CAMERA LENS BLACK |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53585 | OPPO RENO 16 PRO 5G CAMERA LENS BLACK |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53640 | REDMI 14C CAMERA LENS BLACK |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53639 | REDMI 17C CAMERA LENS BLACK |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53635 | REDMI A17 5G CAMERA LENS BLACK |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53633 | REDMI A17 CAMERA LENS BLACK |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53631 | REDMI A7 CAMERA LENS BLACK |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53624 | REDMI NOTE 14 PRO CAMERA LENS BLACK |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53642 | REDMI NOTE 14 PRO PLUS CAMERA LENS BLACK |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53618 | REDMI NOTE 15 4G CAMERA LENS BLACK |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53617 | REDMI NOTE 15 5G CAMERA LENS BLACK |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53605 | REDMI NOTE 15 PRO 4G CAMERA LENS BLACK |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53607 | REDMI NOTE 15 PRO 5G CAMERA LENS BLACK |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53621 | REDMI NOTE 15 PRO CAMERA LENS BLACK |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53616 | REDMI NOTE 15 PRO PLUS 5G CAMERA LENS BLACK |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53627 | REDMI NOTE 17 PRO 5G CAMERA LENS BLACK |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53630 | REDMI NOTE A7 PRO 5G CAMERA LENS BLACK |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53686 | REDMI POCO C81X CAMERA LENS BLACK |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53488 | SAMSUNG A07 CAMERA LENS - Black |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53489 | SAMSUNG A07 CAMERA LENS - Silver |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53484 | SAMSUNG A08 CAMERA LENS - Black |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53485 | SAMSUNG A08 CAMERA LENS - Silver |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53478 | SAMSUNG A15 CAMERA LENS |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53490 | SAMSUNG A16 CAMERA LENS BLACK |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53550 | SAMSUNG A17 CAMERA LENS BLACK |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53549 | SAMSUNG A17 CAMERA LENS SILVER |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53551 | SAMSUNG A18 CAMERA LENS BLACK |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53552 | SAMSUNG A18 CAMERA LENS SILVER |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 49927 | SAMSUNG A26 CAMERA LENS BLACK |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53541 | SAMSUNG A26 CAMERA LENS BLACK |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 49966 | SAMSUNG A26 CAMERA LENS SILVER |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53543 | SAMSUNG A26 CAMERA LENS SILVER |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53495 | SAMSUNG A27 CAMERA LENS - Black |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53496 | SAMSUNG A27 CAMERA LENS - Silver |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 49934 | SAMSUNG A36 CAMERA LENS BLACK |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53546 | SAMSUNG A36 CAMERA LENS BLACK |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 49968 | SAMSUNG A36 CAMERA LENS SILVER |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53545 | SAMSUNG A36 CAMERA LENS SILVER |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53501 | SAMSUNG A37 CAMERA LENS - Black |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53502 | SAMSUNG A37 CAMERA LENS - Silver |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53480 | SAMSUNG A54 CAMERA LENS |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 49935 | SAMSUNG A56 CAMERA LENS BLACK |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53547 | SAMSUNG A56 CAMERA LENS BLACK |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 49969 | SAMSUNG A56 CAMERA LENS SILVER |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53548 | SAMSUNG A56 CAMERA LENS SILVER |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53504 | SAMSUNG A57 CAMERA LENS - Black |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53505 | SAMSUNG A57 CAMERA LENS - Silver |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29883 | SAMSUNG S22 ULTRA CAMERA LENS - Black |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29884 | SAMSUNG S22 ULTRA CAMERA LENS - Silver |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29870 | SAMSUNG S23 CAMERA LENS - Black |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29871 | SAMSUNG S23 CAMERA LENS - Silver |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29865 | SAMSUNG S23 PLUS CAMERA LENS - Black |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29866 | SAMSUNG S23 PLUS CAMERA LENS - Silver |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29851 | SAMSUNG S23 ULTRA CAMERA LENS - Black |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29852 | SAMSUNG S23 ULTRA CAMERA LENS - Silver |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29846 | SAMSUNG S24 CAMERA LENS - Black |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29847 | SAMSUNG S24 CAMERA LENS - Silver |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29840 | SAMSUNG S24 PLUS CAMERA LENS - Black |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29841 | SAMSUNG S24 PLUS CAMERA LENS - Silver |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29835 | SAMSUNG S24 ULTRA CAMERA LENS - Titanium Black |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 29836 | SAMSUNG S24 ULTRA CAMERA LENS - Titanium Silver |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53466 | SAMSUNG S25 CAMERA LENS - Black |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53467 | SAMSUNG S25 CAMERA LENS - Silver |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 49936 | SAMSUNG S25 CAMERA LENS BLACK |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53471 | SAMSUNG S25 EDGE CAMERA LENS - Black |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53472 | SAMSUNG S25 EDGE CAMERA LENS - Silver |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 49962 | SAMSUNG S25 EDGE CAMERA LENS BLACK |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53476 | SAMSUNG S25 FE CAMERA LENS - Black |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53477 | SAMSUNG S25 FE CAMERA LENS - Silver |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53460 | SAMSUNG S25 PLUS CAMERA LENS - Black |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53461 | SAMSUNG S25 PLUS CAMERA LENS - Silver |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 49904 | SAMSUNG S25 PLUS CAMERA LENS BLACK |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53455 | SAMSUNG S25 ULTRA CAMERA LENS - Black |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53456 | SAMSUNG S25 ULTRA CAMERA LENS - Silver |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 49938 | SAMSUNG S25 ULTRA CAMERA LENS BLACK |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 49952 | SAMSUNG S25 ULTRA CAMERA LENS SILVER |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53445 | SAMSUNG S26 CAMERA LENS - Black |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53446 | SAMSUNG S26 CAMERA LENS - Silver |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53435 | SAMSUNG S26 FE CAMERA LENS - Black |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53436 | SAMSUNG S26 FE CAMERA LENS - Silver |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53450 | SAMSUNG S26 PLUS CAMERA LENS - Black |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53451 | SAMSUNG S26 PLUS CAMERA LENS - Silver |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53440 | SAMSUNG S26 ULTRA CAMERA LENS - Black |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53441 | SAMSUNG S26 ULTRA CAMERA LENS - Silver |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 49978 | SAMSUNG S26 ULTRA CAMERA LENS BLACK |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 49976 | SAMSUNG S26 ULTRA CAMERA LENS SILVER |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 49940 | SAMSUNG Z FLIP 6 CAMERA LENS BLACK |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 49972 | SAMSUNG Z FLIP 7 CAMERA LENS BLACK |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 49964 | SAMSUNG Z FOLD 6 CAMERA LENS BLACK |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 49970 | SAMSUNG Z FOLD 7 CAMERA LENS BLACK |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53554 | SAMSUNG Z FOLD 7 CAMERA LENS BLACK |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53557 | SAMSUNG Z FOLD 7 CAMERA LENS SILVER |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53558 | SAMSUNG Z FOLD 8 CAMERA LENS BLACK |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53561 | SAMSUNG Z FOLD 8 CAMERA LENS SILVER |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53682 | SAMSUNG Z FOLD 8 ULTRA CAMERA LENS BLACK |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 53684 | SAMSUNG Z FOLD 8 ULTRA CAMERA LENS SILVER |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 49974 | XIAOMI REDMI 14C CAMERA LENS BLACK |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 49999 | XIAOMI REDMI A5/POCO C71 4G CAMERA LENS BLACK |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 49982 | XIAOMI REDMI NOTE 13 4G CAMERA LENS BLACK |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 49997 | XIAOMI REDMI NOTE 13 5G CAMERA LENS BLACK |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 49991 | XIAOMI REDMI NOTE 13 PRO 4G CAMERA LENS BLACK |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 49995 | XIAOMI REDMI NOTE 13 PRO 5G CAMERA LENS BLACK |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 49980 | XIAOMI REDMI NOTE 13 PRO+ 5G CAMERA LENS BLACK |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 49984 | XIAOMI REDMI NOTE 14 4G CAMERA LENS BLACK |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |
| 49993 | XIAOMI REDMI NOTE 14 PRO 4G CAMERA LENS BLACK |  | Phone Parts | Camera Lens | HIGH | retail blister/box protector packaging on image |

## Products proposed for Parts

HIGH-confidence Parts already correct among camera-lens SKUs: 412. These stay in Parts. No automatic move is proposed.

Front camera 305, back camera 300, and camera flex 2 also stay in Parts.

Sample already-correct Parts:

| Woo ID | Title | SKU | Current | Leaf | Confidence | Reason |
| --- | --- | --- | --- | --- | --- | --- |
| 4939 | IPHONE 15 PRO MAX CAMERA LENS |  | Phone Parts | Camera Lens | HIGH | bare replacement lens glass; no retail accessory packaging |
| 37832 | IPHONE 17 PRO MAX CAMERA LENS PACK | 250839 | Phone Parts | Camera Lens | HIGH | bare replacement lens glass; no retail accessory packaging |
| 50670 | IPHONE 17E CAMERA LENS PACK | 750930 | Phone Parts | Camera Lens | HIGH | bare replacement lens glass; no retail accessory packaging |
| 20696 | IPHONE 6S PLUS CAMERA LENS PACK | 150111 | Phone Parts | Camera Lens | HIGH | bare replacement lens glass; no retail accessory packaging |
| 38080 | SAMSUNG A07/A075 CAMERA LENS BLACK | 251020 | Phone Parts | Camera Lens | HIGH | bare replacement lens glass; no retail accessory packaging |
| 13556 | SAMSUNG GALAXY S7/G930 CAMERA LENS BLACK | 3502345 | Phone Parts | Camera Lens | HIGH | bare replacement lens glass; no retail accessory packaging |
| 30785 | XIAOMI POCO F1 CAMERA LENS | 550541 | Phone Parts | Camera Lens | HIGH | bare replacement lens glass; no retail accessory packaging |

## Products requiring manual review

51 camera-lens SKUs are not proposed for automatic movement.

- 46 LOW: WooCommerce placeholder or AVAILABLE IN STOCK image. Packaging cannot be confirmed.
- 4 MEDIUM: CAMERA LENS 3 IN 1 PACK titles are currently Accessories, but photos show unpackaged rings.
- 1 MEDIUM: TCL 10SE CAMERA LENS COMPLETE is currently Accessories, but the photo shows a replacement camera housing, not a retail protector box.

| Woo ID | Title | SKU | Current | Leaf | Confidence | Reason |
| --- | --- | --- | --- | --- | --- | --- |
| 47049 | ALCATEL 3L 2019 CAMERA LENS | 750489 | Phone Parts | Camera Lens | LOW | placeholder or stock image; cannot confirm packaging |
| 52003 | GOOGLE PIXEL 10 PRO FOLD 5G CAMERA LENS |  | Phone Parts | Camera Lens | LOW | placeholder or stock image; cannot confirm packaging |
| 51325 | GOOGLE PIXEL 10A CAMERA LENS | 7501010 | Phone Parts | Camera Lens | LOW | placeholder or stock image; cannot confirm packaging |
| 52010 | GOOGLE PIXEL 4A 4G CAMERA LENS |  | Phone Parts | Camera Lens | LOW | placeholder or stock image; cannot confirm packaging |
| 51314 | GOOGLE PIXEL 9A 5G CAMERA LENS | 750997 | Phone Parts | Camera Lens | LOW | placeholder or stock image; cannot confirm packaging |
| 50518 | HUAWEI HONOR 90 SMART CAMERA LENS | 750891 | Phone Parts | Camera Lens | LOW | placeholder or stock image; cannot confirm packaging |
| 48644 | LG K30 CAMERA LENS | 3507454 | Phone Parts | Camera Lens | LOW | placeholder or stock image; cannot confirm packaging |
| 48643 | LG K40(LM-X420) CAMERA LENS | 3507486 | Phone Parts | Camera Lens | LOW | placeholder or stock image; cannot confirm packaging |
| 48638 | LG K41S CAMERA LENS | 3507446 | Phone Parts | Camera Lens | LOW | placeholder or stock image; cannot confirm packaging |
| 48642 | LG K42/K52/K62 CAMERA LENS | 3507478 | Phone Parts | Camera Lens | LOW | placeholder or stock image; cannot confirm packaging |
| 48658 | LG K50 (LM-X520)/Q60 (LM-525) CAMERA LENS | 3507494 | Phone Parts | Camera Lens | LOW | placeholder or stock image; cannot confirm packaging |
| 48641 | LG K50S CAMERA LENS | 3507474 | Phone Parts | Camera Lens | LOW | placeholder or stock image; cannot confirm packaging |
| 48640 | LG K61 CAMERA LENS | 3507462 | Phone Parts | Camera Lens | LOW | placeholder or stock image; cannot confirm packaging |
| 55467 | REDMI 17 4G CAMERA LENS | 7501751 | Phone Parts | Camera Lens | LOW | placeholder or stock image; cannot confirm packaging |
| 55495 | REDMI 17 5G CAMERA LENS | 7501777 | Phone Parts | Camera Lens | LOW | placeholder or stock image; cannot confirm packaging |
| 55515 | REDMI 17C 5G CAMERA LENS | 7501798 | Phone Parts | Camera Lens | LOW | placeholder or stock image; cannot confirm packaging |
| 49065 | REDMI NOTE 14S CAMERA LENS | 750768 | Phone Parts | Camera Lens | LOW | placeholder or stock image; cannot confirm packaging |
| 55593 | REDMI NOTE 17 4G CAMERA LENS | 7501821 | Phone Parts | Camera Lens | LOW | placeholder or stock image; cannot confirm packaging |
| 55620 | REDMI NOTE 17 5G CAMERA LENS | 7501842 | Phone Parts | Camera Lens | LOW | placeholder or stock image; cannot confirm packaging |
| 55642 | REDMI NOTE 17 PRO 5G CAMERA LENS | 7501863 | Phone Parts | Camera Lens | LOW | placeholder or stock image; cannot confirm packaging |
| 11501 | SAMSUNG A06S CAMERA LENS BLACK | 350452 | Phone Parts | Camera Lens | LOW | placeholder or stock image; cannot confirm packaging |
| 55155 | SAMSUNG A07/A077 CAMERA LENS | 7501685 | Phone Parts | Camera Lens | LOW | placeholder or stock image; cannot confirm packaging |
| 55127 | SAMSUNG A08 4G/A085 CAMERA LENS | 7501664 | Phone Parts | Camera Lens | LOW | placeholder or stock image; cannot confirm packaging |
| 55182 | SAMSUNG A18 4G/A185 CAMERA LENS | 7501706 | Phone Parts | Camera Lens | LOW | placeholder or stock image; cannot confirm packaging |
| 52748 | SAMSUNG GALAXY A27 5G/A276 CAMERA LENS | 7501118 | Phone Parts | Camera Lens | LOW | placeholder or stock image; cannot confirm packaging |
| 48774 | SAMSUNG GALAXY A57 5G (A576) CAMERA LENS BLACK | 750598 | Phone Parts | Camera Lens | LOW | placeholder or stock image; cannot confirm packaging |
| 52758 | SAMSUNG GALAXY A9 2018/A920 CAMERA LENS | 7501128 | Phone Parts | Camera Lens | LOW | placeholder or stock image; cannot confirm packaging |
| 52762 | SAMSUNG GALAXY A9 2018/A920 CAMERA LENS BLACK | 7501132 | Phone Parts | Camera Lens | LOW | placeholder or stock image; cannot confirm packaging |
| 52761 | SAMSUNG GALAXY A9 2018/A920 CAMERA LENS BLUE | 7501131 | Phone Parts | Camera Lens | LOW | placeholder or stock image; cannot confirm packaging |
| 52763 | SAMSUNG GALAXY A9 2018/A920 CAMERA LENS PINK | 7501133 | Phone Parts | Camera Lens | LOW | placeholder or stock image; cannot confirm packaging |
| 24381 | SAMSUNG GALAXY M06 CAMERA LENS BLACK | 650166 | Phone Parts | Camera Lens | LOW | placeholder or stock image; cannot confirm packaging |
| 51434 | SAMSUNG GALAXY S10FE TAB X520/526 CAMERA LENS | 7501070 | Phone Parts | Camera Lens | LOW | placeholder or stock image; cannot confirm packaging |
| 48910 | SAMSUNG GALAXY S25 FE (S731b) CAMERA LENS BLACK | 750658 | Phone Parts | Camera Lens | LOW | placeholder or stock image; cannot confirm packaging |
| 48979 | SAMSUNG GALAXY S26 (S942B) CAMERA LENS BLACK | 750724 | Phone Parts | Camera Lens | LOW | placeholder or stock image; cannot confirm packaging |
| 55214 | SAMSUNG GALAXY S26 FE CAMERA LENS | 7501729 | Phone Parts | Camera Lens | LOW | placeholder or stock image; cannot confirm packaging |
| 48947 | SAMSUNG GALAXY S26 Plus (S947B) CAMERA LENS BLACK | 750690 | Phone Parts | Camera Lens | LOW | placeholder or stock image; cannot confirm packaging |
| 49037 | SAMSUNG GALAXY S26 Ultra (S948B) CAMERA LENS BLACK | 750626 | Phone Parts | Camera Lens | LOW | placeholder or stock image; cannot confirm packaging |
| 46716 | TCL 306 CAMERA LENS | 750439 | Phone Parts | Camera Lens | LOW | placeholder or stock image; cannot confirm packaging |
| 50500 | XIAOMI MI NOTE 10 CAMERA LENS | 750876 | Phone Parts | Camera Lens | LOW | placeholder or stock image; cannot confirm packaging |
| 49428 | XIAOMI REDMI 15 5G EU VERSION CAMERA LENS BLACK | 750848 | Phone Parts | Camera Lens | LOW | placeholder or stock image; cannot confirm packaging |
| 30288 | XIAOMI REDMI A3 PRO CAMERA LENS BLACK | 550292 | Phone Parts | Camera Lens | LOW | placeholder or stock image; cannot confirm packaging |
| 30306 | XIAOMI REDMI A4 CAMERA LENS BLACK | 550306 | Phone Parts | Camera Lens | LOW | placeholder or stock image; cannot confirm packaging |
| 48846 | XIAOMI REDMI NOTE 14 4G EU CAMERA LENS BLACK | 550769 | Phone Parts | Camera Lens | LOW | placeholder or stock image; cannot confirm packaging |
| 49011 | XIAOMI REDMI NOTE 15 PRO 4G CAMERA LENS | 750745 | Phone Parts | Camera Lens | LOW | placeholder or stock image; cannot confirm packaging |
| 52676 | XIAOMI REDMI NOTE 15 PRO 5G CAMERA LENS | 7501092 | Phone Parts | Camera Lens | LOW | placeholder or stock image; cannot confirm packaging |
| 52669 | XIAOMI REDMI NOTE 15 PRO PLUS 5G CAMERA LENS | 7501087 | Phone Parts | Camera Lens | LOW | placeholder or stock image; cannot confirm packaging |
| 5983 | IPHONE 14 PRO MAX CAMERA LENS 3 IN 1 PACK | 250222 | Accessories | Camera Lens 3-IN-1 | MEDIUM | title is a 3-in-1 pack; photo shows unpackaged rings |
| 6088 | IPHONE 15 PLUS CAMERA LENS 3 IN 1 PACK | 250172 | Accessories | Camera Lens 3-IN-1 | MEDIUM | title is a 3-in-1 pack; photo shows unpackaged rings |
| 6036 | IPHONE 15 PRO CAMERA LENS 3 IN 1 PACK | 250147 | Accessories | Camera Lens 3-IN-1 | MEDIUM | title is a 3-in-1 pack; photo shows unpackaged rings |
| 5874 | IPHONE 15 PRO MAX CAMERA LENS 3 IN 1 PACK | 250122 | Accessories | Camera Lens 3-IN-1 | MEDIUM | title is a 3-in-1 pack; photo shows unpackaged rings |
| 46592 | TCL 10SE CAMERA LENS COMPLETE | 750392 | Accessories | Camera Lens Complete | MEDIUM | complete kit title, image packaging not confirmed |

Placeholder products should keep their current category until a real product photo or supplier confirmation is available.

## Out of scope search hits

These matched the camera-lens search and were excluded from the lens move proposal:
- Woo 41842 2UUL CL21 CAMERA LENS CLEANER, Repair Tools
- Woo 35348 / 35347 HOCO PH34 desktop stands, already accessories

## Files that would change after approval

No files were changed for classification except this report. A later approved implementation would likely touch:
- `backend/product_taxonomy.py` and live `/var/www/samphone-main/backend/product_taxonomy.py`
- `myapi/product_taxonomy.py` and live `/var/www/myapi/product_taxonomy.py`
- `backend/camera_lens_packaging.py` and packaging data, after the map is rebuilt from this review
- `backend/services/catalog_service.py`
- website `artifacts/samphone/src/lib/catalog-taxonomy.ts`, `camera-lens-packaging.ts`, `model-catalog.ts`
- app `frontend/src/cameraLensPackaging.ts` and category filters
- admin review UI in `AdminProductBoard.tsx`
- samphone.pt Woo category assignment for Accessories vs Parts, without changing slugs of existing products

The backend must remain the authoritative source. The mobile app should read the same category assignment and not apply a second conflicting rule.

Admin already can view and change taxonomy top/sub. It does not yet have an uncertain-classification queue or an audit-report screen. Those can be added after approval, without changing SKU, product ID, or WooCommerce ID.

## Database changes proposed

None applied.

If approved later, staging-only changes would be limited to category assignment:
- set taxonomy_top/taxonomy_sub for the 315 HIGH retail protectors to accessories / screen-protectors
- set the public shopping category to Accessories for those same products
- keep the 412 bare lens SKUs and all camera modules/flex in Parts
- leave the 51 review SKUs unchanged
- preserve SKU, product ID, WooCommerce ID, price, stock, images, and product URLs
- on samphone.pt, add Accessories membership for retail protectors and keep model categories where needed for browsing

No production migration, live database write, or WooCommerce bulk update is proposed in this step.

## Reversible category-change plan

1. Keep production frozen.
2. Copy the current assignment of every affected Woo ID: category, leaf, taxonomy_top, taxonomy_sub, and PT category membership.
3. Apply the 315 HIGH Accessories moves only on a staging catalogue or isolated database.
4. Re-test website, app API, search, filters, product pages, and admin edit.
5. Review the 51 uncertain products manually.
6. Apply production only after explicit approval.

## Rollback instructions

If a later approved apply must be reversed:
1. Restore each changed Woo ID from the pre-change assignment snapshot.
2. Restore taxonomy_top, taxonomy_sub, public category, and PT category membership only.
3. Do not restore prices, stock, images, SKUs, or product IDs, because those fields must not be changed by this work.
4. Restart only the catalogue API processes if a code rollback is also required.
5. Confirm samphone.eu, samphone.pt, and the app API again show the previous category for a sample of moved and unmoved products.

The latest verified isolated database restore remains the 25 December 2026 dump used in Gate C. That restore is a disaster-recovery path, not the first rollback for a category-only change.

## Safety statement

- Production data was not modified.
- Prices, stock, images, SKUs, and WooCommerce IDs were not changed.
- No products were deleted or duplicated.
- No production migration was applied.
- No website or mobile app deploy was made.
- FRONTEND_DEPLOY_LOCK remains in force.
- Category changes wait for explicit approval after this report is reviewed.

## Decision needed

Please review the 315 proposed Parts-to-Accessories moves and the 51 manual-review products. Catalogue changes will start only after explicit approval.
