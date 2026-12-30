import { useEffect, useState } from "react";
import { useLang, type Lang } from "@/contexts/LanguageContext";
import { applyCatalogGlossary } from "@/lib/catalog-glossary";
import {
  isCatalogProductTitle,
  isProtectedIdentity,
  maskProtected,
  unmaskProtected,
} from "@/lib/i18n-protect";
import { translateCloudTexts } from "@/lib/samphone-cloud";
import { toPortugalPortuguese } from "@/lib/portugal-pt";

const memory = new Map<string, string>();

type Waiter = {
  text: string;
  lang: Lang;
  resolve: (v: string) => void;
};

let queue: Waiter[] = [];
let timer: ReturnType<typeof setTimeout> | null = null;

function cacheKey(lang: Lang, text: string) {
  return `${lang}\0${text}`;
}

async function translateViaGoogle(texts: string[], lang: Lang): Promise<string[]> {
  const out: string[] = [];
  for (const text of texts) {
    // Never machine-translate catalog titles / brand-only strings (Apple ≠ सेब).
    if (isProtectedIdentity(text) || isCatalogProductTitle(text)) {
      out.push(text);
      continue;
    }
    const { masked, tokens } = maskProtected(text);
    try {
      const target = lang === "pt" ? "pt-PT" : lang;
      const url = `https://translate.googleapis.com/translate_a/single?client=gtx&sl=auto&tl=${encodeURIComponent(target)}&dt=t&q=${encodeURIComponent(masked)}`;
      const res = await fetch(url);
      if (!res.ok) {
        out.push(text);
        continue;
      }
      const data: unknown = await res.json();
      const chunks = Array.isArray(data) && Array.isArray(data[0]) ? data[0] : [];
      const joined = chunks
        .map((row) => (Array.isArray(row) && typeof row[0] === "string" ? row[0] : ""))
        .join("");
      const restored = unmaskProtected(joined.trim() ? joined : masked, tokens);
      const next = restored.trim() ? restored : text;
      out.push(lang === "pt" ? toPortugalPortuguese(next) : next);
    } catch {
      out.push(text);
    }
  }
  return out;
}

async function translateBatch(texts: string[], lang: Lang): Promise<string[]> {
  let translated: string[] = texts;
  try {
    translated = await translateCloudTexts(texts, lang);
    if (lang === "pt") translated = translated.map((dst) => toPortugalPortuguese(dst));
  } catch {
    translated = texts;
  }
  const needFallback: number[] = [];
  translated.forEach((dst, i) => {
    const src = texts[i];
    if (dst && dst !== src) return;
    // English catalog lines are already the target. Do not send them through a second translator.
    if (lang === "en" && /^[\x00-\x7F]+$/.test(src)) return;
    if (lang !== "pt") {
      needFallback.push(i);
      return;
    }
    if (/^[\x00-\x7F]+$/.test(src) && /[A-Za-z]{4,}/.test(src)) needFallback.push(i);
  });
  if (needFallback.length === 0) {
    return lang === "pt" ? translated.map((dst) => toPortugalPortuguese(dst)) : translated;
  }
  const fallbackSrc = needFallback.map((i) => texts[i]);
  const fallbackDst = await translateViaGoogle(fallbackSrc, lang);
  const next = [...translated];
  needFallback.forEach((i, j) => {
    const src = texts[i];
    const dst = fallbackDst[j];
    if (dst && dst !== src) next[i] = dst;
    else {
      const glossed = applyCatalogGlossary(src, lang);
      if (glossed !== src) next[i] = glossed;
    }
  });
  // Glossary for rows that never entered the Google fallback (e.g. cloud returned identity).
  next.forEach((dst, i) => {
    const src = texts[i];
    if (dst && dst !== src) return;
    if (lang === "en") return;
    const glossed = applyCatalogGlossary(src, lang);
    if (glossed !== src) next[i] = glossed;
  });
  return lang === "pt" ? next.map((dst) => toPortugalPortuguese(dst)) : next;
}

