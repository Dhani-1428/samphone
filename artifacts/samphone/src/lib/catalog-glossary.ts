/**
 * Offline word/phrase map for UI/category accessory wording when MT is rate-limited.
 * Brand/model tokens stay as-is (see i18n-protect). Product titles themselves are not
 * run through this path for display — cards/PDP keep WooCommerce names unchanged.
 */
import type { Lang } from "@/contexts/LanguageContext";
import { maskProtected, unmaskProtected } from "@/lib/i18n-protect";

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
  { re: /\bcar\s+chargers?\b/gi, map: { pt: "carregador de carro", es: "cargador de coche", fr: "chargeur voiture", nl: "autolader", hi: "कार चार्जर", pa: "ਕਾਰ ਚਾਰਜਰ", ur: "کار چارجر" } },
  { re: /\bcar\s+holders?\b/gi, map: { pt: "suporte de carro", es: "soporte de coche", fr: "support voiture", nl: "autohouder", hi: "कार होल्डर", pa: "ਕਾਰ ਹੋਲਡਰ", ur: "کار ہولڈر" } },
  { re: /\bair\s+outlet\b/gi, map: { pt: "saída de ar", es: "salida de aire", fr: "grille d'aération", nl: "luchtrooster", hi: "एयर आउटलेट", pa: "ਏਅਰ ਆਊਟਲੈਟ", ur: "ایئر آؤٹ لیٹ" } },
  { re: /\bwireless\s+fast\s+charging\b/gi, map: { pt: "carregamento sem fios rápido", es: "carga inalámbrica rápida", fr: "charge sans fil rapide", nl: "snelle draadloze oplading", hi: "वायरलेस फास्ट चार्जिंग", pa: "ਵਾਇਰਲੈੱਸ ਫਾਸਟ ਚਾਰਜਿੰਗ", ur: "وائرلیس فاسٹ چارجنگ" } },
  { re: /\bdual\s+port\b/gi, map: { pt: "porta dupla", es: "puerto dual", fr: "double port", nl: "dubbele poort", hi: "डुअल पोर्ट", pa: "ਡੁਅਲ ਪੋਰਟ", ur: "ڈوئل پورٹ" } },
  { re: /\bcenter\s+console\b/gi, map: { pt: "consola central", es: "consola central", fr: "console centrale", nl: "middenconsole", hi: "सेंटर कंसोल", pa: "ਸੈਂਟਰ ਕੰਸੋਲ", ur: "سینٹر کنسول" } },
];

