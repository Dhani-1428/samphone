import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { classifyCatalogProduct, isCustomerAccessoryProduct, isRepairPartProduct } from "./catalog-taxonomy.ts";
import { compareModelSerial } from "./model-sort.ts";
import { parseSearchQuery, productMatchesParsedQuery, rankSearchResults } from "./search-parse.ts";

const catalog = [
  { name: "Back Cover iPhone 17 Pro Max Black" },
  { name: "Silicon Soft Jelly Case iPhone 17 Pro Max" },
  { name: "LCD OLED iPhone 17 Pro Max" },
  { name: "Battery iPhone 17 Pro Max" },
  { name: "Back Cover iPhone 17 Pro" },
  { name: "LCD iPhone 17 Pro" },
  { name: "Back Cover iPhone 16 Pro Max" },
  { name: "Tempered Glass iPhone 16 Pro Max" },
  { name: "LCD iPhone 15" },
  { name: "Back Cover iPhone 15" },
  { name: "Charger USB-C 25W" },
  { name: "Back Cover Galaxy S24 Ultra" },
  { name: "Battery Galaxy S24 Ultra" },
  { name: "LCD Redmi Note 13" },
  { name: "Back Cover Redmi Note 13" },
  { name: "Earphones TWS" },
];

describe("model serial order", () => {
  it("keeps a generation together, newest first", () => {
    const labels = ["iPhone 16E", "iPhone 17 Pro", "iPhone 15", "iPhone 17 Pro Max", "iPhone 17"];
    labels.sort(compareModelSerial);
    assert.deepEqual(labels, ["iPhone 17 Pro Max", "iPhone 17 Pro", "iPhone 17", "iPhone 16E", "iPhone 15"]);
  });
});