function flush() {
  timer = null;
  const batch = queue;
  queue = [];
  const byLang = new Map<Lang, Waiter[]>();
  for (const w of batch) {
    const list = byLang.get(w.lang) ?? [];
    list.push(w);
    byLang.set(w.lang, list);
  }
  for (const [lang, waiters] of byLang) {
    const unique: string[] = [];
    const seen = new Set<string>();
    for (const w of waiters) {
      if (seen.has(w.text)) continue;
      seen.add(w.text);
      unique.push(w.text);
    }
    void (async () => {
      const done = new Set<string>();
      const finish = (src: string, dst: string) => {
        if (done.has(src)) return;
        done.add(src);
        memory.set(cacheKey(lang, src), dst);
        for (const w of waiters) {
          if (w.text === src) w.resolve(dst);
        }
      };
      for (let i = 0; i < unique.length; i += 30) {
        const slice = unique.slice(i, i + 30);
        const clipped = slice.map((s) => s.slice(0, 4000));
        let got: string[];
        try {
          got = await translateBatch(clipped, lang);
        } catch {
          got = clipped;
        }
        slice.forEach((src, j) => {
          const raw = got[j] && !isBadTranslation(got[j]) ? got[j] : src;
          const fixed = repairSimTray(src, raw);
          // Do not remember failed / glossary-weak results for non-English targets.
          if (isWeakTranslation(lang, src, fixed)) {
            memory.delete(cacheKey(lang, src));
            const glossed = applyCatalogGlossary(src, lang);
            const final = glossed !== src ? glossed : src;
            for (const w of waiters) {
              if (w.text === src) w.resolve(final);
            }
            return;
          }
          finish(src, fixed);
        });
      }
    })();
  }
}

function translateLater(text: string, lang: Lang): Promise<string> {
  const key = cacheKey(lang, text);
  const hit = memory.get(key);
  if (hit) return Promise.resolve(hit);
  return new Promise((resolve) => {
    queue.push({ text, lang, resolve });
    if (timer) clearTimeout(timer);
    timer = setTimeout(flush, 50);
  });
}

function isBadTranslation(text: string): boolean {
  const upper = text.toUpperCase();
  return (
    upper.includes("PLEASE SELECT TWO DISTINCT") ||
    upper.includes("MYMEMORY WARNING") ||
    upper.includes("QUERY LENGTH LIMIT") ||
    upper.includes("INVALID LANGUAGE PAIR") ||
    /NO .+ MATCH THIS CRITERIA/.test(upper) ||
    /NO .+ FOUND/.test(upper) ||
    upper.includes("QUOTA EXCEEDED")
  );
}

/** MyMemory pt→en misreads Portuguese SIM ("yes") as YES Tray. */
function repairSimTray(source: string, translated: string): string {
  if (!/\bSIM\s+Tray\b/i.test(source) || !/\bYES\s+Tray\b/i.test(translated)) {
    return translated;
  }
  return translated.replace(/\bYES\s+Tray\b/gi, "SIM Tray");
}

