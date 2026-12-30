import assert from "node:assert/strict";
import { describe, it } from "node:test";
import {
  computeOrderStats,
  defaultAccountData,
  loadAccountData,
  profileCompletionPercent,
} from "./account-store.ts";
import { isChunkLoadError, redactErrorText } from "./safe-error.ts";

describe("account data hardening", () => {
  it("returns defaults when storage is empty", () => {
    const data = defaultAccountData();
    assert.equal(data.paymentMethods.length, 0);
    assert.ok(data.address);
    assert.equal(data.address.country, "Portugal");
  });

  it("tolerates corrupt localStorage JSON via loadAccountData", () => {
    const email = "qa-corrupt@example.com";
    const key = `samphone-account:${email}`;
    globalThis.localStorage = {
      getItem: (k: string) => (k === key ? "{not-json" : null),
      setItem: () => {},
      removeItem: () => {},
      clear: () => {},
      key: () => null,
      length: 0,
    } as Storage;
    const data = loadAccountData(email);
    assert.equal(Array.isArray(data.paymentMethods), true);
    assert.equal(data.address.street, "");
  });

  it("tolerates partial objects missing arrays", () => {
    const email = "qa-partial@example.com";
    const key = `samphone-account:${email}`;
    globalThis.localStorage = {
      getItem: (k: string) =>
        k === key
          ? JSON.stringify({
              fullName: "QA",
              address: { street: "Rua 1", country: "Portugal" },
              paymentMethods: null,
              restockAlerts: "bad",
            })
          : null,
      setItem: () => {},
      removeItem: () => {},
      clear: () => {},
      key: () => null,
      length: 0,
    } as Storage;
    const data = loadAccountData(email);
    assert.deepEqual(data.paymentMethods, []);
    assert.deepEqual(data.restockAlerts, []);
    assert.equal(data.fullName, "QA");
    assert.equal(data.address.street, "Rua 1");
    assert.ok(profileCompletionPercent(data) >= 25);
  });

  it("computeOrderStats handles empty and malformed orders", () => {
    assert.deepEqual(computeOrderStats([]), { turnover: 0, orderCount: 0, qtyPurchased: 0 });
    const stats = computeOrderStats([
      { id: "1", createdAt: "", status: "processing", lines: null as unknown as [], stepIndex: 0 },
      {
        id: "2",
        createdAt: new Date().toISOString(),
        status: "delivered",
        lines: [{ cartKey: "a", name: "x", qty: 2 }],
        stepIndex: 3,
        totalEur: 12.5,
      },
    ]);
    assert.equal(stats.orderCount, 2);
    assert.equal(stats.turnover, 12.5);
    assert.equal(stats.qtyPurchased, 2);
  });
});

describe("safe error diagnostics", () => {
  it("redacts email and jwt from messages", () => {
    const out = redactErrorText(
      "Error for user@samphone.eu Bearer abc.def.ghi eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.aaa.bbb",
    );
    assert.equal(out.includes("user@"), false);
    assert.equal(out.includes("Bearer [redacted]") || out.includes("[jwt]"), true);
  });

  it("detects chunk load errors only", () => {
    assert.equal(isChunkLoadError("Loading chunk 5 failed"), true);
    assert.equal(isChunkLoadError("TypeError: Cannot read properties of undefined"), false);
  });
});
