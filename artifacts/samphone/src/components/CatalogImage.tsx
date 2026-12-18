import type { ImgHTMLAttributes } from "react";
import { catalogImageReferrerPolicy, isPlaceholderImage } from "@/config/samphone";
import { cn } from "@/lib/utils";

/** Neutral SVG when WooCommerce only has a placeholder or the URL is empty. */
const FALLBACK_SRC =
  "data:image/svg+xml," +
  encodeURIComponent(
    `<svg xmlns="http://www.w3.org/2000/svg" width="400" height="400" viewBox="0 0 400 400"><rect fill="#F7F8FA" width="400" height="400"/><circle fill="#D1D5DB" opacity="0.55" cx="200" cy="200" r="48"/></svg>`,
  );

/** WordPress uploads keep a referrer; third-party CDNs do not. */
export default function CatalogImage({ src, className, ...rest }: ImgHTMLAttributes<HTMLImageElement>) {
  const raw = typeof src === "string" ? src.trim() : "";
  const resolved = raw && !isPlaceholderImage(raw) ? raw : FALLBACK_SRC;
  const policy = catalogImageReferrerPolicy(resolved);
  return (
    <img
      src={resolved}
      referrerPolicy={policy}
      className={cn("catalog-photo", className)}
      {...rest}
    />
  );
}
