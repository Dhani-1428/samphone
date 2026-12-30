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
  SITE_HOME_LOCAL_BANNERS,
  SITE_HOME_REPLACED_BANNER_URLS,
  siteHomeBannerUrl,
} from "@/config/samphone";
import { useAuth } from "@/contexts/AuthContext";
import { useLang } from "@/contexts/LanguageContext";
import { pricingAudience } from "@/lib/customer-price";
import { loadStorefrontHome, readStorefrontHome } from "@/lib/storefront-home";
import CatalogImage from "@/components/CatalogImage";

type Slide = { key: string; src: string; alt: string };

const REPLACED = new Set(SITE_HOME_REPLACED_BANNER_URLS.map((u) => u.toLowerCase()));

function bannerFile(src: string): string {
  const path = src.split("?")[0] || src;
  return (path.split("/").pop() || path).toLowerCase();
}

const LOCAL_FILES = new Set(SITE_HOME_LOCAL_BANNERS.map((b) => b.file.toLowerCase()));

function localSlides(lang: string): Slide[] {
  return SITE_HOME_LOCAL_BANNERS.map((b) => ({
    key: b.key,
    src: siteHomeBannerUrl(b.file),
    alt: lang === "pt" ? b.altPt : b.altEn,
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
function withLocalFirst(slides: Slide[], lang: string): Slide[] {
  const locals = localSlides(lang);
  const rest = slides.filter(
    (s) =>
      !LOCAL_FILES.has(bannerFile(s.src)) &&
      !locals.some((l) => l.key === s.key || bannerFile(l.src) === bannerFile(s.src)) &&
      !isReplacedBanner(s.src),
  );
  return [...locals, ...rest];
}

function siteBannerSlides(lang: string): Slide[] {
  return localSlides(lang);
}

function slidesFromBanners(banners: { id: number; src: string; alt: string }[], lang: string): Slide[] {
  return withLocalFirst(
    banners.map((b) => ({
      key: `woo-${b.id}`,
      src: b.src,
      alt: b.alt || (lang === "pt" ? "SAMPHONE" : "SAMPHONE"),
    })),
    lang,
  );
}

export default function Hero() {
  const { lang } = useLang();
  const { user } = useAuth();
  const audience = pricingAudience(user);
  const [api, setApi] = useState<CarouselApi>();
  const [index, setIndex] = useState(0);
  const [slides, setSlides] = useState<Slide[]>(() => {
    const cached = readStorefrontHome();
    if (cached?.banners.length) return slidesFromBanners(cached.banners, lang);
    return siteBannerSlides(lang);
  });

  useEffect(() => {
    let cancelled = false;
    void loadStorefrontHome(audience)
      .then((home) => {
        if (cancelled || home.banners.length === 0) return;
        setSlides(slidesFromBanners(home.banners, lang));
      })
      .catch(() => {
        /* keep curated local banners */
      });
    return () => {
      cancelled = true;
    };
  }, [audience, lang]);

  useEffect(() => {
    if (!api) return;
    api.reInit();
    const sync = () => setIndex(api.selectedScrollSnap());
    sync();
    api.on("select", sync);
    api.on("reInit", sync);
    return () => {
      api.off("select", sync);
      api.off("reInit", sync);
    };
  }, [api, slides]);

  useEffect(() => {
    if (!api || slides.length < 2) return;
    const id = window.setInterval(() => {
      if (document.hidden) return;
      api.scrollNext();
    }, 4000);
    return () => window.clearInterval(id);
  }, [api, slides.length]);

  return (
    <section id="home" data-scroll-reveal="off" className="bg-background">
      <div className="mx-auto w-full max-w-[1280px] px-3 py-1.5 sm:px-6 sm:py-2 md:px-8 md:py-3 lg:px-10 lg:py-3">
        <Carousel
          setApi={setApi}
          opts={{ loop: true, align: "start" }}
          className="w-full overflow-hidden rounded-2xl bg-[#f3f4f6] shadow-[0_8px_24px_rgba(15,23,42,0.08)] [&>div]:!py-0"
        >
          <CarouselContent className="-ml-0">
            {slides.map((slide, i) => (
              <CarouselItem key={slide.key} className="pl-0">
                {/* Match banner assets (1500×600 / 5:2) so nothing is cropped */}
                <div className="relative aspect-[5/2] w-full overflow-hidden bg-[#f3f4f6]">
                  <CatalogImage
                    src={slide.src}
                    alt={slide.alt}
                    className="absolute inset-0 block h-full w-full object-contain object-center [image-rendering:auto]"
                    decoding="async"
                    fetchPriority={i === 0 ? "high" : "auto"}
                    loading="eager"
                    sizes="(min-width: 1280px) 2560px, 200vw"
                  />
                </div>
              </CarouselItem>
            ))}
          </CarouselContent>
          <CarouselPrevious className="left-3 top-1/2 z-20 hidden h-10 w-10 -translate-y-1/2 rounded-full border-0 bg-white text-navy shadow-md hover:bg-white dark:bg-card dark:text-foreground md:inline-flex md:left-5" />
          <CarouselNext className="right-3 top-1/2 z-20 hidden h-10 w-10 -translate-y-1/2 rounded-full border-0 bg-white text-navy shadow-md hover:bg-white dark:bg-card dark:text-foreground md:inline-flex md:right-5" />
        </Carousel>
        {slides.length > 1 ? (
          <div className="mt-2 flex items-center justify-center gap-1.5 md:hidden" role="tablist" aria-label="Homepage banners">
            {slides.map((slide, i) => (
              <button
                key={slide.key}
                type="button"
                role="tab"
                aria-selected={i === index}
                aria-label={slide.alt}
                className={
                  i === index
                    ? "h-2 w-5 rounded-full bg-[#f59e0b]"
                    : "h-2 w-2 rounded-full bg-slate-300"
                }
                onClick={() => api?.scrollTo(i)}
              />
            ))}
          </div>
        ) : null}
      </div>
    </section>
  );
}
