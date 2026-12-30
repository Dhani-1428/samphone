/** Match backend/password_policy.py — register + password reset. */
export const PASSWORD_POLICY_HINT =
  "At least 8 characters with uppercase, lowercase, a number, and a special character (e.g. , ! @ # $ %).";

export function validatePasswordStrength(password: string): string | null {
  const pw = password || "";
  if (pw.length < 8 || pw.length > 128) return PASSWORD_POLICY_HINT;
  if (!/[A-Z]/.test(pw)) return PASSWORD_POLICY_HINT;
  if (!/[a-z]/.test(pw)) return PASSWORD_POLICY_HINT;
  if (!/[0-9]/.test(pw)) return PASSWORD_POLICY_HINT;
  if (!/[^A-Za-z0-9]/.test(pw)) return PASSWORD_POLICY_HINT;
  return null;
}
