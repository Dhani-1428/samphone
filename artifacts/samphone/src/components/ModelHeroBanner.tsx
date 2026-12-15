import { Link } from "wouter";
import { useLang } from "@/contexts/LanguageContext";
import { useTranslatedText } from "@/hooks/useTranslatedText";

function CrumbLabel({ text }: { text: string }) {
  return <>{useTranslatedText(text) || text}</>;
}

export default function ModelHeroBanner({
  crumbs,
  title,
  description,
}: {
  crumbs: string[];
  title: string;
  description: string;
  images?: string[];
}) {
  const { t } = useLang();
  const displayTitle = useTranslatedText(title);
  const displayDescription = useTranslatedText(description);

  return (
    <header className="mb-6 md:mb-8">
      <nav
        aria-label="Breadcrumb"
        className="mb-3 flex flex-wrap items-center gap-1.5 text-xs font-semibold text-muted-foreground"
      >
        {crumbs.map((crumb, i) => {
          const isFirst = i === 0;
          const isLast = i === crumbs.length - 1;
          return (
            <span key={`${crumb}-${i}`} className="inline-flex items-center gap-1.5">
              {isFirst ? (
                <Link href="/" className="hover:text-navy">
                  {t("breadcrumb_home")}
                </Link>
              ) : (
                <span className={isLast ? "text-navy" : undefined}>
                  <CrumbLabel text={crumb} />
                </span>
              )}
              {!isLast ? <span aria-hidden>/</span> : null}
            </span>
          );
        })}
      </nav>
      <h1 className="font-display text-2xl font-extrabold tracking-tight text-navy sm:text-3xl md:text-4xl">
        {displayTitle || title}
      </h1>
      {description ? (
        <p className="mt-2 max-w-2xl text-sm font-medium text-muted-foreground sm:text-base">
          {displayDescription || description}
        </p>
      ) : null}
    </header>
  );
}
