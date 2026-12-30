/** Strip tokens / emails from error text before logging or sessionStorage. */
export function redactErrorText(message: string): string {
  return message
    .replace(/Bearer\s+[A-Za-z0-9._\-]+/gi, "Bearer [redacted]")
    .replace(/eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+/g, "[jwt]")
    .replace(/[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}/gi, "[email]")
    .slice(0, 400);
}

export const CHUNK_LOAD_ERROR_RE =
  /dynamically imported module|module script failed|Loading chunk|ChunkLoadError|Failed to fetch|error loading dynamically imported module|Importing a module script failed|Loading CSS chunk|text\/html.*module|Expected a JavaScript/i;

export function isChunkLoadError(message: string): boolean {
  return CHUNK_LOAD_ERROR_RE.test(message);
}
