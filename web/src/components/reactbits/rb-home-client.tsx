"use client";

import {
  ArrowRight,
  Code2,
  Loader2,
  Play,
  Search,
  Sparkles,
  Square,
  Terminal,
  X,
} from "lucide-react";
import Link from "next/link";
import { type CSSProperties, useEffect, useMemo, useRef, useState } from "react";
import {
  RB_CATEGORY_META,
  RB_CATEGORY_ORDER,
  type RbCategorySlug,
  type RbComponentSummary,
} from "@/lib/reactbits-types";

interface Props {
  items: RbComponentSummary[];
  counts: Record<RbCategorySlug, number>;
  heroBg: RbComponentSummary | null;
  featured: RbComponentSummary[];
}

const HERO_PRESET_SLUGS = ["aurora", "iridescence", "silk"] as const;

function hashSlug(seed: string): number {
  let h = 2166136261;
  for (let i = 0; i < seed.length; i++) {
    h ^= seed.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return Math.abs(h);
}

function getBentoSpanClass(idx: number, total: number): string {
  if (total === 6) {
    return (
      [
        "md:col-span-4",
        "md:col-span-2",
        "md:col-span-2",
        "md:col-span-4",
        "md:col-span-3",
        "md:col-span-3",
      ][idx] ?? "md:col-span-3"
    );
  }
  if (total % 2 === 1 && idx === total - 1) return "md:col-span-6";
  const mod = idx % 4;
  return mod === 0 || mod === 3 ? "md:col-span-4" : "md:col-span-2";
}

function RbCardPreview({
  item,
  accent,
  compact = false,
}: {
  item: RbComponentSummary;
  accent: string;
  compact?: boolean;
}) {
  const h = hashSlug(item.slug || item.id);
  const hueB = (h % 60) + 190;
  const angle = (h % 140) + 110;
  const secondary = `hsl(${hueB}, 90%, 62%)`;
  const cat = item.category as string;

  return (
    <div
      className="rb-gen-card relative flex h-full w-full items-center justify-center overflow-hidden bg-[#070312] select-none"
      style={
        {
          "--rb-accent": accent,
          "--rb-secondary": secondary,
          "--rb-angle": `${angle}deg`,
        } as CSSProperties
      }
      aria-hidden="true"
    >
      <div
        className="pointer-events-none absolute inset-0"
        style={{
          background: `radial-gradient(circle at ${22 + (h % 56)}% ${24 + (h % 45)}%, color-mix(in srgb, ${accent} 34%, transparent) 0%, transparent 56%), radial-gradient(circle at ${78 - (h % 40)}% ${76 - (h % 35)}%, hsla(${hueB}, 90%, 58%, 0.24) 0%, transparent 54%)`,
        }}
      />

      {cat === "text-animations" ? (
        <div className="relative flex h-full w-full flex-col items-center justify-center px-6">
          <div className="pointer-events-none absolute inset-x-0 top-1/2 -translate-y-1/2 overflow-hidden whitespace-nowrap text-center font-sans text-[clamp(3rem,7.5vw,5.2rem)] font-black uppercase tracking-[-0.06em] text-white/[0.045]">
            {item.title}
          </div>
          <div className="relative flex flex-col items-center gap-2 text-center">
            <span
              className={`bg-clip-text font-sans font-extrabold leading-none tracking-[-0.04em] text-transparent ${
                compact ? "text-xl" : "text-3xl sm:text-4xl"
              }`}
              style={{
                backgroundImage: `linear-gradient(${angle}deg, #FFFFFF 12%, ${accent} 58%, ${secondary} 100%)`,
              }}
            >
              {item.title}
            </span>
            <div className="flex items-center gap-1.5">
              <span className="h-[2px] w-8 rounded-full opacity-90" style={{ backgroundColor: accent }} />
              <span className="h-[2px] w-4 rounded-full bg-white/40" />
              <span className="h-3 w-[2px] animate-pulse rounded-full bg-white" />
            </div>
          </div>
        </div>
      ) : cat === "backgrounds" ? (
        <div className="relative h-full w-full overflow-hidden">
          <div className="rb-gen-aurora absolute -inset-8 opacity-85" />
          <svg
            viewBox="0 0 400 220"
            preserveAspectRatio="none"
            className="absolute inset-0 h-full w-full opacity-45"
          >
            <defs>
              <linearGradient id={`bg-line-${item.id}`} x1="0%" y1="0%" x2="100%" y2="0%">
                <stop offset="0%" stopColor={accent} stopOpacity="0" />
                <stop offset="50%" stopColor={accent} stopOpacity="0.9" />
                <stop offset="100%" stopColor={secondary} stopOpacity="0" />
              </linearGradient>
            </defs>
            {[0, 1, 2, 3].map((row) => (
              <path
                key={row}
                d={`M -10 ${78 + row * 28} Q ${95 + (h % 60)} ${36 + row * 24 + (row % 2 === 0 ? -18 : 18)}, 210 ${84 + row * 26} T 410 ${74 + row * 28}`}
                fill="none"
                stroke={`url(#bg-line-${item.id})`}
                strokeWidth={row === 1 ? "2" : "1.2"}
                strokeOpacity={0.85 - row * 0.15}
              />
            ))}
          </svg>
          <div className="relative z-10 flex h-full items-center justify-center px-4">
            <span className="rounded-full border border-white/15 bg-[#060010]/45 px-3.5 py-1 text-xs font-semibold tracking-wide text-white/90 backdrop-blur-md">
              {item.title}
            </span>
          </div>
        </div>
      ) : cat === "components" ? (
        <div className="relative flex h-full w-full items-center justify-center p-4">
          <div
            className={`flex flex-col overflow-hidden rounded-xl border border-white/15 bg-[#0D0716]/85 shadow-[0_18px_50px_rgba(0,0,0,0.55)] backdrop-blur-md ${
              compact ? "w-[88%] max-w-[220px]" : "w-[84%] max-w-[300px]"
            }`}
          >
            <div className="flex items-center gap-1.5 border-b border-white/10 px-3 py-2">
              <span className="h-2 w-2 rounded-full bg-[#FF5F57]/90" />
              <span className="h-2 w-2 rounded-full bg-[#FEBC2E]/90" />
              <span className="h-2 w-2 rounded-full bg-[#28C840]/90" />
              <span className="ml-2 h-2 w-16 rounded-full bg-white/15" />
            </div>
            <div className="grid grid-cols-3 gap-2 p-3">
              <div
                className="col-span-2 h-10 rounded-lg border border-white/10"
                style={{
                  background: `linear-gradient(135deg, color-mix(in srgb, ${accent} 38%, transparent), transparent)`,
                }}
              />
              <div className="h-10 rounded-lg border border-white/10 bg-white/[0.04]" />
              <div className="col-span-3 flex items-center justify-center gap-1.5 rounded-full border border-white/10 bg-white/[0.04] px-2.5 py-1.5">
                {[0, 1, 2, 3].map((d) => (
                  <span
                    key={d}
                    className={d === h % 4 ? "h-4 w-4 rounded-md" : "h-3 w-3 rounded-md bg-white/20"}
                    style={
                      d === h % 4
                        ? { backgroundColor: accent, boxShadow: `0 0 12px ${accent}` }
                        : undefined
                    }
                  />
                ))}
              </div>
            </div>
          </div>
        </div>
      ) : cat === "micro" ? (
        <div className="relative flex flex-col items-center justify-center gap-2.5 px-4">
          <div className="flex items-center gap-2.5">
            <div
              className="flex h-7 w-12 items-center justify-end rounded-full p-1 shadow-[0_0_20px_rgba(82,39,255,0.35)]"
              style={{ backgroundColor: accent }}
            >
              <span className="h-5 w-5 rounded-full bg-white shadow-sm" />
            </div>
            <span className="max-w-[140px] truncate rounded-full border border-white/20 bg-white/[0.07] px-3 py-1 font-mono text-[10.5px] font-semibold text-white backdrop-blur-md">
              {item.title}
            </span>
          </div>
          <div className="flex items-center gap-2">
            <div className="flex h-6 w-11 items-center rounded-full border border-white/15 bg-white/[0.05] p-1">
              <span className="h-4 w-4 rounded-full bg-white/60" />
            </div>
            <div className="h-1.5 w-20 overflow-hidden rounded-full bg-white/10">
              <div
                className="h-full w-2/3 rounded-full"
                style={{ background: `linear-gradient(90deg, ${accent}, ${secondary})` }}
              />
            </div>
          </div>
        </div>
      ) : (
        <div className="relative flex h-full w-full items-center justify-center">
          <svg viewBox="0 0 240 240" className={compact ? "h-[135px] w-[135px]" : "h-[190px] w-[190px]"}>
            <circle
              cx="120"
              cy="120"
              r="88"
              fill="none"
              stroke={accent}
              strokeOpacity="0.22"
              strokeWidth="1"
              strokeDasharray="4 6"
            />
            <g className="rb-gen-spin-slow" style={{ transformOrigin: "120px 120px" }}>
              <circle
                cx="120"
                cy="120"
                r="64"
                fill="none"
                stroke={secondary}
                strokeOpacity="0.48"
                strokeWidth="1.5"
                strokeDasharray="28 16"
              />
              <circle cx="184" cy="120" r="5" fill={secondary} />
            </g>
            <g className="rb-gen-spin-reverse" style={{ transformOrigin: "120px 120px" }}>
              <circle
                cx="120"
                cy="120"
                r="40"
                fill="none"
                stroke={accent}
                strokeOpacity="0.85"
                strokeWidth="1.8"
                strokeDasharray="18 10"
              />
              <circle cx="120" cy="80" r="4.5" fill={accent} />
            </g>
            <circle cx="120" cy="120" r="14" fill={accent} fillOpacity="0.22" />
            <circle cx="120" cy="120" r="5" fill="#FFFFFF" />
          </svg>
          {!compact && (
            <span className="absolute bottom-3 left-1/2 -translate-x-1/2 whitespace-nowrap rounded-full border border-white/10 bg-[#060010]/70 px-3 py-0.5 font-mono text-[10px] font-medium text-white/80 backdrop-blur-sm">
              {item.title}
            </span>
          )}
        </div>
      )}

      <div className="pointer-events-none absolute inset-x-0 top-0 h-px bg-gradient-to-r from-transparent via-white/25 to-transparent" />
    </div>
  );
}

export function RbHomeClient({ items, counts, heroBg, featured }: Props) {
  const [activeCat, setActiveCat] = useState<RbCategorySlug | "all">("all");
  const [query, setQuery] = useState("");

  // Bento live preview & thumbnail fallback state
  const [activeLiveId, setActiveLiveId] = useState<string | null>(null);
  const [loadedLiveIds, setLoadedLiveIds] = useState<Record<string, boolean>>({});
  const [failedThumbs, setFailedThumbs] = useState<Record<string, boolean>>({});
  const hoverTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  // Hero preset & smooth iframe fade-in state
  const heroPresets = useMemo(() => {
    const bgs = items.filter((i) => i.category === "backgrounds");
    const picked: RbComponentSummary[] = [];
    const seen = new Set<string>();
    for (const slug of HERO_PRESET_SLUGS) {
      const m = bgs.find((x) => x.slug === slug && !seen.has(x.id));
      if (m) {
        picked.push(m);
        seen.add(m.id);
      }
    }
    if (heroBg && !seen.has(heroBg.id)) {
      picked.unshift(heroBg);
    }
    return picked;
  }, [items, heroBg]);

  const [selectedHeroId, setSelectedHeroId] = useState<string | null>(
    heroBg?.id ?? heroPresets[0]?.id ?? null
  );
  const [heroIframeReady, setHeroIframeReady] = useState(false);
  const heroIframeRef = useRef<HTMLIFrameElement>(null);
  const heroRevealTimerRef = useRef<number | null>(null);

  const activeHeroBg = useMemo(
    () => heroPresets.find((x) => x.id === selectedHeroId) ?? heroBg ?? heroPresets[0] ?? null,
    [heroPresets, selectedHeroId, heroBg]
  );

  // Sync ?category=... query param on mount (supports deep links from docs breadcrumb)
  useEffect(() => {
    try {
      const cat = new URLSearchParams(window.location.search).get("category");
      if (cat && RB_CATEGORY_ORDER.includes(cat as RbCategorySlug)) {
        setActiveCat(cat as RbCategorySlug);
      }
    } catch {
      // ignore
    }
  }, []);

  useEffect(() => {
    setHeroIframeReady(false);
    if (heroRevealTimerRef.current) {
      window.clearTimeout(heroRevealTimerRef.current);
      heroRevealTimerRef.current = null;
    }
  }, [activeHeroBg?.id]);

  useEffect(() => {
    const onMessage = (e: MessageEvent) => {
      if (e.origin !== window.location.origin) return;
      if (heroIframeRef.current && e.source !== heroIframeRef.current.contentWindow) return;
      const d = e.data;
      if (d === "RB_READY" || (d && typeof d === "object" && d.type === "RB_READY")) {
        if (heroRevealTimerRef.current) {
          window.clearTimeout(heroRevealTimerRef.current);
          heroRevealTimerRef.current = null;
        }
        setHeroIframeReady(true);
      }
    };
    window.addEventListener("message", onMessage);
    return () => {
      window.removeEventListener("message", onMessage);
      if (heroRevealTimerRef.current) window.clearTimeout(heroRevealTimerRef.current);
    };
  }, []);

  const handleHeroIframeLoad = () => {
    if (heroRevealTimerRef.current) window.clearTimeout(heroRevealTimerRef.current);
    heroRevealTimerRef.current = window.setTimeout(() => {
      setHeroIframeReady(true);
    }, 220);
  };

  const clearHoverTimer = () => {
    if (hoverTimerRef.current) {
      clearTimeout(hoverTimerRef.current);
      hoverTimerRef.current = null;
    }
  };

  useEffect(() => () => clearHoverTimer(), []);

  const handleCardMouseEnter = (id: string) => {
    if (typeof window !== "undefined" && !window.matchMedia("(hover: hover)").matches) return;
    clearHoverTimer();
    hoverTimerRef.current = setTimeout(() => {
      setActiveLiveId(id);
    }, 140);
  };

  const handleCardMouseLeave = (id: string) => {
    clearHoverTimer();
    setActiveLiveId((prev) => (prev === id ? null : prev));
  };

  const toggleLive = (id: string) => {
    clearHoverTimer();
    setActiveLiveId((prev) => (prev === id ? null : prev));
  };

  const markThumbFailed = (id: string) => {
    setFailedThumbs((prev) => (prev[id] ? prev : { ...prev, [id]: true }));
  };

  const scrollToDirectory = (cat?: RbCategorySlug | "all") => {
    if (cat) setActiveCat(cat);
    const el = document.getElementById("directory");
    if (el) el.scrollIntoView({ behavior: "smooth", block: "start" });
  };

  const firstComponent = items[0];
  const firstComponentHref = firstComponent
    ? `/reactbits/${firstComponent.category}/${firstComponent.slug}`
    : "/reactbits";

  const filteredItems = useMemo(() => {
    const q = query.trim().toLowerCase();
    return items.filter((item) => {
      if (activeCat !== "all" && item.category !== activeCat) return false;
      if (!q) return true;
      return (
        item.title.toLowerCase().includes(q) ||
        item.slug.toLowerCase().includes(q) ||
        item.description.toLowerCase().includes(q) ||
        item.dependencies.some((d) => d.toLowerCase().includes(q))
      );
    });
  }, [items, activeCat, query]);

  const heroPreviewSrc = activeHeroBg
    ? `${activeHeroBg.preview_url}${activeHeroBg.preview_url.includes("?") ? "&" : "?"}bg=transparent`
    : "";

  return (
    <main className="min-h-screen bg-[#060010] text-white">
      {/* HERO — 0ms animated CSS obsidian-aurora + smooth cross-faded live WebGL iframe */}
      <section
        className={`rb-aurora-bg relative flex min-h-[76svh] items-center justify-center overflow-hidden border-b border-[#271E37] sm:min-h-[82vh] ${
          activeHeroBg?.slug === "iridescence"
            ? "rb-hero-preset-iridescence"
            : activeHeroBg?.slug === "silk"
            ? "rb-hero-preset-silk"
            : ""
        }`}
      >
        {/* Layer 0: Instant 0ms Animated CSS Obsidian-Aurora backdrop */}
        <div aria-hidden="true" className="pointer-events-none absolute inset-0 overflow-hidden">
          <div className="rb-aurora-mesh rb-aurora-mesh--a" />
          <div className="rb-aurora-mesh rb-aurora-mesh--b" />
          <div
            className="rb-dot-grid absolute inset-0 opacity-35"
            style={{
              maskImage:
                "radial-gradient(ellipse 68% 58% at 50% 38%, black 18%, transparent 78%)",
              WebkitMaskImage:
                "radial-gradient(ellipse 68% 58% at 50% 38%, black 18%, transparent 78%)",
            }}
          />
        </div>

        {/* Layer 1: Live WebGL background iframe (transparent bg + smooth opacity fade-in) */}
        {activeHeroBg && (
          <div
            className={`pointer-events-none absolute inset-0 overflow-hidden transition-opacity duration-700 ease-out ${
              heroIframeReady ? "opacity-80" : "opacity-0"
            }`}
          >
            <iframe
              key={activeHeroBg.id}
              ref={heroIframeRef}
              src={heroPreviewSrc}
              title={activeHeroBg.title}
              sandbox="allow-scripts allow-same-origin"
              onLoad={handleHeroIframeLoad}
              style={{ backgroundColor: "transparent" }}
              className="h-full w-full scale-[1.02] border-0 bg-transparent"
            />
          </div>
        )}

        {/* Layer 2: Balanced radial scrim + bottom fade into #060010 */}
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0"
          style={{
            background:
              "radial-gradient(ellipse 72% 58% at 50% 42%, rgba(6,0,16,0.34) 0%, rgba(6,0,16,0.72) 72%, #060010 100%)",
          }}
        />
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-x-0 bottom-0 h-44 bg-gradient-to-t from-[#060010] via-[#060010]/75 to-transparent"
        />

        {/* Layer 3: Hero Content */}
        <div className="relative z-10 mx-auto flex max-w-4xl flex-col items-center px-5 py-20 text-center sm:px-6 sm:py-24">
          <Link
            href={firstComponentHref}
            className="group inline-flex max-w-full flex-wrap items-center justify-center gap-2 rounded-full border border-[#271E37] bg-[#0D0716]/85 px-3.5 py-1.5 text-[11.5px] font-medium text-[#ECECEF] backdrop-blur-md transition hover:border-[#B497CF]/45 sm:px-4 sm:text-[12.5px]"
          >
            <span className="rounded-full bg-[#5227FF] px-2 py-0.5 font-mono text-[10px] font-bold uppercase tracking-wider text-white">
              Local Vault
            </span>
            <span>{items.length} Official React Bits · 100% Offline Interactive</span>
            <ArrowRight className="h-3.5 w-3.5 shrink-0 text-[#B497CF] transition group-hover:translate-x-0.5" />
          </Link>

          <h1 className="rb-headline-gradient mt-7 text-4xl font-extrabold leading-[1.06] tracking-[-0.035em] sm:text-6xl sm:leading-[1.04] lg:text-[74px]">
            React Components
            <br />
            For Creative Developers
          </h1>

          <p className="mt-5 max-w-2xl text-[15px] leading-relaxed text-[#B497CF] sm:mt-6 sm:text-[18px]">
            Highly customizable animated UI components, kinetic typography, micro-interactions, and
            WebGL shader backgrounds — ready to preview, customize, and drop straight into your
            React &amp; Tailwind projects.
          </p>

          <div className="mt-8 flex flex-wrap items-center justify-center gap-3 sm:mt-9 sm:gap-3.5">
            <a
              href="#directory"
              onClick={(e) => {
                e.preventDefault();
                scrollToDirectory("all");
              }}
              className="inline-flex h-11 items-center gap-2 rounded-full bg-[#5227FF] px-6 text-[14px] font-semibold text-white shadow-[0_0_32px_rgba(82,39,255,0.55)] transition hover:bg-[#623BFF] sm:h-12 sm:px-7 sm:text-[14.5px]"
            >
              Browse Components
              <ArrowRight className="h-4 w-4" />
            </a>
            <a
              href="#directory"
              onClick={(e) => {
                e.preventDefault();
                scrollToDirectory("backgrounds");
              }}
              className="inline-flex h-11 items-center gap-2 rounded-full border border-[#271E37] bg-[#0D0716]/85 px-6 text-[14px] font-semibold text-[#ECECEF] backdrop-blur-md transition hover:border-[#B497CF]/40 hover:bg-[#130B20] sm:h-12 sm:px-7 sm:text-[14.5px]"
            >
              <Sparkles className="h-4 w-4 text-[#B84DFF]" />
              Explore Backgrounds
            </a>
          </div>

          {heroPresets.length > 1 && (
            <div
              role="group"
              aria-label="Hero background preset"
              className="mt-10 inline-flex items-center gap-1 rounded-full border border-[#271E37] bg-[#0D0716]/75 p-1 backdrop-blur-md"
            >
              <span className="px-2.5 font-mono text-[10px] font-semibold uppercase tracking-[0.12em] text-[#9E95B0]">
                Stage
              </span>
              {heroPresets.map((preset) => {
                const active = activeHeroBg?.id === preset.id;
                return (
                  <button
                    key={preset.id}
                    type="button"
                    aria-pressed={active}
                    onClick={() => setSelectedHeroId(preset.id)}
                    className={`rounded-full px-3 py-1 font-mono text-[11px] font-medium transition ${
                      active
                        ? "bg-[#5227FF] text-white shadow-[0_0_16px_rgba(82,39,255,0.45)]"
                        : "text-[#B497CF] hover:bg-[#1A1128] hover:text-white"
                    }`}
                  >
                    {preset.title}
                  </button>
                );
              })}
            </div>
          )}
        </div>
      </section>

      {/* STATS STRIP */}
      <section className="border-b border-[#271E37] bg-[#06040D]">
        <div className="mx-auto grid max-w-[1440px] grid-cols-2 sm:grid-cols-4">
          {[
            { value: String(items.length), label: "Interactive Components" },
            { value: String(RB_CATEGORY_ORDER.length), label: "Curated Categories" },
            { value: "TS + JS", label: "Auto-Transpiled Variants" },
            { value: "100%", label: "Local Offline Sandbox" },
          ].map((stat, idx) => (
            <div
              key={stat.label}
              className={`border-[#271E37] px-5 py-6 text-center sm:px-6 sm:py-7 ${
                idx < 2 ? "border-b sm:border-b-0" : ""
              } ${idx % 2 === 0 ? "border-r" : ""} ${idx === 1 ? "sm:border-r" : ""}`}
            >
              <div className="font-mono text-2xl font-bold tracking-tight text-white sm:text-3xl">
                {stat.value}
              </div>
              <div className="mt-1 text-[12px] font-medium text-[#9E95B0] sm:text-[12.5px]">
                {stat.label}
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* INTERACTIVE SHOWCASE BENTO */}
      <section className="mx-auto max-w-[1440px] px-4 py-20 sm:px-6">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <span className="font-mono text-[11.5px] font-semibold uppercase tracking-[0.14em] text-[#B84DFF]">
              Live Showcase
            </span>
            <h2 className="mt-2 text-3xl font-bold tracking-[-0.03em] text-white sm:text-4xl">
              Hover or tap any card to run it live
            </h2>
          </div>
          <Link
            href={firstComponentHref}
            className="inline-flex items-center gap-1.5 text-[13.5px] font-semibold text-[#B497CF] transition hover:text-white"
          >
            Open interactive docs <ArrowRight className="h-4 w-4" />
          </Link>
        </div>

        <div className="mt-8 grid grid-cols-1 gap-5 md:grid-cols-6">
          {featured.map((item, idx) => {
            const spanClass = getBentoSpanClass(idx, featured.length);
            const isActive = activeLiveId === item.id;
            const isLoaded = Boolean(loadedLiveIds[item.id]);
            const showThumb = Boolean(item.thumbnail_url) && !failedThumbs[item.id];
            const meta = RB_CATEGORY_META[item.category];

            return (
              <div
                key={item.id}
                onMouseEnter={() => handleCardMouseEnter(item.id)}
                onMouseLeave={() => handleCardMouseLeave(item.id)}
                className={`group relative flex flex-col overflow-hidden rounded-2xl border border-[#271E37] bg-[#0D0716] transition duration-300 hover:border-[#B497CF]/40 ${spanClass}`}
              >
                <div className="relative h-[240px] w-full overflow-hidden bg-[#06040D] sm:h-[270px] md:h-[290px]">
                  <div className="absolute inset-0">
                    {showThumb ? (
                      <img
                        src={item.thumbnail_url}
                        alt={item.title}
                        loading="lazy"
                        onError={() => markThumbFailed(item.id)}
                        className="h-full w-full object-cover object-center transition duration-500 group-hover:scale-[1.03]"
                      />
                    ) : (
                      <RbCardPreview item={item} accent={meta.accent} />
                    )}
                  </div>

                  {isActive && (
                    <>
                      {!isLoaded && (
                        <div className="rb-shimmer pointer-events-none absolute inset-0 z-10 flex items-center justify-center bg-[#060010]/55 backdrop-blur-[2px]">
                          <span className="inline-flex items-center gap-2 rounded-full border border-[#B497CF]/35 bg-[#060010]/85 px-3 py-1.5 font-mono text-[11px] font-medium text-[#ECECEF]">
                            <Loader2 className="h-3.5 w-3.5 animate-spin text-[#B84DFF]" />
                            Booting live preview...
                          </span>
                        </div>
                      )}
                      <iframe
                        src={item.preview_url}
                        title={item.title}
                        sandbox="allow-scripts allow-same-origin"
                        onLoad={() =>
                          setLoadedLiveIds((prev) =>
                            prev[item.id] ? prev : { ...prev, [item.id]: true }
                          )
                        }
                        className={`absolute inset-0 z-20 h-full w-full border-0 bg-[#06040D] transition-opacity duration-300 ${
                          isLoaded ? "opacity-100" : "opacity-0"
                        }`}
                      />
                    </>
                  )}

                  <div className="pointer-events-none absolute left-3.5 top-3.5 z-30 inline-flex items-center gap-1.5 rounded-full border border-[#271E37] bg-[#060010]/85 px-2.5 py-1 font-mono text-[10.5px] font-medium text-[#B497CF] backdrop-blur-md">
                    <span
                      className="h-1.5 w-1.5 rounded-full"
                      style={{ backgroundColor: meta.accent }}
                    />
                    {meta.label}
                  </div>

                  <button
                    type="button"
                    onClick={(e) => {
                      e.preventDefault();
                      e.stopPropagation();
                      toggleLive(item.id);
                    }}
                    aria-pressed={isActive}
                    aria-label={
                      isActive
                        ? `Stop live preview for ${item.title}`
                        : `Play live preview for ${item.title}`
                    }
                    className="absolute bottom-3.5 right-3.5 z-30 inline-flex items-center gap-1.5 rounded-full border border-[#271E37] bg-[#060010]/85 px-3 py-1.5 font-mono text-[10.5px] font-medium text-white backdrop-blur-md transition hover:border-[#B497CF]/50 hover:bg-[#1A1128] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#5227FF]"
                  >
                    {isActive ? (
                      <>
                        <Square className="h-2.5 w-2.5 fill-current text-[#B84DFF]" /> Stop Live
                      </>
                    ) : (
                      <>
                        <Play className="h-3 w-3 text-[#B84DFF]" /> Live Preview
                      </>
                    )}
                  </button>
                </div>

                <Link
                  href={`/reactbits/${item.category}/${item.slug}`}
                  className="flex items-center justify-between gap-4 border-t border-[#271E37] px-5 py-4 transition hover:bg-[#130B20]"
                >
                  <div className="min-w-0">
                    <h3 className="truncate text-[16px] font-bold text-white">{item.title}</h3>
                    <p className="mt-0.5 truncate text-[12.5px] text-[#9E95B0]">
                      {item.description}
                    </p>
                  </div>
                  <span className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-full border border-[#271E37] bg-[#060010] text-[#B497CF] transition group-hover:border-[#5227FF] group-hover:bg-[#5227FF] group-hover:text-white">
                    <ArrowRight className="h-3.5 w-3.5" />
                  </span>
                </Link>
              </div>
            );
          })}
        </div>
      </section>

      {/* FULL COMPONENT DIRECTORY */}
      <section
        id="directory"
        className="scroll-mt-16 border-t border-[#271E37] bg-[#06040D]/70 py-20"
      >
        <div className="mx-auto max-w-[1440px] px-4 sm:px-6">
          <div className="flex flex-wrap items-end justify-between gap-4">
            <div>
              <span className="font-mono text-[11.5px] font-semibold uppercase tracking-[0.14em] text-[#B84DFF]">
                Component Directory
              </span>
              <h2 className="mt-2 text-3xl font-bold tracking-[-0.03em] text-white sm:text-4xl">
                All {items.length} React Bits
              </h2>
            </div>

            <div className="relative w-full max-w-sm">
              <Search className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-[#9E95B0]" />
              <input
                type="search"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Filter by name, description, or pkg (gsap, ogl)..."
                className="h-10 w-full rounded-full border border-[#271E37] bg-[#0D0716] pl-10 pr-9 text-[13px] text-white outline-none transition placeholder:text-[#9E95B0]/70 focus:border-[#5227FF]"
              />
              {query && (
                <button
                  type="button"
                  aria-label="Clear search"
                  onClick={() => setQuery("")}
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-[#9E95B0] hover:text-white"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              )}
            </div>
          </div>

          <div className="mt-6 flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => setActiveCat("all")}
              className={`rounded-full border px-4 py-1.5 text-[13px] font-semibold transition ${
                activeCat === "all"
                  ? "border-[#5227FF] bg-[#5227FF] text-white shadow-[0_0_20px_rgba(82,39,255,0.4)]"
                  : "border-[#271E37] bg-[#0D0716] text-[#9E95B0] hover:border-[#B497CF]/35 hover:text-white"
              }`}
            >
              All <span className="ml-1 font-mono text-[11px] opacity-80">{items.length}</span>
            </button>
            {RB_CATEGORY_ORDER.map((cat) => {
              const meta = RB_CATEGORY_META[cat];
              const active = activeCat === cat;
              return (
                <button
                  key={cat}
                  type="button"
                  onClick={() => setActiveCat(cat)}
                  className={`rounded-full border px-4 py-1.5 text-[13px] font-semibold transition ${
                    active
                      ? "border-[#5227FF] bg-[#5227FF] text-white shadow-[0_0_20px_rgba(82,39,255,0.4)]"
                      : "border-[#271E37] bg-[#0D0716] text-[#9E95B0] hover:border-[#B497CF]/35 hover:text-white"
                  }`}
                >
                  {meta.label}{" "}
                  <span className="ml-1 font-mono text-[11px] opacity-80">{counts[cat]}</span>
                </button>
              );
            })}
          </div>

          {filteredItems.length === 0 ? (
            <div className="mt-12 rounded-2xl border border-dashed border-[#271E37] bg-[#0D0716] py-16 text-center text-[#9E95B0]">
              No components matched &ldquo;{query}&rdquo;.
            </div>
          ) : (
            <div className="mt-8 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
              {filteredItems.map((item) => {
                const meta = RB_CATEGORY_META[item.category];
                const showThumb = Boolean(item.thumbnail_url) && !failedThumbs[item.id];
                return (
                  <Link
                    key={item.id}
                    href={`/reactbits/${item.category}/${item.slug}`}
                    className="group flex flex-col overflow-hidden rounded-2xl border border-[#271E37] bg-[#0D0716] transition duration-200 hover:-translate-y-0.5 hover:border-[#B497CF]/40 hover:bg-[#130B20]"
                  >
                    <div className="relative aspect-[16/10] w-full overflow-hidden border-b border-[#271E37] bg-[#06040D]">
                      {showThumb ? (
                        <img
                          src={item.thumbnail_url}
                          alt={item.title}
                          loading="lazy"
                          onError={() => markThumbFailed(item.id)}
                          className="h-full w-full object-cover object-top transition duration-300 group-hover:scale-105"
                        />
                      ) : (
                        <RbCardPreview item={item} accent={meta.accent} compact />
                      )}
                      <span className="absolute right-2.5 top-2.5 rounded-full border border-[#271E37] bg-[#060010]/85 px-2 py-0.5 font-mono text-[10px] text-[#B497CF] backdrop-blur-sm">
                        {meta.shortLabel}
                      </span>
                    </div>

                    <div className="flex flex-1 flex-col justify-between p-4">
                      <div>
                        <div className="flex items-center justify-between gap-2">
                          <h3 className="truncate text-[15px] font-bold text-white group-hover:text-[#E2D4F8]">
                            {item.title}
                          </h3>
                          <span className="font-mono text-[10.5px] text-[#9E95B0]">
                            {item.line_count}L
                          </span>
                        </div>
                        {item.description && (
                          <p className="mt-1.5 line-clamp-2 text-[12.5px] leading-relaxed text-[#9E95B0]">
                            {item.description}
                          </p>
                        )}
                      </div>

                      <div className="mt-3 flex items-center justify-between border-t border-[#271E37]/70 pt-3 font-mono text-[10.5px] text-[#9E95B0]">
                        <span className="inline-flex items-center gap-1">
                          <Code2 className="h-3 w-3 text-[#B84DFF]" />
                          TS / JS
                        </span>
                        <span className="inline-flex items-center gap-1 text-[#B497CF] group-hover:text-white">
                          <Terminal className="h-3 w-3" /> Open Playground
                        </span>
                      </div>
                    </div>
                  </Link>
                );
              })}
            </div>
          )}
        </div>
      </section>

      {/* FOOTER */}
      <footer className="border-t border-[#271E37] bg-[#060010] py-10">
        <div className="mx-auto flex max-w-[1440px] flex-wrap items-center justify-between gap-4 px-4 text-[12.5px] text-[#9E95B0] sm:px-6">
          <div className="flex items-center gap-2">
            <Sparkles className="h-4 w-4 text-[#5227FF]" />
            <span className="font-semibold text-white">React Bits Vault</span>
            <span>· Embedded inside Asset Studio · {items.length} local components</span>
          </div>
          <Link href="/explore" className="font-medium text-[#B497CF] hover:text-white">
            ← Return to Asset Studio Catalog
          </Link>
        </div>
      </footer>
    </main>
  );
}
