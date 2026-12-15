/**
 * Offline word/phrase map for catalog titles when Google/MyMemory are rate-limited.
 * Brand/model tokens stay as-is; common part/accessory words flip to the site language.
 */
import type { Lang } from "@/contexts/LanguageContext";

type Gloss = Partial<Record<Exclude<Lang, "en">, string>>;

/** Longer phrases first — applied before single tokens. */
const PHRASES: { re: RegExp; map: Gloss }[] = [
  { re: /\btouch\s*\+\s*lcd\b/gi, map: { pt: "Touch + LCD", es: "Touch + LCD", fr: "Touch + LCD", nl: "Touch + LCD", hi: "टच + LCD", pa: "ਟੱਚ + LCD", ur: "ٹچ + LCD" } },
  { re: /\bscreen\s+protector(s)?\b/gi, map: { pt: "película de ecrã", es: "protector de pantalla", fr: "protection d'écran", nl: "screenprotector", hi: "स्क्रीन प्रोटेक्टर", pa: "ਸਕ੍ਰੀਨ ਪ੍ਰੋਟੈਕਟਰ", ur: "اسکرین پروٹیکٹر" } },
  { re: /\bpower\s*banks?\b/gi, map: { pt: "power bank", es: "power bank", fr: "batterie externe", nl: "powerbank", hi: "पावर बैंक", pa: "ਪਾਵਰ ਬੈਂਕ", ur: "پاور بینک" } },
  { re: /\bback\s+cover(s)?\b/gi, map: { pt: "tampa traseira", es: "tapa trasera", fr: "coque arrière", nl: "achterkant", hi: "बैक कवर", pa: "ਬੈਕ ਕਵਰ", ur: "بیک کور" } },
  { re: /\bcharging\s+port(s)?\b/gi, map: { pt: "conector de carga", es: "puerto de carga", fr: "port de charge", nl: "oplaadpoort", hi: "चार्जिंग पोर्ट", pa: "ਚਾਰਜਿੰਗ ਪੋਰਟ", ur: "چارجنگ پورٹ" } },
  { re: /\bflex\s+cable(s)?\b/gi, map: { pt: "cabo flex", es: "cable flex", fr: "nappe flex", nl: "flexkabel", hi: "फ्लेक्स केबल", pa: "ਫਲੈਕਸ ਕੇਬਲ", ur: "فلیکس کیبل" } },
  { re: /\bwith\s+frame\b/gi, map: { pt: "com frame", es: "con marco", fr: "avec châssis", nl: "met frame", hi: "फ्रेम के साथ", pa: "ਫਰੇਮ ਨਾਲ", ur: "فریم کے ساتھ" } },
  { re: /\bsim\s+tray(s)?\b/gi, map: { pt: "tabuleiro SIM", es: "bandeja SIM", fr: "tiroir SIM", nl: "SIM-houder", hi: "SIM ट्रे", pa: "SIM ਟਰੇ", ur: "SIM ٹرے" } },
  { re: /\bmemory\s+cards?\b/gi, map: { pt: "cartão de memória", es: "tarjeta de memoria", fr: "carte mémoire", nl: "geheugenkaart", hi: "मेमोरी कार्ड", pa: "ਮੈਮੋਰੀ ਕਾਰਡ", ur: "میموری کارڈ" } },
];

