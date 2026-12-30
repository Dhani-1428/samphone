export type RepairServiceId =
  | "screen_glass_touch"
  | "battery"
  | "cameras"
  | "chassis_back"
  | "charging_port"
  | "sound"
  | "buttons"
  /** @deprecated kept for old diagnostic deep-links */
  | "screen_oled"
  | "screen_lcd"
  | "back_glass"
  | "camera"
  | "water_damage_diag";

export type DisplayPanelId =
  | "incell"
  | "oled"
  | "soft_oled"
  | "jk_soft_oled"
  | "jk_incell"
  | "dd_oled"
  | "tft";

/** Services that open the display/panel subtype picker (Vidro / Ecrã / Touch). */
export const DISPLAY_SERVICE_IDS: ReadonlySet<RepairServiceId> = new Set([
  "screen_glass_touch",
  "screen_oled",
  "screen_lcd",
]);

export function isDisplayService(id: RepairServiceId): boolean {
  return DISPLAY_SERVICE_IDS.has(id);
}

export function selectionNeedsDisplayType(selected: RepairServiceId[]): boolean {
  return selected.some(isDisplayService);
}

/** Panel grades used on Samphone LCD / display product titles. */
export const DISPLAY_PANEL_TYPES: {
  id: DisplayPanelId;
  labelEn: string;
  labelPt: string;
}[] = [
  { id: "incell", labelEn: "Incell", labelPt: "Incell" },
  { id: "oled", labelEn: "OLED", labelPt: "OLED" },
  { id: "soft_oled", labelEn: "Soft OLED", labelPt: "Soft OLED" },
  { id: "jk_soft_oled", labelEn: "JK Soft OLED", labelPt: "JK Soft OLED" },
  { id: "jk_incell", labelEn: "JK Incell", labelPt: "JK Incell" },
  { id: "dd_oled", labelEn: "DD OLED", labelPt: "DD OLED" },
  { id: "tft", labelEn: "TFT", labelPt: "TFT" },
];

export const REPAIR_SERVICES: {
  id: RepairServiceId;
  labelEn: string;
  labelPt: string;
  baseEuro: number;
  /** Hide deprecated ids from the booking checklist */
  hidden?: boolean;
}[] = [
  {
    id: "screen_glass_touch",
    labelEn: "Glass / Display / Touch (iServices)",
    labelPt: "Vidro / Ecrã / Touch iServices",
    baseEuro: 49,
  },
  { id: "battery", labelEn: "Battery", labelPt: "Bateria", baseEuro: 35 },
  { id: "cameras", labelEn: "Cameras", labelPt: "Câmaras", baseEuro: 42 },
  {
    id: "chassis_back",
    labelEn: "Chassis / Back cover",
    labelPt: "Chassi / Capa traseira",
    baseEuro: 45,
  },
  {
    id: "charging_port",
    labelEn: "Charging port",
    labelPt: "Porta de ligação",
    baseEuro: 29,
  },
  { id: "sound", labelEn: "Sound", labelPt: "Som", baseEuro: 29 },
  {
    id: "buttons",
    labelEn: "Volume / Mute / Power buttons",
    labelPt: "Botões Volume - Silêncio - On/Off",
    baseEuro: 25,
  },
  // Legacy (diagnostics / old WhatsApp links) — not shown in the form
  { id: "screen_oled", labelEn: "OLED screen", labelPt: "Ecrã OLED", baseEuro: 79, hidden: true },
  { id: "screen_lcd", labelEn: "LCD screen", labelPt: "Ecrã LCD", baseEuro: 49, hidden: true },
  { id: "back_glass", labelEn: "Back glass", labelPt: "Vidro traseiro", baseEuro: 45, hidden: true },
  { id: "camera", labelEn: "Camera", labelPt: "Câmara", baseEuro: 42, hidden: true },
  {
    id: "water_damage_diag",
    labelEn: "Water damage diagnostics",
    labelPt: "Diagnóstico de água",
    baseEuro: 25,
    hidden: true,
  },
];

export const BOOKABLE_REPAIR_SERVICES = REPAIR_SERVICES.filter((s) => !s.hidden);

/** Map old deep-link service ids onto the current checklist. */
export function normalizeRepairServiceId(id: string): RepairServiceId | null {
  const raw = id.trim() as RepairServiceId;
  if (REPAIR_SERVICES.some((s) => s.id === raw)) {
    if (raw === "screen_oled" || raw === "screen_lcd") return "screen_glass_touch";
    if (raw === "back_glass") return "chassis_back";
    if (raw === "camera") return "cameras";
    return raw;
  }
  return null;
}

export function estimateRepairTotal(
  serviceIds: RepairServiceId[],
  urgency: "standard" | "same_day",
): number {
  let sum = 0;
  for (const id of serviceIds) {
    const s = REPAIR_SERVICES.find((x) => x.id === id);
    if (s) sum += s.baseEuro;
  }
  if (urgency === "same_day") sum += 25;
  return Math.round(sum * 100) / 100;
}

export function displayPanelLabel(id: DisplayPanelId | "", lang: string): string {
  const row = DISPLAY_PANEL_TYPES.find((x) => x.id === id);
  if (!row) return "";
  return lang === "pt" ? row.labelPt : row.labelEn;
}