describe("catalog taxonomy", () => {
  it("keeps jelly/silicone cases in Accessories; OEM back covers in Parts", () => {
    const jelly = classifyCatalogProduct({
      name: "Silicon Soft Jelly Cover iPhone 17 Pro Max",
      catalogGroup: "Phone Parts",
      partType: "Screen / LCD Assembly",
    });
    assert.equal(jelly.category, "accessories");
    assert.equal(jelly.subcategory, "case");
    assert.ok(jelly.issues.includes("invalid-combo:accessory-in-phone-parts"));

    const cover = classifyCatalogProduct({
      name: "Back Cover iPhone 17 Pro Max",
      catalogGroup: "Phone Parts",
    });
    assert.equal(cover.category, "parts");
    assert.equal(cover.subcategory, "housing");
    assert.equal(cover.typeId, "back-cover");

    const lcd = classifyCatalogProduct({ name: "Touch + LCD OLED iPhone 17 Pro Max" });
    assert.equal(lcd.category, "parts");
    assert.equal(lcd.subcategory, "screen");
  });

  it("puts open CAMERA LENS and PACK in Parts; boxed kits in Accessories", () => {
    for (const name of [
      "XIAOMI MI 10 LITE 5G CAMERA LENS BLACK",
      "SAMSUNG A04S/A047 CAMERA LENS BLACK",
      "SAMSUNG GALAXY S24 FE/S721 CAMERA LENS BLACK",
      "IPHONE 16 PRO MAX CAMERA LENS PACK",
      "IPHONE 17 PRO MAX CAMERA LENS PACK",
      "IPHONE 17 PRO MAX câmara LENS PACK",
      "SAMSUNG A04S CAMERA LENS PACK",
    ]) {
      for (const catalogGroup of ["Accessories", "Original Accessories", "Phone Parts", ""]) {
        const p = { name, catalogGroup, taxonomyTop: "parts" as const };
        const cls = classifyCatalogProduct(p);
        assert.equal(cls.category, "parts", `${name} (${catalogGroup})`);
        assert.equal(cls.typeId, "camera-lens", name);
        assert.equal(isRepairPartProduct(p), true, name);
        assert.equal(isCustomerAccessoryProduct(p), false, name);
      }
    }
    const packedLens = {
      id: 53327,
      name: "IPHONE 18 PRO MAX CAMERA LENS - Blue",
      catalogGroup: "Phone Parts",
      taxonomyTop: "accessories" as const,
    };
    assert.equal(classifyCatalogProduct(packedLens).category, "accessories");
    assert.equal(isCustomerAccessoryProduct(packedLens), true);
    assert.equal(isRepairPartProduct(packedLens), false);
    for (const name of [
      "XIAOMI MI 10 LITE 5G BACK COVER DREAM WHITE",
      "XIAOMI MI 10 LITE 5G BACK COVER COSMIC GRAY",
      "Xiaomi mi 10 lite 5g back cover dream white",
    ]) {
      const cls = classifyCatalogProduct({ name, catalogGroup: "Accessories" });
      assert.equal(cls.category, "parts", name);
      assert.equal(cls.typeId, "back-cover", name);
    }
    assert.equal(classifyCatalogProduct({ name: "iPhone 15 Pro Max Rear Camera" }).category, "parts");
    assert.equal(
      classifyCatalogProduct({ name: "Xiaomi Mi 10 Lite 5G Camera Lens 3-IN-1" }).category,
      "accessories",
    );
    assert.equal(
      classifyCatalogProduct({ name: "Samsung S24 Camera Lens Cover Black" }).category,
      "accessories",
    );
    assert.equal(
      classifyCatalogProduct({ name: "IPHONE 16 CAMERA LENS WITH BOX" }).category,
      "accessories",
    );
    assert.equal(
      classifyCatalogProduct({ name: "SAMSUNG A56 CAMERA LENS PACKAGING BLACK" }).category,
      "accessories",
    );
  });

  it("keeps parts and accessories in their own sections even with mixed API tags", () => {
    assert.equal(
      classifyCatalogProduct({ name: "Touch + LCD OLED iPhone 17 Pro Max", catalogGroup: "Original Accessories" }).category,
      "parts",
    );
    assert.equal(classifyCatalogProduct({ name: "Battery iPhone 17 Pro Max", catalogGroup: "Accessories" }).category, "parts");
    assert.equal(
      classifyCatalogProduct({ name: "Silicon Soft Jelly Cover iPhone 17 Pro Max", catalogGroup: "Phone Parts" }).category,
      "accessories",
    );
    assert.equal(
      classifyCatalogProduct({ name: "Tempered Glass iPhone 17 Pro Max", catalogGroup: "Phone Parts" }).category,
      "accessories",
    );
    assert.equal(classifyCatalogProduct({ name: "Back Cover iPhone 17 Pro Max Black", catalogGroup: "Phone Parts" }).category, "parts");
    assert.equal(classifyCatalogProduct({ name: "MagSafe Case iPhone 17 Pro Max", catalogGroup: "Phone Parts" }).category, "accessories");
    assert.equal(
      classifyCatalogProduct({ name: "Charging Port Flex iPhone 17 Pro Max", catalogGroup: "Original Accessories" }).category,
      "parts",
    );
    assert.equal(classifyCatalogProduct({ name: "Bumper Frame Case iPhone 17 Pro Max" }).category, "accessories");
    assert.equal(classifyCatalogProduct({ name: "iPhone 17 Pro Max Housing", catalogGroup: "Phone Parts" }).category, "parts");
    for (const title of [
      "iPhone 16 Pro Max Back Cover + Frame Black Titanium",
      "iPhone 16 Pro Max Back Cover With Magnet +wireless Flash Black Titanium",
      "iPhone 16 Pro Max Back Cover With Magnet+wireless Flash White Titanium",
      "iPhone 16 Pro Max Back Cover With Magnet +wireless Flash Natural Titanium",
      "iPhone 16 Pro Max Back Cover+frame Natural Titanium",
      "iPhone 16 Pro Max Back Cover+frame Desert Titanium",
    ]) {
      const housing = classifyCatalogProduct({ name: title, catalogGroup: "Accessories" });
      assert.equal(housing.category, "parts", title);
      assert.equal(housing.subcategory, "housing", title);
    }
    assert.equal(classifyCatalogProduct({ name: "iPhone 14 Pro Max Ear Speaker" }).category, "parts");
    assert.equal(classifyCatalogProduct({ name: "iPhone 14 Pro Max Flash Light Flex" }).category, "parts");
    assert.equal(classifyCatalogProduct({ name: "iPhone 14 Pro Max Vibrater" }).category, "parts");
    assert.equal(classifyCatalogProduct({ name: "iPhone 14 Pro Max Vibrator" }).category, "parts");
    assert.equal(classifyCatalogProduct({ name: "Samsung Galaxy A600 Headphone Jack" }).category, "parts");
    assert.equal(classifyCatalogProduct({ name: "iPhone 13 Headphone Jack" }).category, "parts");
    assert.equal(classifyCatalogProduct({ name: "Xiaomi Redmi Note 8 Audio Jack" }).category, "parts");
    assert.equal(
      classifyCatalogProduct({ name: "Iser Sk1062 Usb-c To 3.5mm Audio Jack Audio Adapter, 9cm" }).category,
      "accessories",
    );
    assert.equal(classifyCatalogProduct({ name: "Ikrea Stereo Earbuds 3.5 Jack Wc3418 Black" }).category, "accessories");
    assert.equal(classifyCatalogProduct({ name: "Hoco Bluetooth Speaker" }).category, "accessories");
    assert.equal(classifyCatalogProduct({ name: "iPhone 17 Pro Max Battery Cover Black" }).category, "parts");
    assert.equal(classifyCatalogProduct({ name: "Silicon Soft Jelly iPhone 17 Pro Max" }).category, "accessories");
    assert.equal(classifyCatalogProduct({ name: "Antishock Cover iPhone 17 Pro Max" }).category, "accessories");
    assert.equal(classifyCatalogProduct({ name: "Camera Lens 3 in 1 iPhone 17 Pro Max" }).category, "accessories");
    assert.equal(classifyCatalogProduct({ name: "Camera Lens iPhone 17 Pro Max" }).category, "parts");
    assert.equal(classifyCatalogProduct({ name: "Camera Lens Pack iPhone 17 Pro Max" }).category, "parts");
    assert.equal(
      classifyCatalogProduct({
        id: 53327,
        name: "IPHONE 18 PRO MAX CAMERA LENS - Blue",
        taxonomyTop: "accessories",
      }).category,
      "accessories",
    );
    assert.equal(classifyCatalogProduct({ name: "iPhone 17 Pro Max", partType: "Battery" }).category, "parts");
    assert.equal(classifyCatalogProduct({ name: "iPhone 17 Pro Max 256GB", partType: "Battery" }).category, "parts");
    assert.equal(classifyCatalogProduct({ name: "Sim Tray iPhone 17 Pro Max" }).category, "parts");
    assert.equal(classifyCatalogProduct({ name: "Hoco USB-C Charger 20W" }).category, "accessories");
  });

  it("puts complete phones in Accessories, not Parts", () => {
    assert.equal(classifyCatalogProduct({ name: "iPhone 17 Pro Max 256GB", catalogGroup: "Phone Parts" }).category, "accessories");
    assert.equal(classifyCatalogProduct({ name: "iPhone 17 Pro Max 256GB" }).subcategory, "device");
    assert.equal(classifyCatalogProduct({ name: "Samsung Galaxy A15 128GB" }).category, "accessories");
    assert.equal(classifyCatalogProduct({ name: "Touch + LCD OLED iPhone 17 Pro Max" }).category, "parts");
    assert.equal(classifyCatalogProduct({ name: "Battery iPhone 17 Pro Max" }).category, "parts");
  });

  it("treats outer cases as accessories and OEM back covers as parts", () => {
    const soft = classifyCatalogProduct({ name: "MagSafe Case iPhone 17 Pro Max" });
    assert.equal(soft.category, "accessories");
    assert.equal(soft.subcategory, "case");
    const jelly = classifyCatalogProduct({ name: "Silicon Soft Jelly iPhone 17 Pro Max" });
    assert.equal(jelly.category, "accessories");
    assert.equal(jelly.subcategory, "case");
    const back = classifyCatalogProduct({ name: "Back Cover iPhone 17 Pro Max" });
    assert.equal(back.category, "parts");
    assert.equal(back.subcategory, "housing");
    assert.equal(back.typeId, "back-cover");
  });
});