const WORDS: { re: RegExp; map: Gloss }[] = [
  { re: /\bbatter(?:y|ies)\b/gi, map: { pt: "bateria", es: "batería", fr: "batterie", nl: "batterij", hi: "बैटरी", pa: "ਬੈਟਰੀ", ur: "بیٹری" } },
  { re: /\bscreens?\b/gi, map: { pt: "ecrã", es: "pantalla", fr: "écran", nl: "scherm", hi: "स्क्रीन", pa: "ਸਕ੍ਰੀਨ", ur: "اسکرین" } },
  { re: /\bdisplays?\b/gi, map: { pt: "display", es: "pantalla", fr: "afficheur", nl: "display", hi: "डिस्प्ले", pa: "ਡਿਸਪਲੇ", ur: "ڈسپلے" } },
  { re: /\bchargers?\b/gi, map: { pt: "carregador", es: "cargador", fr: "chargeur", nl: "oplader", hi: "चार्जर", pa: "ਚਾਰਜਰ", ur: "چارجر" } },
  { re: /\bcables?\b/gi, map: { pt: "cabo", es: "cable", fr: "câble", nl: "kabel", hi: "केबल", pa: "ਕੇਬਲ", ur: "کیبل" } },
  { re: /\bcases?\b/gi, map: { pt: "capa", es: "funda", fr: "coque", nl: "hoesje", hi: "केस", pa: "ਕੇਸ", ur: "کیس" } },
  { re: /\bcovers?\b/gi, map: { pt: "capa", es: "funda", fr: "coque", nl: "hoes", hi: "कवर", pa: "ਕਵਰ", ur: "کور" } },
  { re: /\bearphones?\b/gi, map: { pt: "auscultadores", es: "auriculares", fr: "écouteurs", nl: "oordopjes", hi: "ईयरफ़ोन", pa: "ਈਅਰਫੋਨ", ur: "ایئرفون" } },
  { re: /\bheadphones?\b/gi, map: { pt: "auscultadores", es: "auriculares", fr: "casque", nl: "koptelefoon", hi: "हेडफ़ोन", pa: "ਹੈਡਫੋਨ", ur: "ہیڈفون" } },
  { re: /\bspeakers?\b/gi, map: { pt: "altifalante", es: "altavoz", fr: "haut-parleur", nl: "luidspreker", hi: "स्पीकर", pa: "ਸਪੀਕਰ", ur: "سپیکر" } },
  { re: /\bcameras?\b/gi, map: { pt: "câmara", es: "cámara", fr: "appareil photo", nl: "camera", hi: "कैमरा", pa: "ਕੈਮਰਾ", ur: "کیمرہ" } },
  { re: /\blenses?\b/gi, map: { pt: "lente", es: "lente", fr: "lentille", nl: "lens", hi: "लेंस", pa: "ਲੈਂਸ", ur: "لینس" } },
  { re: /\bhousings?\b/gi, map: { pt: "chassis", es: "carcasa", fr: "châssis", nl: "behuizing", hi: "हाउसिंग", pa: "ਹਾਊਸਿੰਗ", ur: "ہاؤسنگ" } },
  { re: /\bframes?\b/gi, map: { pt: "frame", es: "marco", fr: "châssis", nl: "frame", hi: "फ्रेम", pa: "ਫਰੇਮ", ur: "فریم" } },
  { re: /\badapters?\b/gi, map: { pt: "adaptador", es: "adaptador", fr: "adaptateur", nl: "adapter", hi: "एडाप्टर", pa: "ਐਡਾਪਟਰ", ur: "اڈاپٹر" } },
  { re: /\bwhite\b/gi, map: { pt: "branco", es: "blanco", fr: "blanc", nl: "wit", hi: "सफेद", pa: "ਚਿੱਟਾ", ur: "سفید" } },
  { re: /\bblack\b/gi, map: { pt: "preto", es: "negro", fr: "noir", nl: "zwart", hi: "काला", pa: "ਕਾਲਾ", ur: "سیاہ" } },
  { re: /\bblue\b/gi, map: { pt: "azul", es: "azul", fr: "bleu", nl: "blauw", hi: "नीला", pa: "ਨੀਲਾ", ur: "نیلا" } },
  { re: /\bsilver\b/gi, map: { pt: "prata", es: "plata", fr: "argent", nl: "zilver", hi: "सिल्वर", pa: "ਸਿਲਵਰ", ur: "سلور" } },
  { re: /\bgold\b/gi, map: { pt: "dourado", es: "dorado", fr: "or", nl: "goud", hi: "गोल्ड", pa: "ਗੋਲਡ", ur: "گولڈ" } },
  { re: /\bgreen\b/gi, map: { pt: "verde", es: "verde", fr: "vert", nl: "groen", hi: "हरा", pa: "ਹਰਾ", ur: "سبز" } },
  { re: /\bred\b/gi, map: { pt: "vermelho", es: "rojo", fr: "rouge", nl: "rood", hi: "लाल", pa: "ਲਾਲ", ur: "سرخ" } },
  { re: /\boriginal\b/gi, map: { pt: "original", es: "original", fr: "d'origine", nl: "origineel", hi: "मूल", pa: "ਅਸਲ", ur: "اصل" } },
  { re: /\brepair\b/gi, map: { pt: "reparação", es: "reparación", fr: "réparation", nl: "reparatie", hi: "मरम्मत", pa: "ਮੁਰੰਮਤ", ur: "مرمت" } },
  { re: /\btools?\b/gi, map: { pt: "ferramenta", es: "herramienta", fr: "outil", nl: "gereedschap", hi: "उपकरण", pa: "ਟੂਲ", ur: "اوزار" } },
];

export function applyCatalogGlossary(text: string, lang: Lang): string {
  if (!text || lang === "en") return text;
  let out = text;
  for (const { re, map } of PHRASES) {
    const repl = map[lang];
    if (!repl) continue;
    out = out.replace(re, repl);
  }
  for (const { re, map } of WORDS) {
    const repl = map[lang];
    if (!repl) continue;
    out = out.replace(re, repl);
  }
  return out;
}
