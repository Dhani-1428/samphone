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

  it("recovers two-segment model from pathname when params.model is missing", () => {
    const r = resolveModelCatalogParams({ brand: "apple" }, "/model/apple/iphone-17e");
    assert.equal(r.brand, "apple");
    assert.equal(r.model, "iphone-17e");
    assert.equal(r.family, "iphone-17e");
  });

  it("recovers brand+model from pathname when params are empty", () => {
    const r = resolveModelCatalogParams({}, "/model/apple/iphone-17e");
    assert.equal(r.brand, "apple");
    assert.equal(r.model, "iphone-17e");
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
