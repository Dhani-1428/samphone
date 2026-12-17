import { Link } from "wouter";
import { useLang } from "@/contexts/LanguageContext";
import { applyCatalogGlossary } from "@/lib/catalog-glossary";

export const PRODUCT_DESC_TYPE =
  "product-card-copy line-clamp-2 min-h-[2.3rem] whitespace-normal break-words text-[12px] uppercase leading-[1.15rem] tracking-normal text-black sm:min-h-[2.4rem] sm:text-[13px] sm:leading-[1.2rem]";

export default function ProductCardWriting({
  href,
  title,
}: {
  href: string;
  title: string;
}) {
  // Catalog SKUs / brand titles must not hit /translate on every card — that
  // was adding multi-second homepage stalls. Local glossary only (instant).
  const { lang } = useLang();
  const label = applyCatalogGlossary(title || "", lang) || title;
  return (
    <Link href={href} className="block w-full text-center">
      <h3 className={PRODUCT_DESC_TYPE}>{label}</h3>
    </Link>
  );
}