function skipTranslate(text: string): boolean {
  const t = text.trim();
  if (!t) return true;
  if (t.length < 2) return true;
  if (/^[\d\s.,+\-€$£#/]+$/.test(t)) return true;
  // Brand-only / catalog product titles: never cloud or Google MT.
  if (isProtectedIdentity(t) || isCatalogProductTitle(t)) return true;
  return false;
}

function looksLatinAscii(text: string): boolean {
  const t = text.trim();
  if (t.length < 3) return false;
  if (!/^[\x00-\x7F]+$/.test(t)) return false;
  return /[A-Za-z]{3,}/.test(t);
}

/** Failed translators used to cache English==English for pt/fr forever. */
function isIdentityPoison(lang: Lang, source: string, translated: string): boolean {
  if (lang === "en") return false;
  if ((source || "").trim() !== (translated || "").trim()) return false;
  return looksLatinAscii(source);
}

/** Glossary-only swaps that leave most English tokens intact are not durable. */
function mostlyStillEnglish(source: string, translated: string): boolean {
  const srcWords = (source || "").toLowerCase().match(/[a-z]{3,}/g) || [];
  if (srcWords.length < 6) return false;
  const dst = (translated || "").toLowerCase();
  const same = srcWords.filter((w) => dst.includes(w)).length;
  return same / Math.max(srcWords.length, 1) >= 0.55;
}

function isWeakTranslation(lang: Lang, source: string, translated: string): boolean {
  if (lang === "en") return false;
  if (isIdentityPoison(lang, source, translated)) return true;
  if (isBadTranslation(translated)) return true;
  return mostlyStillEnglish(source, translated);
}

function immediateDisplay(raw: string, lang: Lang): string {
  if (!raw || lang === "en") return raw;
  // Product / brand titles stay exactly as stored in catalog data.
  if (isProtectedIdentity(raw) || isCatalogProductTitle(raw)) return raw;
  if (skipTranslate(raw)) return raw;
  const glossed = applyCatalogGlossary(raw, lang);
  return glossed !== raw ? glossed : raw;
}

/** Live catalog titles/descriptions follow the selected site language. */
export function useTranslatedText(text: string | null | undefined): string {
  const { lang } = useLang();
  const raw = (typeof text === "string" ? text : "").trim();
  const [value, setValue] = useState(() => immediateDisplay(raw, lang));

  useEffect(() => {
    if (!raw || skipTranslate(raw)) {
      setValue(raw);
      return;
    }
    const key = cacheKey(lang, raw);
    const hit = memory.get(key);
    if (hit && !isWeakTranslation(lang, raw, hit)) {
      setValue(hit);
      return;
    }
    if (hit && isWeakTranslation(lang, raw, hit)) memory.delete(key);
    setValue(immediateDisplay(raw, lang));
    let alive = true;
    let retryTimer: ReturnType<typeof setTimeout> | null = null;
    const apply = (next: string) => {
      if (!alive) return;
      if (isWeakTranslation(lang, raw, next)) {
        memory.delete(key);
        const glossed = immediateDisplay(raw, lang);
        setValue(glossed);
        // Cloud may have been rate-limited; retry once after related-product bursts settle.
        if (!retryTimer) {
          retryTimer = setTimeout(() => {
            void translateLater(raw, lang).then((again) => {
              if (!alive) return;
              if (!isWeakTranslation(lang, raw, again)) {
                memory.set(key, again);
                setValue(again);
              }
            });
          }, 1600);
        }
        return;
      }
      setValue(next);
    };
    void translateLater(raw, lang).then(apply);
    return () => {
      alive = false;
      if (retryTimer) clearTimeout(retryTimer);
    };
  }, [raw, lang]);

  return value;
}

function htmlToPlain(html: string): string {
  return html
    .replace(/<br\s*\/?>/gi, " ")
    .replace(/<\/p>/gi, " ")
    .replace(/<[^>]+>/g, " ")
    .replace(/&nbsp;/gi, " ")
    .replace(/&amp;/gi, "&")
    .replace(/&lt;/gi, "<")
    .replace(/&gt;/gi, ">")
    .replace(/&quot;/gi, '"')
    .replace(/\s+/g, " ")
    .trim();
}

function escapeHtml(s: string): string {
  return s
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

/** Split long catalog HTML into shorter chunks so translators do not bail. */
function chunkPlainForTranslate(plain: string, maxLen = 900): string[] {
  const parts = plain
    .split(/(?<=[.!?])\s+|\n+/)
    .map((p) => p.trim())
    .filter(Boolean);
  if (parts.length === 0) return plain ? [plain] : [];
  const chunks: string[] = [];
  let buf = "";
  for (const part of parts) {
    if (!buf) {
      buf = part;
      continue;
    }
    if (buf.length + 1 + part.length <= maxLen) {
      buf = `${buf} ${part}`;
    } else {
      chunks.push(buf);
      buf = part;
    }
  }
  if (buf) chunks.push(buf);
  return chunks;
}

/** Catalog HTML descriptions follow the selected site language. */
export function useTranslatedHtml(html: string | null | undefined): string | null | undefined {
  const { lang } = useLang();
  const source = html ?? "";
  const plain = htmlToPlain(source);
  const translated = useTranslatedText(plain || null);
  const [chunked, setChunked] = useState<string | null>(null);

  useEffect(() => {
    setChunked(null);
    if (!plain || lang === "en") return;
    if (translated && translated !== plain && !isIdentityPoison(lang, plain, translated)) return;
    const chunks = chunkPlainForTranslate(plain);
    if (chunks.length <= 1) return;
    let alive = true;
    void (async () => {
      const out: string[] = [];
      for (const chunk of chunks) {
        const next = await translateLater(chunk, lang);
        out.push(next && !isIdentityPoison(lang, chunk, next) ? next : chunk);
      }
      if (!alive) return;
      const joined = out.join(" ").trim();
      if (joined && joined !== plain) setChunked(joined);
    })();
    return () => {
      alive = false;
    };
  }, [plain, lang, translated]);

  if (!html) return html;
  if (!plain) return html;
  const finalText =
    chunked && chunked !== plain
      ? chunked
      : translated && translated !== plain
        ? translated
        : null;
  if (!finalText) return html;
  return finalText
    .split(/\n+/)
    .map((p) => p.trim())
    .filter(Boolean)
    .map((p) => `<p>${escapeHtml(p)}</p>`)
    .join("");
}
