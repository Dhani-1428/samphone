/**
 * Display helper for WooCommerce product titles.
 *
 * - Brand / model / technical tokens stay Latin (Apple, iPhone, PRO MAX, USB-C…).
 * - For hi / pa / ur: remaining descriptor words get phonetic script
 *   (COVER → कवर, BLUE → ब्लू) — not meaning translation (नीला).
 * - Other languages: show catalog title unchanged (no glossary mangling).
 */
import type { Lang } from "@/contexts/LanguageContext";
import { maskProtected, unmaskProtected } from "@/lib/i18n-protect";

type ScriptMap = Record<string, string>;

/** Longest phrases first. */
const HI_PHRASES: [RegExp, string][] = [
  [/\bdark\s+brown\b/gi, "डार्क ब्राउन"],
  [/\blight\s+blue\b/gi, "लाइट ब्लू"],
  [/\bdark\s+blue\b/gi, "डार्क ब्लू"],
  [/\bdark\s+green\b/gi, "डार्क ग्रीन"],
  [/\bscreen\s+protector(s)?\b/gi, "स्क्रीन प्रोटेक्टर"],
  [/\bpower\s*banks?\b/gi, "पावर बैंक"],
  [/\bback\s+cover(s)?\b/gi, "बैक कवर"],
  [/\btempered\s+glass\b/gi, "टेम्पर्ड ग्लास"],
  [/\bprivacy\s+glass\b/gi, "प्राइवेसी ग्लास"],
];

const HI_WORDS: ScriptMap = {
  cover: "कवर",
  covers: "कवर्स",
  case: "केस",
  cases: "केसेस",
  design: "डिज़ाइन",
  grey: "ग्रे",
  gray: "ग्रे",
  blue: "ब्लू",
  orange: "ऑरेंज",
  black: "ब्लैक",
  white: "व्हाइट",
  green: "ग्रीन",
  red: "रेड",
  silver: "सिल्वर",
  gold: "गोल्ड",
  pink: "पिंक",
  purple: "पर्पल",
  yellow: "येलो",
  brown: "ब्राउन",
  dark: "डार्क",
  light: "लाइट",
  clear: "क्लियर",
  transparent: "ट्रांसपेरेंट",
  silicone: "सिलिकॉन",
  leather: "लेदर",
  glass: "ग्लास",
  tempered: "टेम्पर्ड",
  privacy: "प्राइवेसी",
  protector: "प्रोटेक्टर",
  protectors: "प्रोटेक्टर्स",
  charger: "चार्जर",
  chargers: "चार्जर्स",
  cable: "केबल",
  cables: "केबल्स",
  battery: "बैटरी",
  batteries: "बैटरीज",
  screen: "स्क्रीन",
  display: "डिस्प्ले",
  original: "ओरिजिनल",
  soft: "सॉफ्ट",
  hard: "हार्ड",
  matte: "मैट",
  glossy: "ग्लॉसी",
  magnetic: "मैग्नेटिक",
  wireless: "वायरलेस",
  holder: "होल्डर",
  adapter: "एडाप्टर",
  pack: "पैक",
  set: "सेट",
  kit: "किट",
  tool: "टूल",
  tools: "टूल्स",
  repair: "रिपेयर",
};

const PA_WORDS: ScriptMap = {
  cover: "ਕਵਰ",
  covers: "ਕਵਰਜ਼",
  case: "ਕੇਸ",
  design: "ਡਿਜ਼ਾਈਨ",
  grey: "ਗ੍ਰੇ",
  gray: "ਗ੍ਰੇ",
  blue: "ਬਲੂ",
  orange: "ਆਰੰਜ",
  black: "ਬਲੈਕ",
  white: "ਵਾਈਟ",
  green: "ਗ੍ਰੀਨ",
  red: "ਰੈੱਡ",
  brown: "ਬ੍ਰਾਊਨ",
  dark: "ਡਾਰਕ",
  light: "ਲਾਈਟ",
  glass: "ਗਲਾਸ",
  charger: "ਚਾਰਜਰ",
  cable: "ਕੇਬਲ",
  battery: "ਬੈਟਰੀ",
  screen: "ਸਕ੍ਰੀਨ",
};

const UR_WORDS: ScriptMap = {
  cover: "کور",
  covers: "کورز",
  case: "کیس",
  design: "ڈیزائن",
  grey: "گرے",
  gray: "گرے",
  blue: "بلو",
  orange: "اورنج",
  black: "بلیک",
  white: "وائٹ",
  green: "گرین",
  red: "ریڈ",
  brown: "براؤن",
  dark: "ڈارک",
  light: "لائٹ",
  glass: "گلاس",
  charger: "چارجر",
  cable: "کیبل",
  battery: "بیٹری",
  screen: "اسکرین",
};

function applyWordMap(text: string, map: ScriptMap): string {
  return text.replace(/\b([A-Za-z][A-Za-z0-9+'’-]*)\b/g, (word) => {
    const key = word.toLowerCase();
    const hit = map[key];
    if (!hit) return word;
    // Keep ALL-CAPS look for short tokens when source was uppercase
    if (word === word.toUpperCase() && word.length <= 12) return hit;
    return hit;
  });
}

/** Phonetic script for catalog titles in Indic languages; Latin catalog for others. */
export function displayCatalogTitle(title: string, lang: Lang): string {
  const raw = (title || "").trim();
  if (!raw || lang === "en" || lang === "pt" || lang === "es" || lang === "fr" || lang === "nl") {
    return raw;
  }

  const { masked, tokens } = maskProtected(raw);
  let out = masked;

  if (lang === "hi") {
    for (const [re, repl] of HI_PHRASES) out = out.replace(re, repl);
    out = applyWordMap(out, HI_WORDS);
  } else if (lang === "pa") {
    out = applyWordMap(out, PA_WORDS);
  } else if (lang === "ur") {
    out = applyWordMap(out, UR_WORDS);
  }

  return unmaskProtected(out, tokens);
}
