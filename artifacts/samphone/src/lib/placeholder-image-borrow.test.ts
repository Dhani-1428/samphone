import assert from "node:assert/strict";
import { describe, it } from "node:test";
import {
  borrowPlaceholderImages,
  productColorKey,
  productModelStem,
} from "./placeholder-image-borrow.ts";
import type { WooProduct } from "./woocommerce.ts";

function product(
  id: number,
  name: string,
  src: string | null,
): WooProduct {
  return {
    id,
    name,
    images: src ? [{ id: 1, src, name: "", alt: src.includes("placeholder") ? "Placeholder Image" : name }] : [],
  } as WooProduct;
}

describe("productColorKey / productModelStem", () => {
  it("extracts colour and stem for FRAME vs WITHOUT FLEX", () => {
    assert.equal(productColorKey("IPHONE 17E BACK COVER+FRAME BLACK"), "black");
    assert.equal(productColorKey("IPHONE 17E BACK COVER WITHOUT FLEX SOFT PINK"), "soft pink");
    assert.equal(productModelStem("IPHONE 17E BACK COVER+FRAME BLACK"), "iphone 17e");
    assert.equal(productModelStem("IPHONE 17E BACK COVER WITHOUT FLEX BLACK"), "iphone 17e");
  });
});

describe("borrowPlaceholderImages", () => {
  it("borrows WITHOUT FLEX photo for FRAME placeholder of same colour", () => {
    const donor = product(
      50660,
      "IPHONE 17E BACK COVER WITHOUT FLEX BLACK",
      "https://www.samphone.pt/wp-content/uploads/2026/07/17e-blk.png",
    );
    const placeholder = product(
      50653,
      "IPHONE 17E BACK COVER+FRAME BLACK",
      "https://samphone.pt/wp-content/uploads/woocommerce-placeholder.png",
    );
    const pink = product(
      50659,
      "IPHONE 17E BACK COVER WITHOUT FLEX SOFT PINK",
      "https://www.samphone.pt/wp-content/uploads/2026/07/pink-17e.png",
    );
    const out = borrowPlaceholderImages([placeholder, donor, pink]);
    const fixed = out.find((p) => p.id === 50653)!;
    assert.equal(fixed.images?.[0]?.src, donor.images[0].src);
    assert.equal(fixed.images?.[0]?.alt, "IPHONE 17E BACK COVER+FRAME BLACK");
  });

  it("does not borrow across colours", () => {
    const donor = product(
      1,
      "IPHONE 17E BACK COVER WITHOUT FLEX WHITE",
      "https://www.samphone.pt/wp-content/uploads/2026/07/wht-17e.png",
    );
    const placeholder = product(
      2,
      "IPHONE 17E BACK COVER+FRAME BLACK",
      "https://samphone.pt/wp-content/uploads/woocommerce-placeholder.png",
    );
    const out = borrowPlaceholderImages([placeholder, donor]);
    assert.match(out[0].images?.[0]?.src || "", /woocommerce-placeholder/i);
  });
});
