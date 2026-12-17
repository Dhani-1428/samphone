/**
 * Private shop preview gate.
 * Password must come from Vite env — never hardcode credentials in the bundle.
 * Set VITE_SITE_LOCK_PASSWORD in the deploy env; leave unset to disable the gate.
 */
const envPassword = String(import.meta.env.VITE_SITE_LOCK_PASSWORD || "").trim();
const envPreview = String(import.meta.env.VITE_PRIVATE_PREVIEW || "").trim().toLowerCase();

/** True when a non-empty lock password is configured. */
export const PRIVATE_PREVIEW =
  envPreview === "1" ||
  envPreview === "true" ||
  envPreview === "yes" ||
  (envPreview === "" && Boolean(envPassword));

export const SITE_LOCK_PASSWORD = envPassword;

export function hideStoreCart(): boolean {
  return PRIVATE_PREVIEW && Boolean(SITE_LOCK_PASSWORD);
}
