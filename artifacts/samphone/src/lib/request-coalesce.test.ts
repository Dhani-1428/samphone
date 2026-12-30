import assert from "node:assert/strict";
import test from "node:test";
import { createRequestCoalescer } from "./request-coalesce.ts";

test("identical in-flight reads share one loader call", async () => {
  const coalescer = createRequestCoalescer<number>(5_000);
  let calls = 0;
  const load = () =>
    new Promise<number>((resolve) => {
      calls += 1;
      setTimeout(() => resolve(7), 20);
    });
  const [a, b, c] = await Promise.all([
    coalescer.run("products:0", load),
    coalescer.run("products:0", load),
    coalescer.run("products:0", load),
  ]);
  assert.equal(calls, 1);
  assert.deepEqual([a, b, c], [7, 7, 7]);
});

test("fresh read bypasses the short TTL cache", async () => {
  const coalescer = createRequestCoalescer<number>(5_000);
  let calls = 0;
  const load = async () => {
    calls += 1;
    return calls;
  };
  assert.equal(await coalescer.run("featured", load), 1);
  assert.equal(await coalescer.run("featured", load), 1);
  assert.equal(await coalescer.run("featured", load, { fresh: true }), 2);
});
