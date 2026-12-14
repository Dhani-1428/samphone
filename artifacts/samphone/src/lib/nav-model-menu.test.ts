import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { assignNavFamily, canonicalMenuLabel, isCatalogDeviceModel, menuBrandsForModel } from "./nav-model-menu.ts";

describe("catalog model menus", () => {
  it("drops category buckets that are not devices", () => {
    assert.equal(isCatalogDeviceModel("Samsung Batteries"), false);
    assert.equal(isCatalogDeviceModel("GALAXY S SERIES"), false);
    assert.equal(isCatalogDeviceModel("HDMI Cable"), false);
    assert.equal(isCatalogDeviceModel("Samsung"), false);
    assert.equal(isCatalogDeviceModel("Samsung Galaxy A01"), true);
  });

  it("files live catalog names into the visible brand columns", () => {
    assert.deepEqual(menuBrandsForModel("Honor 400", "Huawei"), ["huawei", "honor"]);
    assert.equal(assignNavFamily("huawei", "Honor 400"), "honor-series");
    assert.equal(assignNavFamily("samsung", "Samsung Galaxy S 23 ultra"), "s-series");
    assert.equal(assignNavFamily("samsung", "Samsung-S-22-ultra"), "s-series");
    assert.equal(assignNavFamily("samsung", "Samsung Galaxy Fold (F900)"), "z-series");
    assert.equal(assignNavFamily("samsung", "Samsung Galaxy Note (S9) X710"), "samsung-tablets");
    assert.equal(assignNavFamily("oppo-reno", "Oppo A54"), "a-series");
    assert.equal(assignNavFamily("oppo-reno", "Oppo Reno10 Pro"), "reno-series");
    assert.equal(assignNavFamily("huawei", "Huawei P Smart 2021"), "p-series");
    assert.equal(assignNavFamily("motorola", "Motorola G PLAY 2021"), "g-series");
    assert.deepEqual(menuBrandsForModel("Oppo Reno 8", "Oppo"), ["oppo-reno"]);
    assert.deepEqual(menuBrandsForModel("15 PRO", "Other"), ["iphone"]);
    assert.deepEqual(menuBrandsForModel("One Plus 13R", "Other"), ["oneplus"]);
    assert.deepEqual(menuBrandsForModel("Lenovo Tab M10", "Other"), ["tablets", "lenovo"]);
    assert.deepEqual(menuBrandsForModel("Samsung Batteries", "Samsung"), []);
  });

  it("keeps iPhone 13 Pro Max and the 18 series even when the catalog name is odd", () => {
    assert.equal(canonicalMenuLabel("I PHONE 13 PRO MAX", "iphone"), "iPhone 13 Pro Max");
    assert.equal(canonicalMenuLabel("13 PRO", "iphone"), "iPhone 13 Pro");
    assert.equal(canonicalMenuLabel("13 PRO MAX", "iphone"), "iPhone 13 Pro Max");
    assert.equal(canonicalMenuLabel("iPhone 18 Pro MAx", "iphone"), "iPhone 18 Pro Max");
    assert.equal(canonicalMenuLabel("iPhone 18", "apple"), "iPhone 18");
    assert.equal(assignNavFamily("iphone", "iPhone 18 Pro Max"), "iphones");
    assert.ok(isCatalogDeviceModel("iPhone 18"));
    assert.deepEqual(menuBrandsForModel("I PHONE 13 PRO MAX", "Other"), ["iphone"]);
    assert.deepEqual(menuBrandsForModel("iPhone 18 Pro MAx", "Apple"), ["iphone"]);
  });
});
