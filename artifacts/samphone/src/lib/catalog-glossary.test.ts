import { describe, expect, it } from "vitest";
import { applyCatalogGlossary } from "./catalog-glossary";

describe("applyCatalogGlossary", () => {
  it("keeps iPhone 17 Air model token in Portuguese product titles", () => {
    const src = "IPHONE 17 AIR TOUCH+DISPLAY SERVICE PACK";
    expect(applyCatalogGlossary(src, "pt")).toContain("AIR");
    expect(applyCatalogGlossary(src, "pt")).not.toMatch(/\bar\b/i);
  });

  it("still translates air outlet via phrase map", () => {
    expect(applyCatalogGlossary("Car air outlet holder", "pt").toLowerCase()).toContain("saída de ar");
  });

  it("still translates common part words", () => {
    expect(applyCatalogGlossary("IPHONE 17 AIR BATTERY 4422MAH", "pt")).toMatch(/bateria/i);
  });
});
