/** Optional reCAPTCHA token helper — returns empty when not configured. */

export async function getRecaptchaToken(_action?: string): Promise<string> {
  return "";
}
