import { STORE_EMAIL } from "@/config/samphone";
import { WooCommerceFetchError } from "@/lib/woocommerce";
import {
  cloudAuth,
  cloudMfaVerify,
  CloudMfaRequiredError,
  type CloudAuthSession,
} from "@/lib/samphone-cloud";

export { CloudMfaRequiredError as MfaRequiredError };

/**
 * Website JWT login against the Samphone FastAPI.
 * Admin inbox uses /auth/admin-login first, then /auth/login.
 * Clerk is mobile-app only and is not used on the website.
 */
export async function loginWithSharedIdentity(opts: {
  email: string;
  password: string;
}): Promise<CloudAuthSession> {
  const email = opts.email.trim();
  const password = opts.password;
  if (!email || !password) {
    throw new WooCommerceFetchError("Email and password are required.");
  }

  const adminInbox = email.toLowerCase() === STORE_EMAIL.toLowerCase();
  if (adminInbox) {
    try {
      return await cloudAuth("/auth/admin-login", { email, password });
    } catch (e) {
      if (e instanceof CloudMfaRequiredError) throw e;
    }
    return cloudAuth("/auth/login", { email, password });
  }

  return cloudAuth("/auth/login", { email, password });
}

export async function verifySharedMfa(opts: {
  mfaToken: string;
  code: string;
  email?: string;
}): Promise<CloudAuthSession> {
  return cloudMfaVerify(opts);
}

/**
 * Register on cloud (source of truth for shop JWT).
 * Website does not mirror accounts into Clerk.
 */
export async function registerWithSharedIdentity(opts: {
  email: string;
  password: string;
  name: string;
  fields: Record<string, string | boolean | number | undefined>;
}): Promise<CloudAuthSession> {
  const email = opts.email.trim();
  return cloudAuth("/auth/register", {
    email,
    password: opts.password,
    name: opts.name,
    ...opts.fields,
  });
}
