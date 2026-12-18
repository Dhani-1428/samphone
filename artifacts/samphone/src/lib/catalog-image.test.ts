import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { preferOriginalUpload, preferSizedUpload } from "./catalog-image-url.ts";

const UPLOAD =
  "https://www.samphone.pt/wp-content/uploads/2025/01/iphone-17-pro-max-black.jpg";
const SIZED =
  "https://www.samphone.pt/wp-content/uploads/2025/01/iphone-17-pro-max-black-300x300.jpg";

describe("preferOriginalUpload", () => {
  it("strips WordPress dimension suffixes", () => {
    assert.equal(preferOriginalUpload(SIZED), UPLOAD);
  });
});

describe("preferSizedUpload", () => {
  it("rewrites uploads to card size without dropping query strings", () => {
    const withQ = `${UPLOAD}?v=1`;
    assert.equal(
      preferSizedUpload(withQ, "card"),
      "https://www.samphone.pt/wp-content/uploads/2025/01/iphone-17-pro-max-black-300x300.jpg?v=1",
    );
  });

  it("leaves banners and data URLs alone", () => {
    assert.equal(preferSizedUpload("/banners/hero.webp", "card"), "/banners/hero.webp");
    assert.equal(preferSizedUpload("data:image/png;base64,xx", "card"), "data:image/png;base64,xx");
  });

  it("uses thumb / detail dimensions", () => {
    assert.match(preferSizedUpload(UPLOAD, "thumb"), /-150x150\.jpg$/);
    assert.match(preferSizedUpload(UPLOAD, "detail"), /-768x768\.jpg$/);
  });

  it("keeps original when size=original", () => {
    assert.equal(preferSizedUpload(SIZED, "original"), UPLOAD);
  });
});
