import { describe, expect, it } from "vitest";
import { filterCatalogForCustomer } from "./customer-price";
import type { WooProduct } from "./woocommerce";

function product(partial: Partial<WooProduct> & Pick<WooProduct, "id" | "name">): WooProduct {
  return {
    images: [],
    ...partial,
  } as WooProduct;
}

describe("filterCatalogForCustomer", () => {
  const placeholder = product({
    id: 50653,
    name: "IPHONE 17E BACK COVER+FRAME BLACK",
    images: [{ id: 0, src: "https://samphone.pt/wp-content/uploads/woocommerce-placeholder.png", name: "", alt: "" }],
  });
  const withPhoto = product({
    id: 1,
    name: "IPHONE 17E LCD",
    images: [{ id: 0, src: "https://cdn.example.com/a.jpg", name: "", alt: "" }],
  });

  it("default keeps placeholder-only products (PT parity)", () => {
    const out = filterCatalogForCustomer([placeholder, withPhoto], null);
    expect(out.map((p) => p.id).sort()).toEqual([1, 50653]);
  });

  it("requireImage:true still hides placeholders when asked", () => {
    const out = filterCatalogForCustomer([placeholder, withPhoto], null, { requireImage: true });
    expect(out.map((p) => p.id)).toEqual([1]);
  });
});
