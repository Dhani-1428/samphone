import { useEffect, useState } from "react";
import { useLang, type Lang } from "@/contexts/LanguageContext";
import { translateCloudTexts } from "@/lib/samphone-cloud";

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

function parseGooglePayload(data: unknown): string {
  const chunks = Array.isArray(data) && Array.isArray(data[0]) ? data[0] : [];
  return chunks
    .map((row) => (Array.isArray(row) && typeof row[0] === "string" ? row[0] : ""))
    .join("")
    .trim();
}

/** MyMemory allows browser CORS (`*`). The VPS IP is quota-blocked, so call it from the shopper's browser. */
async function translateOneViaMyMemory(text: string, lang: Lang): Promise<string> {
  const pieces = text.length > 450 ? chunkPlainForTranslate(text, 450) : [text];
  const out: string[] = [];
  for (const piece of pieces) {
    try {
      // Autodetect source — catalog mix of EN/PT must not force en|target.
      const url =
        `https://api.mymemory.translated.net/get?q=${encodeURIComponent(piece)}` +
        `&langpair=${encodeURIComponent(`Autodetect|${lang}`)}`;
      const res = await fetch(url);
      if (!res.ok) {
        out.push(piece);
        continue;
      }
      const data = (await res.json()) as { responseData?: { translatedText?: string } };
      const raw = _usableClient(data?.responseData?.translatedText || "");
      out.push(raw && !isBadTranslation(raw) ? raw : piece);
    } catch {
      out.push(piece);
    }
  }
  return out.join(pieces.length > 1 ? " " : "").trim() || text;
}

async function translateOneViaGoogle(text: string, lang: Lang): Promise<string> {
  // Keep each request short — long PDP descriptions used to 400/429 as one URL.
  const pieces = text.length > 850 ? chunkPlainForTranslate(text, 850) : [text];
  const out: string[] = [];
  for (const piece of pieces) {
    try {
      const url = `https://translate.googleapis.com/translate_a/single?client=gtx&sl=auto&tl=${encodeURIComponent(lang)}&dt=t&q=${encodeURIComponent(piece)}`;
      const res = await fetch(url);
      if (!res.ok) {
        out.push(piece);
        continue;
      }
      const joined = parseGooglePayload(await res.json());
      out.push(joined || piece);
    } catch {
      out.push(piece);
    }
  }
  return out.join(pieces.length > 1 ? " " : "").trim() || text;
}

function _usableClient(text: string): string {
  const cleaned = (text || "").trim();
  if (!cleaned) return "";
  if (isBadTranslation(cleaned)) return "";
  return cleaned;
}

async function translateOneInBrowser(text: string, lang: Lang): Promise<string> {
  const viaMemory = await translateOneViaMyMemory(text, lang);
  if (viaMemory && viaMemory !== text && !isIdentityPoison(lang, text, viaMemory) && !isBadTranslation(viaMemory)) {
    return viaMemory;
  }
  const viaGoogle = await translateOneViaGoogle(text, lang);
  if (viaGoogle && viaGoogle !== text && !isIdentityPoison(lang, text, viaGoogle) && !isBadTranslation(viaGoogle)) {
    return viaGoogle;
  }
  return text;
}

async function translateViaBrowser(texts: string[], lang: Lang): Promise<string[]> {
  const out: string[] = [];
  for (const text of texts) {
    out.push(await translateOneInBrowser(text, lang));
  }
  return out;
}

async function translateBatch(texts: string[], lang: Lang): Promise<string[]> {
  // Browser first (shopper IP): VPS Google/MyMemory quotas are exhausted, which left
  // product descriptions stuck in English when we only called /api/translate.
  let translated = texts;
  try {
    translated = await translateViaBrowser(texts, lang);
  } catch {
    translated = texts;
  }

  const needCloud: number[] = [];
  translated.forEach((dst, i) => {
    const src = texts[i];
    if (dst && dst !== src && !isBadTranslation(dst) && !isIdentityPoison(lang, src, dst)) return;
    if (lang === "en" && /^[\x00-\x7F]+$/.test(src)) return;
    needCloud.push(i);
  });
  if (needCloud.length === 0) return translated;

  try {
    const cloudSrc = needCloud.map((i) => texts[i]);
    const cloudDst = await translateCloudTexts(cloudSrc, lang);
    const next = [...translated];
    needCloud.forEach((i, j) => {
      const src = texts[i];
      const dst = cloudDst[j];
      if (dst && dst !== src && !isBadTranslation(dst) && !isIdentityPoison(lang, src, dst)) {
        next[i] = dst;
      }
    });
    return next;
  } catch {
    return translated;
  }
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
          // Do not remember failed identity results for non-English targets.
          if (isIdentityPoison(lang, src, fixed)) {
            memory.delete(cacheKey(lang, src));
            for (const w of waiters) {
              if (w.text === src) w.resolve(src);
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

/** Live catalog titles/descriptions follow the selected site language. */
export function useTranslatedText(text: string | null | undefined): string {
  const { lang } = useLang();
  const raw = (typeof text === "string" ? text : "").trim();
  const [value, setValue] = useState(raw);

  useEffect(() => {
    if (!raw || skipTranslate(raw)) {
      setValue(raw);
      return;
    }
    const key = cacheKey(lang, raw);
    const hit = memory.get(key);
    if (hit && !isBadTranslation(hit) && !isIdentityPoison(lang, raw, hit)) {
      setValue(hit);
      return;
    }
    if (hit && (isBadTranslation(hit) || isIdentityPoison(lang, raw, hit))) memory.delete(key);
    setValue(raw);
    let alive = true;
    void translateLater(raw, lang).then((next) => {
      if (!alive) return;
      if (isIdentityPoison(lang, raw, next)) {
        memory.delete(key);
        setValue(raw);
        return;
      }
      setValue(next);
    });
    return () => {
      alive = false;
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
