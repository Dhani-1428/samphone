#!/usr/bin/env node
/**
 * Vite merges `public/` into `dist/public`. Hashed JS/CSS left in `public/` from a
 * previous sync cause stale chunk accumulation. Strip build outputs; keep media.
 */
import { existsSync, readdirSync, unlinkSync, statSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const appRoot = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const publicDir = resolve(appRoot, "public");

function stripBuildFiles(dir) {
  if (!existsSync(dir)) return 0;
  let n = 0;
  for (const name of readdirSync(dir)) {
    const p = join(dir, name);
    if (statSync(p).isDirectory()) {
      n += stripBuildFiles(p);
      continue;
    }
    if (/\.(js|css|map)$/i.test(name) || name === "index.html") {
      unlinkSync(p);
      n += 1;
    }
  }
  return n;
}

const removed = stripBuildFiles(publicDir);
console.log(`[clean-public-build-artifacts] removed ${removed} build file(s) from public/`);
