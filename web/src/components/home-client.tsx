"use client";

import {
  AnimatePresence,
  motion,
  useInView,
  useScroll,
  useSpring,
  useTransform,
} from "framer-motion";
import {
  ArrowRight,
  ArrowUpRight,
  Check,
  CheckCircle2,
  Code2,
  Copy,
  Layers,
  ShieldCheck,
  Sparkles,
  Star,
  Terminal,
  Zap,
} from "lucide-react";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { formatCount, labelOf, ownerOf } from "@/lib/catalog";
import type { LiveStats } from "@/lib/live-manifest";
import type { CatalogComponent, CatalogManifest } from "@/lib/types";
import { ComponentThumbnail } from "./component-thumbnail";
import { HeroIsometricShadow } from "./hero-isometric-shadow";
import {
  AiChatDemo,
  CommandDemo,
  DashboardDemo,
  DockDemo,
  ShaderDemo,
} from "./live-demos";

type HeroTheme = "white" | "yellow" | "sky" | "black";

export interface MarqueeRepo {
  id: string;
  repo: string;
  stars: number;
}

const SPRING_EASE = [0.22, 1, 0.36, 1] as const;

const HERO_SWATCHES: { id: HeroTheme; label: string; color: string }[] = [
  { id: "yellow", label: "Studio Yellow", color: "#fde047" },
  { id: "black", label: "Obsidian Ink", color: "#0a0a0a" },
  { id: "sky", label: "Sky Blue", color: "#7dd3fc" },
  { id: "white", label: "Studio Paper", color: "#ffffff" },
];

const HERO_DEMOS = [
  { id: "analytics", label: "Analytics", Demo: DashboardDemo },
  { id: "ai", label: "AI Chat", Demo: AiChatDemo },
  { id: "cmd", label: "Command", Demo: CommandDemo },
] as const;

const SHOWCASE_TABS = [
  {
    id: "dashboard",
    num: "01",
    title: "Data & Analytics Blocks",
    desc: "Revenue charts, KPI cards, live metric bars, and dense operational tables verified in isolated Vite.",
    cli: "npx shadcn@latest add card chart badge",
    tag: "DASHBOARD",
    Demo: DashboardDemo,
  },
  {
    id: "ai-chat",
    num: "02",
    title: "AI Chat & Streaming UI",
    desc: "Prompt composers, assistant message streams, tool-call cards, and token-aware input shells ready to drop in.",
    cli: "npm install framer-motion lucide-react",
    tag: "AI-CHAT",
    Demo: AiChatDemo,
  },
  {
    id: "command",
    num: "03",
    title: "Command Palettes & Nav",
    desc: "Keyboard-first Cmd+K search dialogs, responsive sidebars, floating docks, and spring-animated tab rails.",
    cli: "npx shadcn@latest add https://shieldcn.dev/r/sidebar.json",
    tag: "COMMAND",
    Demo: CommandDemo,
  },
  {
    id: "motion",
    num: "04",
    title: "Spring Motion & Docks",
    desc: "Tactile macOS-style magnification docks, cursor spotlights, scroll reveals, and physics-backed micro-interactions.",
    cli: "npm install motion framer-motion lucide-react",
    tag: "MOTION",
    Demo: DockDemo,
  },
  {
    id: "shader",
    num: "05",
    title: "3D, Shaders & Pricing",
    desc: "Aurora backgrounds, WebGL-ready surfaces, interactive pricing cards, and conversion-focused SaaS layouts.",
    cli: "npm install clsx tailwind-merge framer-motion",
    tag: "3D / SHADER",
    Demo: ShaderDemo,
  },
];

const WORKFLOW_STEPS = [
  {
    num: "01",
    title: "Discover by product group",
    desc: "Filter 65 fine-grained categories across Marketing, Data & Apps, Navigation, Forms, Motion & 3D, and Foundation.",
    code: "asset-studio explore --category dashboard --tier pro",
  },
  {
    num: "02",
    title: "Inspect verified builds & code",
    desc: "Every component links to its source repo, license badge, npm dependency list, and isolated Vite render status.",
    code: "✓ Vite compile PASS · DOM nodes verified · MIT",
  },
  {
    num: "03",
    title: "Install in one command",
    desc: "Copy ready-to-run shadcn registry commands or raw TSX straight into your Next.js, Vite, or Remix codebase.",
    code: "npx shadcn@latest add card chart badge",
  },
];

const VALUE_PILLARS = [
  {
    icon: CheckCircle2,
    title: "Isolated Vite-Verified",
    desc: "Broken compile errors, empty renders, and timeouts are quarantined out of your verified feed automatically.",
    accent: "#86efac",
  },
  {
    icon: Layers,
    title: "AST-Classified Taxonomy",
    desc: "Coarse UI dumps are split cleanly into 65 practical categories across 8 product groups with zero duplicate records.",
    accent: "#d7b261",
  },
  {
    icon: Code2,
    title: "1-Click CLI & Clean TSX",
    desc: "Drop in shadcn registry commands or copy readable, typed TSX with upstream dependencies listed clearly.",
    accent: "#7baac6",
  },
  {
    icon: ShieldCheck,
    title: "Permissive Licensing",
    desc: "Strictly filtered for MIT and Apache-2.0 repositories with full repo attribution, stars, and author avatars.",
    accent: "#f8fafc",
  },
];

