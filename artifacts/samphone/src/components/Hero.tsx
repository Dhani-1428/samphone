import { useEffect, useState } from "react";
import {
  Carousel,
  CarouselContent,
  CarouselItem,
  CarouselNext,
  CarouselPrevious,
  type CarouselApi,
} from "@/components/ui/carousel";
import {
  SITE_HOME_BANNERS,
  SITE_HOME_LOCAL_BANNERS,
  SITE_HOME_REPLACED_BANNER_URLS,
  siteHomeBannerUrl,
} from "@/config/samphone";
import { useAuth } from "@/contexts/AuthContext";
import { useLang } from "@/contexts/LanguageContext";
import { useTranslatedText } from "@/hooks/useTranslatedText";
import { pricingAudience } from "@/lib/customer-price";
import { loadStorefrontHome, readStorefrontHome } from "@/lib/storefront-home";
import CatalogImage from "@/components/CatalogImage";

type Slide = { key: string; src: string; altEn: string; altPt: string };

const REPLACED = new Set(SITE_HOME_REPLACED_BANNER_URLS.map((u) => u.toLowerCase()));
const LOCAL_SRCS = new Set(SITE_HOME_BANNERS);

function localSlides(): Slide[] {
  return SITE_HOME_LOCAL_BANNERS.map((b) => ({
    key: b.key,
    src: siteHomeBannerUrl(b.file),
    altEn: b.altEn,
    altPt: b.altPt,
  }));
}

function isReplacedBanner(src: string): boolean {
  const lower = src.toLowerCase();
  if (REPLACED.has(lower)) return true;
  return (
    /\/2026\/07\/ban-2\.png(?:$|\?)/i.test(src) ||
    /\/2026\/08\/ban-3\.png(?:$|\?)/i.test(src) ||
    /\/2026\/08\/banner-1\.png(?:$|\?)/i.test(src) ||
    /\/2026\/08\/ban-2\.png(?:$|\?)/i.test(src) ||
    /\/2026\/06\/ban-b2\.png(?:$|\?)/i.test(src)
  );
}

/** Curated local banners first (same set as app `/banners`); drop replaced Woo duplicates. */
function withLocalFirst(slides: Slide[]): Slide[] {
  const locals = localSlides();
  const rest = slides.filter(
    (s) =>
      !LOCAL_SRCS.has(s.src) &&
      !locals.some((l) => l.key === s.key || l.src === s.src) &&
      !isReplacedBanner(s.src),
  );
  return [...locals, ...rest];
}

function siteBannerSlides(): Slide[] {
  return localSlides();
}

function slidesFromBanners(banners: { id: number; src: string; alt: string }[]): Slide[] {
  return withLocalFirst(
    banners.map((b) => ({
      key: `woo-${b.id}`,
      src: b.src,
      altEn: b.alt || "SAMPHONE",
      altPt: b.alt || "SAMPHONE",
    })),
  );
}

function BannerCaption({ altEn, altPt }: { altEn: string; altPt: string }) {
  const { lang } = useLang();
  const translated = useTranslatedText(altEn);
  if (lang === "en") return <>{altEn}</>;
  if (lang === "pt") {
    // Prefer live translation; fall back to curated Portuguese alt.
    if (translated && translated !== altEn) return <>{translated}</>;
    return <>{altPt || altEn}</>;
  }
  return <>{translated || altEn}</>;
}

export default function Hero() {
  const { t, lang } = useLang();
  const { user } = useAuth();
  const audience = pricingAudience(user);
  const [api, setApi] = useState<CarouselApi>();
  const [active, setActive] = useState(0);
  const [slides, setSlides] = useState<Slide[]>(() => {
    const cached = readStorefrontHome();
    if (cached?.banners.length) return slidesFromBanners(cached.banners);
    return siteBannerSlides();
  });

  useEffect(() => {
    let cancelled = false;
    void loadStorefrontHome(audience)
      .then((home) => {
        if (cancelled || home.banners.length === 0) return;
        setSlides(slidesFromBanners(home.banners));
      })
      .catch(() => {
        /* keep curated local banners */
      });
    return () => {
      cancelled = true;
    };
  }, [audience]);

  useEffect(() => {
    if (!api) return;
    const onSelect = () => setActive(api.selectedScrollSnap());
    onSelect();
    api.on("select", onSelect);
    const id = window.setInterval(() => api.scrollNext(), 5500);
    return () => {
      api.off("select", onSelect);
      window.clearInterval(id);
    };
  }, [api]);

  const current = slides[Math.min(active, Math.max(0, slides.length - 1))];

  return (
    <section id="home" data-scroll-reveal="off" className="bg-background">
      <div className="mx-auto w-full max-w-[1280px] px-3 py-1.5 sm:px-6 sm:py-2 md:px-8 md:py-3 lg:px-10 lg:py-3">
        <div className="mb-3 max-w-3xl px-1 sm:mb-4">
          <p className="font-display text-2xl font-extrabold leading-tight tracking-tight text-navy sm:text-3xl md:text-4xl">
            <span className="block">{t("hero_line1")}</span>
            <span className="block">{t("hero_line2")}</span>
            <span className="block text-sam">{t("hero_line3")}</span>
          </p>
          <p className="mt-2 text-sm font-medium text-muted-foreground sm:text-base">{t("hero_sub")}</p>
        </div>

        <Carousel
          setApi={setApi}
          opts={{ loop: true, align: "start" }}
          className="w-full overflow-hidden rounded-2xl bg-[#f3f4f6] shadow-[0_8px_24px_rgba(15,23,42,0.08)] [&>div]:!py-0"
        >
          <CarouselContent className="-ml-0">
            {slides.map((slide, i) => (
              <CarouselItem key={slide.key} className="pl-0">
                <div className="relative aspect-[5/2] w-full overflow-hidden bg-[#f3f4f6]">
                  <CatalogImage
                    src={slide.src}
                    alt={lang === "pt" ? slide.altPt : slide.altEn}
                    className="absolute inset-0 block h-full w-full object-contain object-center [image-rendering:auto]"
                    decoding="async"
                    fetchPriority={i === 0 ? "high" : "low"}
                    loading={i === 0 ? "eager" : "lazy"}
                    sizes="(min-width: 1280px) 2560px, 200vw"
                  />
                </div>
              </CarouselItem>
            ))}
          </CarouselContent>
          <CarouselPrevious className="left-3 top-1/2 z-20 h-10 w-10 -translate-y-1/2 rounded-full border-0 bg-white text-navy shadow-md hover:bg-white dark:bg-card dark:text-foreground md:left-5" />
          <CarouselNext className="right-3 top-1/2 z-20 h-10 w-10 -translate-y-1/2 rounded-full border-0 bg-white text-navy shadow-md hover:bg-white dark:bg-card dark:text-foreground md:right-5" />
        </Carousel>

        {current ? (
          <p className="mt-2 px-1 text-center text-sm font-semibold text-navy sm:text-base" key={`${current.key}-${lang}`}>
            <BannerCaption altEn={current.altEn} altPt={current.altPt} />
          </p>
        ) : null}
      </div>
    </section>
  );
}
