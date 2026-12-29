import type { ImgHTMLAttributes } from "react";
import { useEffect, useState } from "react";
import { catalogImageReferrerPolicy, isPlaceholderImage, preferOriginalUpload } from "@/config/samphone";
import { cn } from "@/lib/utils";

/** Neutral SVG when WooCommerce only has a placeholder or the URL is empty. */
const FALLBACK_SRC =
  "data:image/svg+xml," +
  encodeURIComponent(
    `<svg xmlns="http://www.w3.org/2000/svg" width="400" height="400" viewBox="0 0 400 400"><rect fill="#F7F8FA" width="400" height="400"/><circle fill="#D1D5DB" opacity="0.55" cx="200" cy="200" r="48"/></svg>`,
  );

type Props = ImgHTMLAttributes<HTMLImageElement> & {
  /** When a sized derivative 404s, fall back once to the original upload. */
  fallbackToOriginal?: boolean;
};

/** WordPress uploads keep a referrer; third-party CDNs do not. */
export default function CatalogImage({
  src,
  className,
  fallbackToOriginal = true,
  loading = "lazy",
  decoding = "async",
  onError,
  width,
  height,
  ...rest
}: Props) {
  const raw = typeof src === "string" ? src.trim() : "";
  const initial = raw && !isPlaceholderImage(raw) ? raw : FALLBACK_SRC;
  const [resolved, setResolved] = useState(initial);
  const [triedOriginal, setTriedOriginal] = useState(false);

  useEffect(() => {
    setResolved(initial);
    setTriedOriginal(false);
  }, [initial]);

  const policy = catalogImageReferrerPolicy(resolved);
  // Heroes / full-bleed slides pass their own sizing — do not force square product-card geometry.
  const fillFrame =
    /\b(?:absolute|fixed)\b/.test(className || "") ||
    /\bh-full\b/.test(className || "") ||
    /\bw-full\b/.test(className || "");
  return (
    <img
      src={resolved}
      referrerPolicy={policy}
      loading={loading}
      decoding={decoding}
      width={width ?? (fillFrame ? undefined : 400)}
      height={height ?? (fillFrame ? undefined : 400)}
      className={cn("catalog-photo", !fillFrame && "aspect-square", className)}
      onError={(e) => {
        if (fallbackToOriginal && !triedOriginal && raw && !raw.startsWith("data:")) {
          const original = preferOriginalUpload(raw);
          if (original && original !== resolved) {
            setTriedOriginal(true);
            setResolved(original);
            return;
          }
        }
        setResolved(FALLBACK_SRC);
        onError?.(e);
      }}
      {...rest}
    />
  );
}