function AnimatedNumber({ target }: { target: number }) {
  const ref = useRef<HTMLSpanElement>(null);
  const inView = useInView(ref, { once: true, amount: 0.4 });
  const [val, setVal] = useState(0);

  useEffect(() => {
    if (!inView) return;
    const fromVal = val;
    if (fromVal === target) return;
    const duration = fromVal === 0 ? 900 : 450;
    const start = performance.now();
    let raf = 0;
    const tick = (now: number) => {
      const p = Math.min(1, (now - start) / duration);
      const eased = 1 - Math.pow(1 - p, 3);
      setVal(Math.round(fromVal + (target - fromVal) * eased));
      if (p < 1) raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [inView, target]);

  return <span ref={ref}>{val.toLocaleString()}</span>;
}

const staggerContainer = {
  hidden: { opacity: 0 },
  show: {
    opacity: 1,
    transition: { staggerChildren: 0.08, delayChildren: 0.05 },
  },
};

const staggerItem = {
  hidden: { opacity: 0, y: 24, scale: 0.975 },
  show: {
    opacity: 1,
    y: 0,
    scale: 1,
    transition: { duration: 0.52, ease: SPRING_EASE },
  },
};

export function HomeClient({
  manifest,
  liveStats,
  topRepos,
  featuredPro,
  curatedShowcase,
  galleryWall = [],
  verifiedCategories = {},
}: {
  manifest: CatalogManifest;
  liveStats: LiveStats | null;
  topRepos: MarqueeRepo[];
  featuredPro: CatalogComponent[];
  curatedShowcase?: CatalogComponent[];
  galleryWall?: CatalogComponent[];
  verifiedCategories?: Record<string, number>;
}) {
  const [heroTheme, setHeroTheme] = useState<HeroTheme>("yellow");
  const [heroDemoIdx, setHeroDemoIdx] = useState(0);
  const [isoPressed, setIsoPressed] = useState(false);
  const [activeTab, setActiveTab] = useState(0);
  const [tabPaused, setTabPaused] = useState(false);
  const [toast, setToast] = useState<string | null>(null);

  const [liveVerified, setLiveVerified] = useState(manifest.verified_count);
  const [liveTested, setLiveTested] = useState(liveStats?.total_tested ?? manifest.verified_count);
  const [livePass, setLivePass] = useState(liveStats?.pass_count ?? manifest.verified_count);
  const [liveTiers, setLiveTiers] = useState<Record<string, number>>(
    liveStats?.visual_pass_by_tier ?? {}
  );

  useEffect(() => {
    const poll = async () => {
      if (document.hidden) return;
      try {
        const res = await fetch("/api/stats", { cache: "no-store" });
        if (!res.ok) return;
        const data = await res.json();
        if (typeof data.verified_count === "number") setLiveVerified(data.verified_count);
        if (typeof data.total_tested === "number") setLiveTested(data.total_tested);
        if (typeof data.pass_count === "number") setLivePass(data.pass_count);
        if (data.visual_pass_by_tier) setLiveTiers(data.visual_pass_by_tier);
      } catch {
        // silent retry
      }
    };
    const onVisibility = () => {
      if (!document.hidden) poll();
    };
    const id = setInterval(poll, 10000);
    document.addEventListener("visibilitychange", onVisibility);
    return () => {
      clearInterval(id);
      document.removeEventListener("visibilitychange", onVisibility);
    };
  }, []);

  const heroRef = useRef<HTMLElement>(null);
  const { scrollYProgress } = useScroll();
  const smoothProgress = useSpring(scrollYProgress, {
    stiffness: 220,
    damping: 32,
    restDelta: 0.001,
  });

  const { scrollYProgress: heroScroll } = useScroll({
    target: heroRef,
    offset: ["start start", "end start"],
  });
  const isoY = useTransform(heroScroll, [0, 1], [0, -36]);
  const isoRotate = useTransform(heroScroll, [0, 1], [0, -2]);
  const badgeLeftY = useTransform(heroScroll, [0, 1], [0, -54]);
  const badgeRightY = useTransform(heroScroll, [0, 1], [0, -22]);
  const plateOffset = useTransform(heroScroll, [0, 1], [0, 10]);

  useEffect(() => {
    if (tabPaused) return;
    const t = setInterval(() => {
      if (!document.hidden) {
        setActiveTab((prev) => (prev + 1) % SHOWCASE_TABS.length);
      }
    }, 5200);
    return () => clearInterval(t);
  }, [tabPaused]);

  const copyText = (text: string, label = "Copied command to clipboard") => {
    navigator.clipboard?.writeText(text).catch(() => {});
    setToast(label);
    setTimeout(() => setToast((cur) => (cur === label ? null : cur)), 2200);
  };

  const handleSpotlightMove = (e: React.MouseEvent<HTMLElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    e.currentTarget.style.setProperty("--mx", `${e.clientX - rect.left}px`);
    e.currentTarget.style.setProperty("--my", `${e.clientY - rect.top}px`);
  };

  const ActiveHeroDemo = HERO_DEMOS[heroDemoIdx].Demo;
  const ActiveDemo = SHOWCASE_TABS[activeTab].Demo;
  const totalTested = liveTested;
  const passCount = livePass;
  const passRate = totalTested > 0 ? Math.round((passCount / totalTested) * 100) : 0;
  const visualRate = totalTested > 0 ? Math.round((liveVerified / totalTested) * 100) : 0;
  const proCount = liveTiers.pro ?? 0;
  const plusCount = liveTiers.plus ?? 0;
  const stdCount = liveTiers.std ?? 0;

  const topStacks = Object.entries(manifest.stack_tags || {})
    .sort((a, b) => b[1] - a[1])
    .slice(0, 8);

  const groupSummaries = manifest.category_groups.map(([groupName, cats]) => {
    const count = cats.reduce((acc, c) => acc + (manifest.categories[c] || 0), 0);
    return { name: groupName, catCount: cats.length, total: count, firstCat: cats[0] || "" };
  });

  const heroWordsLine1 = ["UI,", "motion", "&", "3D"];
  const heroWordsLine2 = ["built", "to", "ship."];

  return (
    <main className="min-h-screen bg-white text-slate-950">
      {/* Top Scroll Progress Rail */}
      <motion.div
        style={{ scaleX: smoothProgress, transformOrigin: "0% 50%" }}
        className="fixed left-0 right-0 top-0 z-50 h-[3px] bg-gradient-to-r from-[#d7b261] via-[#7baac6] to-[#2563eb]"
      />

      {/* 1. SIGNATURE HERO — Multi-Layer Interactive Studio Stack */}
      <section
        ref={heroRef}
        className="hero-theme-wrap relative overflow-hidden border-b border-slate-900/12"
        data-theme={heroTheme}
      >
        {/* Ambient radial accents */}
        <div className="pointer-events-none absolute -top-24 left-1/4 h-72 w-72 rounded-full bg-[#edf2f5]/25 blur-3xl" />
        <div className="pointer-events-none absolute bottom-0 right-1/4 h-72 w-72 rounded-full bg-[#f4efe3]/20 blur-3xl" />
        <div
          className="pointer-events-none absolute inset-0"
          style={{ background: "var(--hero-scrim)" }}
        />
        <HeroIsometricShadow theme={heroTheme} />

        <div className="relative z-10 mx-auto max-w-7xl px-4 pb-16 pt-11 sm:px-6 lg:pb-24 lg:pt-14">
          <motion.div
            initial={{ opacity: 0, y: -12 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.45, ease: SPRING_EASE }}
            className="mb-10 flex flex-wrap items-center justify-between gap-4"
          >
            <div className="inline-flex items-center gap-2.5 rounded-full border border-slate-900/15 bg-white px-3.5 py-1.5 text-[12px] font-semibold text-slate-950 studio-shadow-sm">
              <span className="relative flex h-2.5 w-2.5">
                <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400 opacity-75" />
                <span className="relative inline-flex h-2.5 w-2.5 rounded-full bg-emerald-500" />
              </span>
              <span className="font-mono">
                {manifest.total_components.toLocaleString()} indexed
              </span>
              <span className="text-slate-300">·</span>
              <span className="font-mono text-[#0284c7]">
                {liveVerified.toLocaleString()} Vite-verified
              </span>
            </div>

            <div className="flex items-center gap-2 rounded-full border border-slate-900/15 bg-white/95 px-3 py-1.5 studio-shadow-sm">
              <span className="mr-1 font-mono text-[10.5px] font-semibold uppercase tracking-wider text-slate-500">
                Theme
              </span>
              {HERO_SWATCHES.map((s) => (
                <motion.button
                  key={s.id}
                  type="button"
                  whileHover={{ scale: 1.18 }}
                  whileTap={{ scale: 0.92 }}
                  onClick={() => setHeroTheme(s.id)}
                  title={`${s.label} palette`}
                  className={`h-5 w-5 rounded-full border ${
                    heroTheme === s.id
                      ? "scale-115 border-slate-950 ring-2 ring-slate-950/30"
                      : "border-slate-400"
                  }`}
                  style={{ backgroundColor: s.color }}
                  aria-label={`Switch hero theme to ${s.label}`}
                />
              ))}
            </div>
          </motion.div>

          <div className="grid items-center gap-12 lg:grid-cols-12">
            <div className="lg:col-span-6">
              <h1
                className="font-heading text-[clamp(2.8rem,5.8vw,5rem)] font-extrabold leading-[1.01] tracking-[-0.045em]"
                style={{ color: "var(--hero-fg)" }}
              >
                <span className="inline-flex flex-wrap gap-x-[0.24em]">
                  {heroWordsLine1.map((word, i) => (
                    <span key={word} className="inline-block overflow-hidden pb-1">
                      <motion.span
                        initial={{ y: "115%", opacity: 0 }}
                        animate={{ y: "0%", opacity: 1 }}
                        transition={{ duration: 0.62, delay: i * 0.06, ease: SPRING_EASE }}
                        className="inline-block"
                      >
                        {word}
                      </motion.span>
                    </span>
                  ))}
                </span>
                <br />
                <span
                  className={`inline-flex flex-wrap gap-x-[0.24em] ${
                    heroTheme === "sky"
                      ? "underline decoration-[#d7b261] decoration-[6px] underline-offset-[8px]"
                      : ""
                  }`}
                  style={{ color: "var(--hero-accent)" }}
                >
                  {heroWordsLine2.map((word, i) => (
                    <span key={word} className="inline-block overflow-hidden pb-1">
                      <motion.span
                        initial={{ y: "115%", opacity: 0 }}
                        animate={{ y: "0%", opacity: 1 }}
                        transition={{ duration: 0.62, delay: 0.24 + i * 0.07, ease: SPRING_EASE }}
                        className="inline-block"
                      >
                        {word}
                      </motion.span>
                    </span>
                  ))}
                </span>
              </h1>

              <motion.p
                initial={{ opacity: 0, y: 18 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.55, delay: 0.36, ease: SPRING_EASE }}
                className="mt-5 max-w-lg text-[16.5px] leading-relaxed sm:text-[18px]"
                style={{ color: "var(--hero-sub)" }}
              >
                Curated from{" "}
                <strong className="font-semibold">
                  {manifest.unique_repos.toLocaleString()} MIT &amp; Apache-2.0
                </strong>{" "}
                repos. Classified into 65 practical categories, Vite-tested in isolation, and
                installable with a single CLI command.
              </motion.p>

              <motion.div
                initial={{ opacity: 0, y: 16 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.55, delay: 0.44, ease: SPRING_EASE }}
                className="mt-8 flex flex-wrap items-center gap-3.5"
              >
                <Link
                  href="/explore"
                  onMouseMove={handleSpotlightMove}
                  className={`spotlight-cta inline-flex h-12 items-center gap-2 rounded-xl border px-6 text-[14.5px] font-bold transition hover:-translate-y-0.5 ${
                    heroTheme === "black"
                      ? "border-[#d7b261]/40 bg-[#f4efe3] text-slate-950 hover:bg-[#f4efe3]"
                      : "border-slate-900 bg-slate-950 text-white studio-shadow hover:bg-slate-800"
                  }`}
                >
                  Explore Gallery
                  <ArrowRight
                    className={`h-4 w-4 ${
                      heroTheme === "black" ? "text-slate-950" : "text-[#d7b261]"
                    }`}
                  />
                </Link>
                <Link
                  href="/categories"
                  className={`inline-flex h-12 items-center gap-2 rounded-xl border px-5 text-[14.5px] font-bold transition hover:-translate-y-0.5 ${
                    heroTheme === "black"
                      ? "border-white/25 bg-white/10 text-white hover:border-[#d7b261]/40 hover:bg-[#f4efe3] hover:text-slate-950"
                      : "border-slate-900 bg-white text-slate-950 studio-shadow-sm hover:bg-[#f4efe3]"
                  }`}
                >
                  65 Categories
                  <ArrowUpRight className="h-4 w-4" />
                </Link>
              </motion.div>

              <motion.div
                initial={{ opacity: 0, y: 14 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.5, delay: 0.52, ease: SPRING_EASE }}
                className={`mt-7 inline-flex max-w-full items-center gap-3 rounded-xl border px-4 py-2.5 text-white ${
                  heroTheme === "black"
                    ? "border-white/20 bg-white/5"
                    : "border-slate-900 bg-[#141413] studio-shadow-sm"
                }`}
              >
                <Terminal className="h-4 w-4 shrink-0 text-[#d7b261]" />
                <code className="truncate font-mono text-[12.5px] text-slate-200">
                  npx shadcn@latest add card chart badge
                </code>
                <button
                  type="button"
                  onClick={() =>
                    copyText(
                      "npx shadcn@latest add card chart badge",
                      "CLI install command copied!"
                    )
                  }
                  className="inline-flex shrink-0 items-center gap-1 rounded-md border border-white/15 bg-white/10 px-2.5 py-1 font-mono text-[11px] font-semibold text-white transition hover:bg-[#f4efe3] hover:text-slate-950"
                >
                  <Copy className="h-3 w-3" /> Copy
                </button>
              </motion.div>
            </div>

            {/* Clean White Swiss Neo-Brutalist Hero Interactive Preview Card with 3D Stacked Plates */}
            <motion.div
              className="relative lg:col-span-6"
              style={{ y: isoY, rotate: isoRotate }}
            >
              <motion.div
                initial={{ opacity: 0, scale: 0.94, y: 24 }}
                animate={{ opacity: 1, scale: 1, y: 0 }}
                transition={{ duration: 0.65, delay: 0.14, ease: SPRING_EASE }}
                className="relative mx-auto max-w-lg select-none"
                onMouseDown={() => setIsoPressed(true)}
                onMouseUp={() => setIsoPressed(false)}
                onMouseLeave={() => setIsoPressed(false)}
              >
                {/* 3D Stacked Depth Plates — crisp white sheets with bold black architectural lines */}
                <motion.div
                  style={{ x: plateOffset, y: plateOffset }}
                  className="absolute -bottom-3 -right-3 h-full w-full rounded-2xl border-2 border-slate-950 bg-white shadow-[3px_3px_0px_#0a0a0a]"
                />
                <div className="absolute -bottom-1.5 -right-1.5 h-full w-full rounded-2xl border-2 border-slate-950 bg-slate-50" />

                <motion.div
                  animate={isoPressed ? { y: 6, x: 6 } : { y: 0, x: 0 }}
                  transition={{ type: "spring", stiffness: 450, damping: 28 }}
                  className="relative rounded-2xl border-2 border-slate-900 bg-white p-5 text-slate-950"
                >
                  {/* Card Header — matches /categories header bar */}
                  <div className="mb-4 flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 pb-3">
                    <div className="flex items-center gap-2">
                      <h2 className="font-heading text-[16px] font-extrabold text-slate-950">
                        Live Sandbox
                      </h2>
                      <span className="rounded border border-slate-900 bg-[#fde047] px-2 py-0.5 font-mono text-[10.5px] font-bold text-slate-950">
                        PRO · {proCount.toLocaleString()}
                      </span>
                    </div>

                    <div className="flex items-center gap-1.5">
                      {HERO_DEMOS.map((d, idx) => (
                        <button
                          key={d.id}
                          type="button"
                          onMouseDown={(e) => e.stopPropagation()}
                          onClick={(e) => {
                            e.stopPropagation();
                            setHeroDemoIdx(idx);
                          }}
                          className={`rounded-lg border px-2.5 py-1 text-[11.5px] font-semibold transition ${
                            heroDemoIdx === idx
                              ? "border-slate-900 bg-[#fde047] text-slate-950"
                              : "border-slate-200 bg-slate-50 text-slate-700 hover:border-slate-900 hover:bg-[#7dd3fc] hover:text-slate-950"
                          }`}
                        >
                          {d.label}
                        </button>
                      ))}
                    </div>
                  </div>

                  {/* Inner Clean Light Preview Canvas */}
                  <div className="relative h-64 overflow-hidden rounded-xl border border-slate-200 bg-slate-50">
                    <AnimatePresence mode="wait">
                      <motion.div
                        key={HERO_DEMOS[heroDemoIdx].id}
                        initial={{ opacity: 0, y: 6 }}
                        animate={{ opacity: 1, y: 0 }}
                        exit={{ opacity: 0, y: -6 }}
                        transition={{ duration: 0.22, ease: SPRING_EASE }}
                        className="h-full w-full"
                      >
                        <ActiveHeroDemo light />
                      </motion.div>
                    </AnimatePresence>
                  </div>

                  {/* Card Footer — crisp /categories pill styling */}
                  <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-slate-200 pt-3">
                    <span className="inline-flex items-center gap-1.5 text-[12px] font-semibold text-emerald-700">
                      <Check className="h-3.5 w-3.5" /> Live interactive preview
                    </span>
                    <div className="flex items-center gap-1.5">
                      <span className="rounded border border-slate-900 bg-[#7dd3fc] px-2 py-0.5 font-mono text-[10.5px] font-bold text-slate-950">
                        65 categories
                      </span>
                      <span className="rounded border border-slate-200 bg-slate-50 px-2 py-0.5 font-mono text-[10.5px] font-semibold text-slate-700">
                        {passRate}% Vite Pass
                      </span>
                    </div>
                  </div>
                </motion.div>
              </motion.div>
            </motion.div>
          </div>

          {/* Count-Up Stat Strip */}
          <motion.div
            variants={staggerContainer}
            initial="hidden"
            whileInView="show"
            viewport={{ once: true, amount: 0.25 }}
            className="mt-16 grid grid-cols-2 gap-3.5 sm:grid-cols-4"
          >
            {[
              { label: "Total Indexed", value: manifest.total_components, accent: "#d7b261" },
              { label: "Vite-Verified UI", value: liveVerified, accent: "#7baac6" },
              { label: "CLI-Ready Commands", value: manifest.cli_install_coverage, accent: "#86efac" },
              { label: "MIT / Apache Repos", value: manifest.unique_repos, accent: "#f8fafc" },
            ].map((stat) => (
              <motion.div
                key={stat.label}
                variants={staggerItem}
                whileHover={{ y: -3 }}
                className="rounded-xl border border-slate-900/15 bg-white px-4 py-3.5 text-slate-950 studio-shadow-sm"
              >
                <div className="flex items-center gap-2">
                  <span
                    className="h-2.5 w-2.5 rounded-full border border-slate-900"
                    style={{ backgroundColor: stat.accent }}
                  />
                  <span className="text-[11px] font-bold uppercase tracking-wider text-slate-500">
                    {stat.label}
                  </span>
                </div>
                <div className="font-heading mt-1 text-2xl font-extrabold tracking-tight text-slate-950">
                  <AnimatedNumber target={stat.value} />
                </div>
              </motion.div>
            ))}
          </motion.div>
        </div>
      </section>

      {/* 2. INFINITE OPEN-SOURCE REPO MARQUEE */}
      <section className="overflow-hidden border-b border-slate-900/12 bg-[#f4efe3] py-3.5">
        <div className="marquee-track flex items-center gap-4">
          {[...topRepos, ...topRepos].map((item, i) => {
            const owner = ownerOf(item.repo);
            return (
              <Link
                key={`${item.repo}-${i}`}
                href={`/c/${encodeURIComponent(item.id)}`}
                className="inline-flex shrink-0 items-center gap-2.5 rounded-full border border-slate-900/15 bg-white px-3.5 py-1.5 text-[12.5px] font-bold text-slate-950 transition hover:-translate-y-0.5 hover:bg-slate-950 hover:text-white"
              >
                <img
                  src={`https://github.com/${owner}.png?size=40`}
                  alt={owner}
                  width={18}
                  height={18}
                  className="rounded-full border border-slate-300"
                />
                <span>{item.repo}</span>
                <span className="inline-flex items-center gap-0.5 font-mono text-[11px] opacity-75">
                  <Star className="h-3 w-3 fill-amber-400 text-amber-500" />
                  {formatCount(item.stars)}
                </span>
              </Link>
            );
          })}
        </div>
      </section>

      {/* 2B. CLEAN SWISS STUDIO SHOWCASE — MATCHING /categories VISUAL LANGUAGE */}
      {galleryWall.length >= 6 && (() => {
        const showcaseItems = (curatedShowcase && curatedShowcase.length >= 6 ? curatedShowcase : galleryWall).slice(0, 6);
        const categoryHighlights = [
          { slug: "hero", label: "Hero Sections", stack: "SaaS · Landing · Motion" },
          { slug: "motion", label: "Framer Motion", stack: "Springs · Gestures · Layout" },
          { slug: "dashboard", label: "Dashboards", stack: "Charts · KPIs · Tables" },
          { slug: "ai-chat", label: "AI & Chat UI", stack: "Streaming · Prompts · Agents" },
          { slug: "pricing", label: "Pricing Tables", stack: "Toggles · Tiers · SaaS" },
          { slug: "3d", label: "3D & Shaders", stack: "WebGL · Canvas · FX" },
        ];

        return (
          <section className="bg-grid-light border-b-2 border-slate-900 py-16">
            <div className="mx-auto max-w-7xl px-4 sm:px-6">
              <div className="mb-10 flex flex-col justify-between gap-5 md:flex-row md:items-end">
                <div>
                  <span className="inline-flex items-center gap-1.5 rounded-md border-2 border-slate-900 bg-[#fde047] px-2.5 py-1 font-mono text-[11px] font-bold uppercase tracking-wider text-slate-950">
                    <Sparkles className="h-3 w-3" /> Verified Component Showcase
                  </span>
                  <h2 className="font-heading mt-3 text-3xl font-extrabold tracking-tight text-slate-950 sm:text-4xl">
                    Real components, ready to copy.
                  </h2>
                  <p className="mt-2.5 max-w-xl text-[15px] leading-relaxed text-slate-600">
                    Every card below is a real Vite-verified UI screenshot from top open-source
                    repos. Click any component to open its live 1280px interactive sandbox.
                  </p>
                </div>
                <Link
                  href="/explore"
                  className="inline-flex h-11 shrink-0 items-center gap-2 rounded-xl border-2 border-slate-900 bg-slate-950 px-5 text-[13.5px] font-bold text-white studio-shadow-sm transition hover:bg-[#fde047] hover:text-slate-950"
                >
                  Open Full Explorer <ArrowRight className="h-4 w-4" />
                </Link>
              </div>

              {/* Crisp 3-Column Swiss Grid matching /categories cards */}
              <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
                {showcaseItems.map((comp) => (
                  <Link
                    key={comp.id}
                    href={`/c/${encodeURIComponent(comp.id)}`}
                    className="group flex flex-col overflow-hidden rounded-2xl border-2 border-slate-900 bg-white studio-shadow-sm transition hover:-translate-y-1"
                  >
                    <div className="relative aspect-[16/10] w-full overflow-hidden border-b-2 border-slate-900 bg-[#0b0e14]">
                      <ComponentThumbnail item={comp} />
                      <div className="absolute left-3 top-3 flex items-center gap-1.5">
                        {comp.tier === "pro" && (
                          <span className="rounded border border-slate-900 bg-[#fde047] px-1.5 py-0.5 font-mono text-[10px] font-bold uppercase text-slate-950">
                            PRO
                          </span>
                        )}
                        <span className="rounded border border-slate-900 bg-white/95 px-2 py-0.5 font-mono text-[10px] font-bold uppercase text-slate-950">
                          {comp.category}
                        </span>
                      </div>
                    </div>
                    <div className="flex flex-1 flex-col justify-between p-4">
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0">
                          <div className="truncate font-heading text-[16px] font-extrabold text-slate-950 group-hover:text-[#1d4ed8]">
                            {comp.name}
                          </div>
                          <div className="mt-0.5 truncate font-mono text-[11.5px] text-slate-500">
                            {comp.repo}
                          </div>
                        </div>
                        <span className="inline-flex shrink-0 items-center gap-1 rounded-md border border-slate-900 bg-[#fde047]/40 px-2 py-0.5 font-mono text-[11px] font-bold text-slate-950">
                          <Star className="h-3 w-3 fill-amber-500 text-amber-600" />
                          {formatCount(comp.stars)}
                        </span>
                      </div>
                      <div className="mt-3 flex items-center justify-between border-t border-slate-200 pt-2.5 font-mono text-[11px] font-semibold text-slate-600">
                        <span>✓ {comp.dom_nodes} nodes · {comp.license}</span>
                        <span className="inline-flex items-center gap-1 font-bold text-slate-950 group-hover:text-[#1d4ed8]">
                          Preview <ArrowUpRight className="h-3.5 w-3.5" />
                        </span>
                      </div>
                    </div>
                  </Link>
                ))}
              </div>

              {/* Clean 6-Category Quick Access Bar matching /categories cards */}
              <div className="mt-10 grid gap-4 sm:grid-cols-2 lg:grid-cols-6">
                {categoryHighlights.map((ch, idx) => {
                  const cnt = verifiedCategories[ch.slug] ?? 0;
                  return (
                    <Link
                      key={ch.slug}
                      href={`/explore?cat=${encodeURIComponent(ch.slug)}`}
                      className="group flex flex-col justify-between rounded-2xl border-2 border-slate-900 bg-white p-4 studio-shadow-sm transition hover:-translate-y-0.5 hover:bg-[#fde047]"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-heading text-[14px] font-extrabold text-slate-950">
                          {ch.label}
                        </span>
                        <span
                          className={`rounded border border-slate-900 px-1.5 py-0.5 font-mono text-[10.5px] font-bold text-slate-950 ${
                            idx % 2 === 0 ? "bg-[#fde047] group-hover:bg-white" : "bg-[#7dd3fc] group-hover:bg-white"
                          }`}
                        >
                          {cnt.toLocaleString()}
                        </span>
                      </div>
                      <div className="mt-2 truncate font-mono text-[10.5px] text-slate-500 group-hover:text-slate-900">
                        {ch.stack}
                      </div>
                    </Link>
                  );
                })}
              </div>
            </div>
          </section>
        );
      })()}

      {/* 3. WHY ASSET STUDIO — 4 Engineering Pillars */}
      <section className="border-b border-slate-900/12 bg-white py-20">
        <div className="mx-auto max-w-7xl px-4 sm:px-6">
          <motion.div
            initial={{ opacity: 0, y: 20 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={{ once: true, amount: 0.25 }}
            transition={{ duration: 0.55, ease: SPRING_EASE }}
            className="mb-12 max-w-2xl"
          >
            <span className="inline-flex items-center gap-1.5 rounded-md border border-slate-900/15 bg-[#f4efe3] px-2.5 py-1 font-mono text-[11px] font-bold uppercase tracking-wider text-slate-950">
              Why Asset Studio
            </span>
            <h2 className="font-heading mt-3 text-3xl font-extrabold tracking-tight text-slate-950 sm:text-4xl">
              Production UI without the guesswork.
            </h2>
            <p className="mt-3 text-[15px] leading-relaxed text-slate-600">
              Instead of digging through stale gists or broken templates, every component in Asset
              Studio is license-checked, classified, and render-tested in an isolated Vite sandbox.
            </p>
          </motion.div>

          <motion.div
            variants={staggerContainer}
            initial="hidden"
            whileInView="show"
            viewport={{ once: true, amount: 0.2 }}
            className="grid gap-5 sm:grid-cols-2 lg:grid-cols-4"
          >
            {VALUE_PILLARS.map((p) => {
              const Icon = p.icon;
              return (
                <motion.div
                  key={p.title}
                  variants={staggerItem}
                  whileHover={{ y: -5 }}
                  transition={{ type: "spring", stiffness: 360, damping: 24 }}
                  className="motion-card group rounded-2xl border border-slate-900/10 bg-white p-5"
                >
                  <motion.span
                    whileHover={{ rotate: -8, scale: 1.08 }}
                    className="inline-flex h-10 w-10 items-center justify-center rounded-xl border border-slate-900/15"
                    style={{ backgroundColor: p.accent }}
                  >
                    <Icon className="h-5 w-5 text-slate-950" />
                  </motion.span>
                  <h3 className="font-heading mt-4 text-[17px] font-extrabold text-slate-950">
                    {p.title}
                  </h3>
                  <p className="mt-2 text-[13.5px] leading-relaxed text-slate-600">{p.desc}</p>
                </motion.div>
              );
            })}
          </motion.div>
        </div>
      </section>

      {/* 4. INTERACTIVE SHOWCASE */}
      <section className="bg-grid-light border-b border-slate-900/12 py-20">
        <div className="mx-auto max-w-7xl px-4 sm:px-6">
          <motion.div
            initial={{ opacity: 0, y: 20 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={{ once: true, amount: 0.25 }}
            transition={{ duration: 0.55, ease: SPRING_EASE }}
            className="mb-12 flex flex-col justify-between gap-4 md:flex-row md:items-end"
          >
            <div>
              <span className="inline-flex items-center gap-1.5 rounded-md border border-slate-900/15 bg-[#edf2f5] px-2.5 py-1 font-mono text-[11px] font-bold uppercase tracking-wider text-slate-950">
                <Sparkles className="h-3 w-3" /> Interactive Showcase
              </span>
              <h2 className="font-heading mt-3 text-3xl font-extrabold tracking-tight text-slate-950 sm:text-4xl">
                Real components. Live motion.
              </h2>
            </div>
            <Link
              href="/explore"
              className="inline-flex items-center gap-1.5 text-[14px] font-bold text-[#0284c7] hover:underline"
            >
              Open full Masonry gallery <ArrowRight className="h-4 w-4" />
            </Link>
          </motion.div>

          <div
            className="grid gap-8 lg:grid-cols-12"
            onMouseEnter={() => setTabPaused(true)}
            onMouseLeave={() => setTabPaused(false)}
          >
            <div className="space-y-3 lg:col-span-5">
              {SHOWCASE_TABS.map((tab, idx) => {
                const isActive = idx === activeTab;
                return (
                  <motion.button
                    key={tab.id}
                    type="button"
                    whileHover={{ x: 4 }}
                    transition={{ type: "spring", stiffness: 420, damping: 28 }}
                    onClick={() => setActiveTab(idx)}
                    className={`relative w-full overflow-hidden rounded-xl border p-4 text-left transition-colors ${
                      isActive
                        ? "border-slate-900 bg-white studio-shadow"
                        : "border-slate-200 bg-white/75 hover:border-slate-900 hover:bg-white"
                    }`}
                  >
                    {isActive && (
                      <motion.div
                        key={`prog-${activeTab}-${tabPaused}`}
                        initial={{ height: "0%" }}
                        animate={{ height: tabPaused ? "0%" : "100%" }}
                        transition={{ duration: 5.2, ease: "linear" }}
                        className="absolute left-0 top-0 w-1 bg-[#2563eb]"
                      />
                    )}
                    <div className="flex items-start gap-3">
                      <span
                        className={`mt-0.5 inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-md border font-mono text-[11px] font-bold ${
                          isActive
                            ? "border-slate-900 bg-[#f4efe3] text-slate-950"
                            : "border-slate-300 bg-slate-100 text-slate-600"
                        }`}
                      >
                        {tab.num}
                      </span>
                      <div className="min-w-0 flex-1">
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-heading text-[15px] font-bold text-slate-950">
                            {tab.title}
                          </span>
                          <span className="rounded border border-slate-200 bg-slate-50 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-slate-600">
                            {tab.tag}
                          </span>
                        </div>
                        <AnimatePresence initial={false}>
                          {isActive && (
                            <motion.p
                              initial={{ opacity: 0, height: 0, marginTop: 0 }}
                              animate={{ opacity: 1, height: "auto", marginTop: 6 }}
                              exit={{ opacity: 0, height: 0, marginTop: 0 }}
                              transition={{ duration: 0.25, ease: SPRING_EASE }}
                              className="overflow-hidden text-[13px] leading-relaxed text-slate-600"
                            >
                              {tab.desc}
                            </motion.p>
                          )}
                        </AnimatePresence>
                      </div>
                    </div>
                  </motion.button>
                );
              })}
            </div>

            <div className="lg:col-span-7">
              <motion.div
                initial={{ opacity: 0, y: 24, scale: 0.98 }}
                whileInView={{ opacity: 1, y: 0, scale: 1 }}
                viewport={{ once: true, amount: 0.2 }}
                transition={{ duration: 0.6, ease: SPRING_EASE }}
                className="relative overflow-hidden rounded-2xl border border-slate-900/15 bg-[#141413] p-4 text-white studio-shadow-yellow sm:p-5"
              >
                {/* Signature corner brackets */}
                <span className="pointer-events-none absolute left-2 top-2 h-3 w-3 border-l-2 border-t-2 border-[#d7b261]/40/60" />
                <span className="pointer-events-none absolute right-2 top-2 h-3 w-3 border-r-2 border-t-2 border-[#7baac6]/40/60" />
                <span className="pointer-events-none absolute bottom-2 left-2 h-3 w-3 border-b-2 border-l-2 border-[#7baac6]/40/60" />
                <span className="pointer-events-none absolute bottom-2 right-2 h-3 w-3 border-b-2 border-r-2 border-[#d7b261]/40/60" />

                <div className="mb-3 flex flex-wrap items-center justify-between gap-2 border-b border-white/10 pb-3">
                  <div className="flex items-center gap-2">
                    <span className="h-2.5 w-2.5 animate-pulse rounded-full bg-[#f4efe3]" />
                    <span className="font-mono text-[12px] font-semibold text-white">
                      {SHOWCASE_TABS[activeTab].title}
                    </span>
                  </div>
                  <button
                    type="button"
                    onClick={() =>
                      copyText(SHOWCASE_TABS[activeTab].cli, "Copied demo CLI command!")
                    }
                    className="inline-flex items-center gap-1.5 rounded-md border border-white/15 bg-white/10 px-2.5 py-1 font-mono text-[11px] text-[#67c2e8] transition hover:bg-[#f4efe3] hover:text-slate-950"
                  >
                    <Copy className="h-3 w-3" /> Copy CLI
                  </button>
                </div>

                <div className="relative h-[310px] overflow-hidden rounded-xl border border-white/10 sm:h-[340px]">
                  <AnimatePresence mode="wait">
                    <motion.div
                      key={SHOWCASE_TABS[activeTab].id}
                      initial={{ opacity: 0, y: 18, scale: 0.97 }}
                      animate={{ opacity: 1, y: 0, scale: 1 }}
                      exit={{ opacity: 0, y: -14, scale: 0.97 }}
                      transition={{ duration: 0.32, ease: SPRING_EASE }}
                      className="h-full w-full"
                    >
                      <ActiveDemo />
                    </motion.div>
                  </AnimatePresence>
                </div>

                <div className="mt-3 flex items-center justify-between gap-2 rounded-lg border border-white/10 bg-white/[0.04] px-3 py-2 font-mono text-[11.5px] text-slate-300">
                  <code className="truncate">{SHOWCASE_TABS[activeTab].cli}</code>
                  <Link
                    href="/explore"
                    className="inline-flex shrink-0 items-center gap-1 text-[#d7b261] hover:underline"
                  >
                    Inspect <ArrowUpRight className="h-3.5 w-3.5" />
                  </Link>
                </div>
              </motion.div>
            </div>
          </div>
        </div>
      </section>

      {/* 4B. REAL FEATURED PRO BENTO (Pulled live from 42k+ verified CSV) */}
      {(curatedShowcase && curatedShowcase.length > 0 ? curatedShowcase : featuredPro).length > 0 && (
        <section className="border-b border-slate-900/12 bg-white py-20">
          <div className="mx-auto max-w-7xl px-4 sm:px-6">
            <motion.div
              initial={{ opacity: 0, y: 20 }}
              whileInView={{ opacity: 1, y: 0 }}
              viewport={{ once: true, amount: 0.25 }}
              transition={{ duration: 0.55, ease: SPRING_EASE }}
              className="mb-10 flex flex-col justify-between gap-4 md:flex-row md:items-end"
            >
              <div>
                <span className="inline-flex items-center gap-1.5 rounded-md border border-slate-900/15 bg-[#f4efe3] px-2.5 py-1 font-mono text-[11px] font-bold uppercase tracking-wider text-slate-950">
                  <Sparkles className="h-3 w-3" /> Live PRO Spotlight
                </span>
                <h2 className="font-heading mt-3 text-3xl font-extrabold tracking-tight text-slate-950 sm:text-4xl">
                  Hand-picked from {liveVerified.toLocaleString()} verified builds.
                </h2>
              </div>
              <Link
                href="/explore"
                className="inline-flex items-center gap-1.5 text-[14px] font-bold text-[#0284c7] hover:underline"
              >
                Browse all {proCount.toLocaleString()} PRO items <ArrowRight className="h-4 w-4" />
              </Link>
            </motion.div>

            <motion.div
              variants={staggerContainer}
              initial="hidden"
              whileInView="show"
              viewport={{ once: true, amount: 0.15 }}
              className="grid gap-5 md:grid-cols-2 lg:grid-cols-3"
            >
              {(curatedShowcase && curatedShowcase.length > 0 ? curatedShowcase : featuredPro).map((item, idx) => {
                const owner = ownerOf(item.repo);
                const isHero = idx === 0;
                return (
                  <motion.div
                    key={item.id}
                    variants={staggerItem}
                    className={isHero ? "md:col-span-2 lg:col-span-2" : ""}
                  >
                    <div className="motion-card group flex h-full flex-col overflow-hidden rounded-2xl border border-slate-900/15 bg-white studio-shadow-sm">
                      <Link
                        href={`/c/${encodeURIComponent(item.id)}`}
                        className={`relative block overflow-hidden border-b border-slate-900/12 bg-[#141413] ${
                          isHero ? "h-56 sm:h-64" : "h-48"
                        }`}
                      >
                        <div className="h-full w-full transition-transform duration-300 group-hover:scale-[1.03]">
                          <ComponentThumbnail item={item} />
                        </div>
                        <div className="absolute left-3 top-3 flex items-center gap-1.5">
                          <span className="rounded-md border border-slate-900 bg-[#f4efe3] px-2 py-0.5 font-mono text-[10px] font-bold uppercase text-slate-950">
                            PRO
                          </span>
                          <span className="rounded-md border border-white/20 bg-slate-950/75 px-2 py-0.5 font-mono text-[10px] font-semibold uppercase text-white backdrop-blur">
                            {item.category}
                          </span>
                        </div>
                      </Link>

                      <div className="flex flex-1 items-center justify-between gap-3 p-4">
                        <div className="flex min-w-0 items-center gap-2.5">
                          <img
                            src={`https://github.com/${encodeURIComponent(owner)}.png?size=48`}
                            alt={owner}
                            loading="lazy"
                            className="h-8 w-8 shrink-0 rounded-lg border border-slate-200 object-cover"
                          />
                          <div className="min-w-0">
                            <Link
                              href={`/c/${encodeURIComponent(item.id)}`}
                              className="font-heading block truncate text-[15px] font-extrabold text-slate-950 hover:text-[#0284c7]"
                            >
                              {item.name}
                            </Link>
                            <div className="flex items-center gap-2 text-[11.5px] text-slate-500">
                              <span className="truncate">{item.repo}</span>
                              <span className="inline-flex shrink-0 items-center gap-0.5 font-mono font-bold text-slate-700">
                                <Star className="h-3 w-3 fill-amber-400 text-amber-500" />
                                {formatCount(item.stars)}
                              </span>
                            </div>
                          </div>
                        </div>

                        <div className="flex shrink-0 items-center gap-1.5">
                          {item.cli_install_cmd && (
                            <button
                              type="button"
                              onClick={() =>
                                copyText(item.cli_install_cmd, `Copied CLI for ${item.name}`)
                              }
                              className="inline-flex h-8 items-center gap-1 rounded-lg border border-slate-900/15 bg-slate-950 px-2.5 font-mono text-[10.5px] font-bold text-white transition hover:bg-[#f4efe3] hover:text-slate-950"
                            >
                              <Copy className="h-3 w-3" /> CLI
                            </button>
                          )}
                          <Link
                            href={`/c/${encodeURIComponent(item.id)}`}
                            className="inline-flex h-8 w-8 items-center justify-center rounded-lg border border-slate-900/15 bg-white text-slate-950 transition hover:bg-[#edf2f5]"
                            aria-label={`Inspect ${item.name}`}
                          >
                            <ArrowUpRight className="h-4 w-4" />
                          </Link>
                        </div>
                      </div>
                    </div>
                  </motion.div>
                );
              })}
            </motion.div>
          </div>
        </section>
      )}

      {/* 5. HOW IT WORKS */}
      <section className="border-b border-slate-900/12 bg-white py-20">
        <div className="mx-auto max-w-7xl px-4 sm:px-6">
          <motion.div
            initial={{ opacity: 0, y: 20 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={{ once: true, amount: 0.25 }}
            transition={{ duration: 0.55, ease: SPRING_EASE }}
            className="mb-12 flex flex-col justify-between gap-4 md:flex-row md:items-end"
          >
            <div>
              <span className="inline-flex items-center rounded-md border border-slate-900/15 bg-white px-2.5 py-1 font-mono text-[11px] font-bold uppercase tracking-wider text-slate-950">
                How It Works
              </span>
              <h2 className="font-heading mt-3 text-3xl font-extrabold tracking-tight text-slate-950 sm:text-4xl">
                From search to shipped in 3 steps.
              </h2>
            </div>
            <p className="max-w-md text-[14.5px] text-slate-600">
              Built for fast Next.js, Vite, and TypeScript workflows without forcing a lock-in
              runtime package.
            </p>
          </motion.div>

          <motion.div
            variants={staggerContainer}
            initial="hidden"
            whileInView="show"
            viewport={{ once: true, amount: 0.2 }}
            className="grid gap-6 md:grid-cols-3"
          >
            {WORKFLOW_STEPS.map((s) => (
              <motion.div
                key={s.num}
                variants={staggerItem}
                whileHover={{ y: -5 }}
                transition={{ type: "spring", stiffness: 360, damping: 24 }}
                className="flex flex-col rounded-2xl border border-slate-900/15 bg-slate-50 p-6 studio-shadow-sm"
              >
                <span className="inline-flex h-8 w-8 items-center justify-center rounded-lg border border-slate-900/15 bg-[#f4efe3] font-mono text-[12px] font-bold text-slate-950">
                  {s.num}
                </span>
                <h3 className="font-heading mt-4 text-xl font-extrabold text-slate-950">
                  {s.title}
                </h3>
                <p className="mt-2 flex-1 text-[13.5px] leading-relaxed text-slate-600">
                  {s.desc}
                </p>
                <div className="mt-5 overflow-hidden rounded-lg border border-slate-900 bg-[#141413] px-3 py-2 font-mono text-[11px] text-[#67c2e8]">
                  <code className="block truncate">{s.code}</code>
                </div>
              </motion.div>
            ))}
          </motion.div>
        </div>
      </section>

      {/* 6. LIVE QA TELEMETRY + 3-TIER BREAKDOWN */}
      <section className="bg-grid-dark border-b border-slate-900/12 py-20 text-white">
        <div className="mx-auto max-w-7xl px-4 sm:px-6">
          <div className="grid gap-8 lg:grid-cols-12 lg:items-center">
            <motion.div
              initial={{ opacity: 0, x: -24 }}
              whileInView={{ opacity: 1, x: 0 }}
              viewport={{ once: true, amount: 0.25 }}
              transition={{ duration: 0.6, ease: SPRING_EASE }}
              className="lg:col-span-5"
            >
              <span className="inline-flex items-center gap-1.5 rounded-md border border-[#d7b261]/40/40 bg-[#f4efe3]/10 px-2.5 py-1 font-mono text-[11px] font-bold uppercase tracking-wider text-[#d7b261]">
                <Zap className="h-3 w-3" /> Live Verification Telemetry
              </span>
              <h2 className="font-heading mt-3 text-3xl font-extrabold tracking-tight text-white sm:text-4xl">
                Transparent quality metrics, updated live.
              </h2>
              <p className="mt-3 text-[15px] leading-relaxed text-slate-400">
                Every number reads straight from our active Vite QA shards. Tier quality splits
                live as new passes complete.
              </p>

              {/* Live 3-tier pill breakdown */}
              <div className="mt-6 grid grid-cols-3 gap-2.5">
                <div className="rounded-xl border border-[#d7b261]/40/35 bg-[#f4efe3]/10 p-3">
                  <div className="font-mono text-[10px] font-bold uppercase text-[#d7b261]">PRO</div>
                  <div className="font-heading mt-0.5 text-xl font-extrabold text-white">
                    <AnimatedNumber target={proCount} />
                  </div>
                </div>
                <div className="rounded-xl border border-[#7baac6]/40/35 bg-[#edf2f5]/10 p-3">
                  <div className="font-mono text-[10px] font-bold uppercase text-[#67c2e8]">PLUS</div>
                  <div className="font-heading mt-0.5 text-xl font-extrabold text-white">
                    <AnimatedNumber target={plusCount} />
                  </div>
                </div>
                <div className="rounded-xl border border-white/15 bg-white/5 p-3">
                  <div className="font-mono text-[10px] font-bold uppercase text-slate-300">STD</div>
                  <div className="font-heading mt-0.5 text-xl font-extrabold text-white">
                    <AnimatedNumber target={stdCount} />
                  </div>
                </div>
              </div>

              <Link
                href="/pipeline"
                className="mt-6 inline-flex h-11 items-center gap-2 rounded-xl bg-[#f4efe3] px-5 text-[13.5px] font-bold text-slate-950 transition hover:-translate-y-0.5 hover:bg-[#edf2f5]"
              >
                View Full QA Pipeline <ArrowRight className="h-4 w-4" />
              </Link>
            </motion.div>

            <motion.div
              initial={{ opacity: 0, x: 24, scale: 0.98 }}
              whileInView={{ opacity: 1, x: 0, scale: 1 }}
              viewport={{ once: true, amount: 0.25 }}
              transition={{ duration: 0.65, ease: SPRING_EASE }}
              className="lg:col-span-7"
            >
              <div className="rounded-2xl border border-white/15 bg-[#111318] p-6 studio-shadow-yellow">
                <div className="grid grid-cols-3 gap-4 border-b border-white/10 pb-5">
                  <div>
                    <div className="font-mono text-[11px] uppercase tracking-wider text-slate-400">
                      Tested
                    </div>
                    <div className="font-heading mt-1 text-2xl font-extrabold text-white">
                      <AnimatedNumber target={totalTested} />
                    </div>
                  </div>
                  <div>
                    <div className="font-mono text-[11px] uppercase tracking-wider text-slate-400">
                      Build Pass
                    </div>
                    <div className="font-heading mt-1 text-2xl font-extrabold text-[#67c2e8]">
                      <AnimatedNumber target={passCount} />
                    </div>
                  </div>
                  <div>
                    <div className="font-mono text-[11px] uppercase tracking-wider text-slate-400">
                      Visual Pass
                    </div>
                    <div className="font-heading mt-1 text-2xl font-extrabold text-[#d7b261]">
                      <AnimatedNumber target={liveVerified} />
                    </div>
                  </div>
                </div>

                <div className="mt-5 space-y-4">
                  <div>
                    <div className="mb-1.5 flex justify-between font-mono text-[11.5px]">
                      <span className="text-slate-300">Vite Build Pass Rate</span>
                      <span className="text-[#67c2e8]">{passRate}%</span>
                    </div>
                    <div className="h-2.5 overflow-hidden rounded-full bg-white/10">
                      <motion.div
                        initial={{ width: "0%" }}
                        whileInView={{ width: `${passRate}%` }}
                        viewport={{ once: true, amount: 0.5 }}
                        transition={{ duration: 1.0, ease: SPRING_EASE }}
                        className="h-full rounded-full bg-[#edf2f5]"
                      />
                    </div>
                  </div>
                  <div>
                    <div className="mb-1.5 flex justify-between font-mono text-[11.5px]">
                      <span className="text-slate-300">Visual DOM Verification Rate</span>
                      <span className="text-[#d7b261]">{visualRate}%</span>
                    </div>
                    <div className="h-2.5 overflow-hidden rounded-full bg-white/10">
                      <motion.div
                        initial={{ width: "0%" }}
                        whileInView={{ width: `${visualRate}%` }}
                        viewport={{ once: true, amount: 0.5 }}
                        transition={{ duration: 1.0, delay: 0.15, ease: SPRING_EASE }}
                        className="h-full rounded-full bg-[#f4efe3]"
                      />
                    </div>
                  </div>
                </div>

                {topStacks.length > 0 && (
                  <div className="mt-6 border-t border-white/10 pt-4">
                    <div className="mb-2.5 font-mono text-[10.5px] uppercase tracking-wider text-slate-400">
                      Top Verified Stacks
                    </div>
                    <motion.div
                      variants={staggerContainer}
                      initial="hidden"
                      whileInView="show"
                      viewport={{ once: true, amount: 0.4 }}
                      className="flex flex-wrap gap-2"
                    >
                      {topStacks.map(([tag, cnt]) => (
                        <motion.span
                          key={tag}
                          variants={staggerItem}
                          whileHover={{ scale: 1.06, borderColor: "#d7b261" }}
                          className="inline-flex items-center gap-1.5 rounded-md border border-white/15 bg-white/5 px-2.5 py-1 font-mono text-[11px] text-slate-200"
                        >
                          <span>{tag}</span>
                          <span className="text-slate-400">{formatCount(cnt)}</span>
                        </motion.span>
                      ))}
                    </motion.div>
                  </div>
                )}
              </div>
            </motion.div>
          </div>
        </div>
      </section>

      {/* 7. 8 PRODUCT GROUP SUMMARIES */}
      <section className="bg-grid-light border-b border-slate-900/12 py-20">
        <div className="mx-auto max-w-7xl px-4 sm:px-6">
          <motion.div
            initial={{ opacity: 0, y: 20 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={{ once: true, amount: 0.25 }}
            transition={{ duration: 0.55, ease: SPRING_EASE }}
            className="mb-10 flex flex-col justify-between gap-4 md:flex-row md:items-end"
          >
            <div>
              <span className="inline-flex items-center rounded-md border border-slate-900/15 bg-white px-2.5 py-1 font-mono text-[11px] font-bold uppercase tracking-wider text-slate-950">
                8 Product Groups · 65 Categories
              </span>
              <h2 className="font-heading mt-3 text-3xl font-extrabold tracking-tight text-slate-950 sm:text-4xl">
                Every interface layer covered.
              </h2>
            </div>
            <Link
              href="/categories"
              className="inline-flex items-center gap-1.5 text-[14px] font-bold text-[#0284c7] hover:underline"
            >
              See all 65 categories <ArrowRight className="h-4 w-4" />
            </Link>
          </motion.div>

          <motion.div
            variants={staggerContainer}
            initial="hidden"
            whileInView="show"
            viewport={{ once: true, amount: 0.15 }}
            className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4"
          >
            {groupSummaries.map((g, idx) => (
              <motion.div key={g.name} variants={staggerItem}>
                <Link
                  href={`/explore?cat=${encodeURIComponent(g.firstCat)}`}
                  className="motion-card group flex h-full flex-col justify-between rounded-2xl border border-slate-900/15 bg-white p-5 studio-shadow-sm"
                >
                  <div className="flex items-center justify-between">
                    <span
                      className={`rounded border border-slate-900 px-2 py-0.5 font-mono text-[10px] font-bold ${
                        idx % 2 === 0 ? "bg-[#f4efe3]" : "bg-[#edf2f5]"
                      }`}
                    >
                      {g.catCount} types
                    </span>
                    <ArrowUpRight className="h-4 w-4 text-slate-400 transition group-hover:rotate-12 group-hover:text-slate-950" />
                  </div>
                  <div className="mt-4">
                    <h3 className="font-heading text-[17px] font-extrabold text-slate-950">
                      {g.name}
                    </h3>
                    <div className="mt-1 font-mono text-[12px] text-slate-500">
                      {g.total.toLocaleString()} components
                    </div>
                  </div>
                </Link>
              </motion.div>
            ))}
          </motion.div>
        </div>
      </section>

      {/* 8. BOLD FINAL CTA BANNER */}
      <section className="bg-white py-20">
        <div className="mx-auto max-w-7xl px-4 sm:px-6">
          <motion.div
            initial={{ opacity: 0, y: 26, scale: 0.985 }}
            whileInView={{ opacity: 1, y: 0, scale: 1 }}
            viewport={{ once: true, amount: 0.3 }}
            transition={{ duration: 0.6, ease: SPRING_EASE }}
            className="relative overflow-hidden rounded-3xl border border-slate-900/15 bg-[#141413] px-6 py-14 text-center text-white studio-shadow-yellow sm:px-12"
          >
            <div className="pointer-events-none absolute -left-16 -top-16 h-56 w-56 rounded-full bg-[#edf2f5]/20 blur-3xl" />
            <div className="pointer-events-none absolute -bottom-16 -right-16 h-56 w-56 rounded-full bg-[#f4efe3]/20 blur-3xl" />

            <div className="relative z-10 mx-auto max-w-2xl">
              <span className="inline-flex items-center gap-1.5 rounded-full border border-[#d7b261]/40/40 bg-[#f4efe3]/10 px-3 py-1 font-mono text-[11px] font-bold uppercase tracking-wider text-[#d7b261]">
                <Sparkles className="h-3.5 w-3.5" /> Ready to Ship
              </span>
              <h2 className="font-heading mt-4 text-3xl font-extrabold tracking-tight text-white sm:text-5xl">
                Stop rebuilding UI from scratch.
              </h2>
              <p className="mt-4 text-[15.5px] leading-relaxed text-slate-300">
                Explore {liveVerified.toLocaleString()}+ Vite-verified React, Tailwind, Motion,
                and 3D components with clean attribution and instant CLI installs.
              </p>
              <div className="mt-8 flex flex-wrap items-center justify-center gap-3.5">
                <Link
                  href="/explore"
                  onMouseMove={handleSpotlightMove}
                  className="spotlight-cta inline-flex h-12 items-center gap-2 rounded-xl bg-[#f4efe3] px-7 text-[14.5px] font-extrabold text-slate-950 transition hover:-translate-y-0.5 hover:bg-[#edf2f5]"
                >
                  Open Masonry Gallery
                  <ArrowRight className="h-4 w-4" />
                </Link>
                <Link
                  href="/pricing"
                  className="inline-flex h-12 items-center gap-2 rounded-xl border border-white/20/25 bg-white/5 px-6 text-[14.5px] font-bold text-white transition hover:border-white hover:bg-white/10"
                >
                  View Plans
                </Link>
              </div>
            </div>
          </motion.div>
        </div>
      </section>

      <AnimatePresence>
        {toast && (
          <motion.div
            initial={{ opacity: 0, y: 20, scale: 0.96 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: 12, scale: 0.96 }}
            className="fixed bottom-6 right-6 z-50 flex items-center gap-2 rounded-xl border border-slate-900/15 bg-[#141413] px-4 py-2.5 font-mono text-[12px] font-semibold text-white studio-shadow-yellow"
          >
            <Check className="h-4 w-4 text-[#d7b261]" />
            {toast}
          </motion.div>
        )}
      </AnimatePresence>
    </main>
  );
}
