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
import { pricingAudience } from "@/lib/customer-price";
import { loadStorefrontHome, readStorefrontHome } from "@/lib/storefront-home";
import CatalogImage from "@/components/CatalogImage";

type Slide = { key: string; src: string; alt: string };

const REPLACED = new Set(SITE_HOME_REPLACED_BANNER_URLS.map((u) => u.toLowerCase()));
const LOCAL_SRCS = new Set(SITE_HOME_BANNERS);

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
    (s) => !LOCAL_SRCS.has(s.src) && !locals.some((l) => l.key === s.key || l.src === s.src) && !isReplacedBanner(s.src),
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
    const id = window.setInterval(() => api.scrollNext(), 5500);
    return () => window.clearInterval(id);
  }, [api]);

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
      </div>
    </section>
  );
}