const WORDS: { re: RegExp; map: Gloss }[] = [
  { re: /\bbatter(?:y|ies)\b/gi, map: { pt: "bateria", es: "batería", fr: "batterie", nl: "batterij", hi: "बैटरी", pa: "ਬੈਟਰੀ", ur: "بیٹری" } },
  { re: /\bscreens?\b/gi, map: { pt: "ecrã", es: "pantalla", fr: "écran", nl: "scherm", hi: "स्क्रीन", pa: "ਸਕ੍ਰੀਨ", ur: "اسکرین" } },
  { re: /\bdisplays?\b/gi, map: { pt: "display", es: "pantalla", fr: "afficheur", nl: "display", hi: "डिस्प्ले", pa: "ਡਿਸਪਲੇ", ur: "ڈسپلے" } },
  { re: /\bchargers?\b/gi, map: { pt: "carregador", es: "cargador", fr: "chargeur", nl: "oplader", hi: "चार्जर", pa: "ਚਾਰਜਰ", ur: "چارجر" } },
  { re: /\bcharging\b/gi, map: { pt: "carregamento", es: "carga", fr: "charge", nl: "opladen", hi: "चार्जिंग", pa: "ਚਾਰਜਿੰਗ", ur: "چارجنگ" } },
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
  { re: /\bholders?\b/gi, map: { pt: "suporte", es: "soporte", fr: "support", nl: "houder", hi: "होल्डर", pa: "ਹੋਲਡਰ", ur: "ہولڈر" } },
  { re: /\bmounts?\b/gi, map: { pt: "suporte", es: "soporte", fr: "support", nl: "beugel", hi: "माउंट", pa: "ਮਾਊਂਟ", ur: "ماؤنٹ" } },
  { re: /\bmagnetic\b/gi, map: { pt: "magnético", es: "magnético", fr: "magnétique", nl: "magnetisch", hi: "मैग्नेटिक", pa: "ਮੈਗਨੈਟਿਕ", ur: "میگنیٹک" } },
  { re: /\bbrilliant\b/gi, map: { pt: "brilliant", es: "brilliant", fr: "brilliant", nl: "brilliant", hi: "ब्रिलियंट", pa: "ਬ੍ਰਿਲੀਅੰਟ", ur: "بریلینٹ" } },
  { re: /\bwireless\b/gi, map: { pt: "sem fios", es: "inalámbrico", fr: "sans fil", nl: "draadloos", hi: "वायरलेस", pa: "ਵਾਇਰਲੈੱਸ", ur: "وائرلیس" } },
  { re: /\bfast\b/gi, map: { pt: "rápido", es: "rápido", fr: "rapide", nl: "snel", hi: "फास्ट", pa: "ਫਾਸਟ", ur: "فاسٹ" } },
  { re: /\boutlet\b/gi, map: { pt: "saída", es: "salida", fr: "sortie", nl: "uitlaat", hi: "आउटलेट", pa: "ਆਊਟਲੈਟ", ur: "آؤٹ لیٹ" } },
  // Do NOT map bare "air" → "ar"/"aire"/"lucht". That destroys model names
  // (iPhone 17 Air → "iPhone 17 ar"). "air outlet" is covered in PHRASES.
  { re: /\bcar\b/gi, map: { pt: "carro", es: "coche", fr: "voiture", nl: "auto", hi: "कार", pa: "ਕਾਰ", ur: "کار" } },
  { re: /\busb\b/gi, map: { pt: "USB", es: "USB", fr: "USB", nl: "USB", hi: "USB", pa: "USB", ur: "USB" } },
  { re: /\bdesk\b/gi, map: { pt: "secretária", es: "escritorio", fr: "bureau", nl: "bureau", hi: "डेस्क", pa: "ਡੈਸਕ", ur: "ڈیسک" } },
  { re: /\btravel\b/gi, map: { pt: "viagem", es: "viaje", fr: "voyage", nl: "reis", hi: "यात्रा", pa: "ਯਾਤਰਾ", ur: "سفر" } },
  { re: /\bmetal\b/gi, map: { pt: "metal", es: "metal", fr: "métal", nl: "metaal", hi: "मेटल", pa: "ਮੈਟਲ", ur: "میٹل" } },
  { re: /\bring\b/gi, map: { pt: "anel", es: "anillo", fr: "anneau", nl: "ring", hi: "रिंग", pa: "ਰਿੰਗ", ur: "رنگ" } },
  { re: /\bset\b/gi, map: { pt: "conjunto", es: "set", fr: "kit", nl: "set", hi: "सेट", pa: "ਸੈੱਟ", ur: "سیٹ" } },
  { re: /\bgrey\b|\bgray\b/gi, map: { pt: "cinzento", es: "gris", fr: "gris", nl: "grijs", hi: "ग्रे", pa: "ਗ੍ਰੇ", ur: "گری" } },
  { re: /\bwhite\b/gi, map: { pt: "branco", es: "blanco", fr: "blanc", nl: "wit", hi: "व्हाइट", pa: "ਵਾਈਟ", ur: "وائٹ" } },
  { re: /\bblack\b/gi, map: { pt: "preto", es: "negro", fr: "noir", nl: "zwart", hi: "ब्लैक", pa: "ਬਲੈਕ", ur: "بلیک" } },
  { re: /\bblue\b/gi, map: { pt: "azul", es: "azul", fr: "bleu", nl: "blauw", hi: "ब्लू", pa: "ਬਲੂ", ur: "بلو" } },
  { re: /\bsilver\b/gi, map: { pt: "prata", es: "plata", fr: "argent", nl: "zilver", hi: "सिल्वर", pa: "ਸਿਲਵਰ", ur: "سلور" } },
  { re: /\bgold\b/gi, map: { pt: "dourado", es: "dorado", fr: "or", nl: "goud", hi: "गोल्ड", pa: "ਗੋਲਡ", ur: "گولڈ" } },
  { re: /\bgreen\b/gi, map: { pt: "verde", es: "verde", fr: "vert", nl: "groen", hi: "ग्रीन", pa: "ਗ੍ਰੀਨ", ur: "گرین" } },
  { re: /\bred\b/gi, map: { pt: "vermelho", es: "rojo", fr: "rouge", nl: "rood", hi: "रेड", pa: "ਰੈੱਡ", ur: "ریڈ" } },
  { re: /\borange\b/gi, map: { pt: "laranja", es: "naranja", fr: "orange", nl: "oranje", hi: "ऑरेंज", pa: "ਆਰੰਜ", ur: "اورنج" } },
  { re: /\bbrown\b/gi, map: { pt: "castanho", es: "marrón", fr: "marron", nl: "bruin", hi: "भूरा", pa: "ਭੂਰਾ", ur: "بھورا" } },
  { re: /\bpink\b/gi, map: { pt: "rosa", es: "rosa", fr: "rose", nl: "roze", hi: "गुलाबी", pa: "ਗੁਲਾਬੀ", ur: "گلابی" } },
  { re: /\bpurple\b/gi, map: { pt: "roxo", es: "morado", fr: "violet", nl: "paars", hi: "बैंगनी", pa: "ਜਾਮਨੀ", ur: "جامنی" } },
  { re: /\byellow\b/gi, map: { pt: "amarelo", es: "amarillo", fr: "jaune", nl: "geel", hi: "पीला", pa: "ਪੀਲਾ", ur: "پیلا" } },
  { re: /\boriginal\b/gi, map: { pt: "original", es: "original", fr: "d'origine", nl: "origineel", hi: "ओरिजिनल", pa: "ਓਰਿਜਨਲ", ur: "اوریجنل" } },
  { re: /\brepair\b/gi, map: { pt: "reparação", es: "reparación", fr: "réparation", nl: "reparatie", hi: "रिपेयर", pa: "ਰਿਪੇਅਰ", ur: "ریپئر" } },
  { re: /\btools?\b/gi, map: { pt: "ferramenta", es: "herramienta", fr: "outil", nl: "gereedschap", hi: "टूल", pa: "ਟੂਲ", ur: "ٹول" } },
];

export function applyCatalogGlossary(text: string, lang: Lang): string {
  if (!text || lang === "en") return text;
  const { masked, tokens } = maskProtected(text);
  let out = masked;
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
  return unmaskProtected(out, tokens);
}