describe("search parser", () => {
  it("is order-independent for covers + 17 pro max", () => {
    const queries = ["covers 17 pro max", "17 pro max covers", "pro max 17 cover", "17promax cover"];
    for (const q of queries) {
      const parsed = parseSearchQuery(q);
      assert.equal(parsed.model?.id, "iphone-17-pro-max");
      assert.equal(parsed.type?.id, "back-cover");
      const hits = rankSearchResults(q, catalog);
      assert.ok(hits.length >= 1);
      assert.ok(hits.every((p) => /17 pro max/i.test(p.name) && /cover|case|jelly|capa/i.test(p.name)));
      assert.ok(!hits.some((p) => /lcd/i.test(p.name)));
    }
  });

  it("resolves aliases and typos as a fallback", () => {
    assert.equal(parseSearchQuery("17pm covers").model?.id, "iphone-17-pro-max");
    assert.equal(parseSearchQuery("iphone17promax").model?.id, "iphone-17-pro-max");
    const typo = parseSearchQuery("iphone 17 pro maxx");
    assert.equal(typo.model?.id, "iphone-17-pro-max");
    assert.equal(typo.modelExact, false);
  });

  it("handles model-only queries across five models", () => {
    const cases = [
      ["iphone 17 pro max", "iphone-17-pro-max"],
      ["17 pro", "iphone-17-pro"],
      ["16 pro max", "iphone-16-pro-max"],
      ["iphone 15", "iphone-15"],
      ["s24 ultra", "galaxy-s24-ultra"],
      ["redmi note 13", "redmi-note-13"],
    ] as const;
    for (const [q, id] of cases) {
      const parsed = parseSearchQuery(q);
      assert.equal(parsed.model?.id, id);
      assert.equal(parsed.type, null);
      const hits = rankSearchResults(q, catalog);
      assert.ok(hits.length >= 1);
      assert.ok(hits.every((p) => productMatchesParsedQuery(p, parsed)));
    }
  });

  it("handles type-only queries", () => {
    const parsed = parseSearchQuery("covers");
    assert.equal(parsed.model, null);
    assert.equal(parsed.type?.id, "back-cover");
    const hits = rankSearchResults("covers", catalog);
    assert.ok(hits.length >= 4);
    assert.ok(hits.every((p) => /cover|case|jelly|capa|magsafe/i.test(p.name)));
  });

  it("matches generation numbers and translated cover words", () => {
    assert.equal(parseSearchQuery("17").model, null);
    const seventeen = rankSearchResults("17", catalog);
    assert.ok(seventeen.some((p) => /iphone 17/i.test(p.name)));
    assert.ok(seventeen.some((p) => /17 pro max/i.test(p.name)));
    assert.ok(seventeen.every((p) => /(?:^|[^0-9])17(?:[^0-9]|$)/.test(p.name)));

    const capas = rankSearchResults("capas", catalog);
    assert.ok(capas.length >= 4);
    assert.ok(capas.every((p) => /cover|case|jelly|capa|magsafe/i.test(p.name)));
    assert.ok(!capas.some((p) => /\blcd\b/i.test(p.name)));

    const ordered = rankSearchResults("17", [
      { name: "Back Cover Galaxy S17" },
      { name: "Back Cover iPhone 17" },
      { name: "Back Cover Redmi 17" },
    ]);
    assert.deepEqual(
      ordered.map((p) => p.name),
      ["Back Cover iPhone 17", "Back Cover Galaxy S17", "Back Cover Redmi 17"],
    );
  });

  it("compound queries per model stay on that model and type", () => {
    const rows = [
      ["battery galaxy s24 ultra", "galaxy-s24-ultra", "battery"],
      ["lcd redmi note 13", "redmi-note-13", "screen"],
      ["cover iphone 15", "iphone-15", "back-cover"],
      ["tempered 16 pro max", "iphone-16-pro-max", "screen-protector"],
      ["lcd 17 pro", "iphone-17-pro", "screen"],
    ] as const;
    for (const [q, modelId, typeId] of rows) {
      const parsed = parseSearchQuery(q);
      assert.equal(parsed.model?.id, modelId, q);
      assert.equal(parsed.type?.id, typeId, q);
      const hits = rankSearchResults(q, catalog);
      assert.ok(hits.length >= 1, q);
      assert.ok(hits.every((p) => productMatchesParsedQuery(p, parsed)), q);
    }
  });
});
