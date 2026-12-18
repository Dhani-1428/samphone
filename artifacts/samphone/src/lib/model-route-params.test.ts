import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { brandModelRedirectPath, resolveModelCatalogParams } from "./model-route-params.ts";

describe("resolveModelCatalogParams", () => {
  it("treats two-segment routes as brand + model (not family-only)", () => {
    const r = resolveModelCatalogParams({ brand: "apple", model: "iphone-17-pro-max" });
    assert.equal(r.brand, "apple");
    assert.equal(r.model, "iphone-17-pro-max");
    assert.equal(r.family, "iphone-17-pro-max");
  });

  it("keeps three-segment brand/family/model", () => {
    const r = resolveModelCatalogParams({
      brand: "apple",
      family: "iphone",
      model: "iphone-17-pro-max",
    });
    assert.equal(r.family, "iphone");
    assert.equal(r.model, "iphone-17-pro-max");
  });

  it("handles missing model (invalid slug)", () => {
    const r = resolveModelCatalogParams({ brand: "apple" });
    assert.equal(r.model, undefined);
    assert.equal(r.family, "iphones");
  });
});

describe("brandModelRedirectPath", () => {
  it("redirects brand/model to canonical model URL", () => {
    assert.equal(
      brandModelRedirectPath("apple", "iphone-17-pro-max"),
      "/model/apple/iphone-17-pro-max",
    );
  });
});
