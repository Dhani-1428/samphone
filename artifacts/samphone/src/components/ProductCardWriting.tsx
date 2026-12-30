import { Link } from "wouter";
import { useLang } from "@/contexts/LanguageContext";
import { displayCatalogTitle } from "@/lib/catalog-title-display";

export const PRODUCT_DESC_TYPE =
  "product-card-copy line-clamp-2 min-h-[2.3rem] whitespace-normal break-words text-[12px] uppercase leading-[1.15rem] tracking-normal text-black sm:min-h-[2.4rem] sm:text-[13px] sm:leading-[1.2rem]";

export default function ProductCardWriting({
  href,
  title,
}: {
  href: string;
  title: string;
}) {
  const { lang } = useLang();
  // Brands/models stay Latin; hi/pa/ur get phonetic descriptor words (COVER→कवर, BLUE→ब्लू).
  const label = displayCatalogTitle(title || "", lang);
  return (
    <Link href={href} className="block w-full text-center">
      <h3 className={PRODUCT_DESC_TYPE}>{label}</h3>
    </Link>
  );
}
