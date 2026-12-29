"use client";

import { useMemo, useState } from "react";
import {
  Check,
  Code2,
  Copy,
  Download,
  ExternalLink,
  Eye,
  Layers,
  Monitor,
  RotateCcw,
  Search,
  Smartphone,
  Sparkles,
  Tablet,
  Terminal,
  X,
} from "lucide-react";
import {
  RB_BLOCK_CATEGORIES,
  RB_BLOCK_CATEGORY_META,
  type RbBlockCategory,
  type RbBlockView,
} from "@/lib/reactbits-blocks-types";

interface Props {
  blocks: RbBlockView[];
  counts: Record<RbBlockCategory, number>;
}

type ViewportMode = "desktop" | "tablet" | "mobile";
type CardTab = "preview" | "code" | "cli";
type CodeLang = "ts" | "js";

function BlockPlaygroundCard({ block }: { block: RbBlockView }) {
  const [tab, setTab] = useState<CardTab>("preview");
  const [viewport, setViewport] = useState<ViewportMode>("desktop");
  const [lang, setLang] = useState<CodeLang>("ts");
  const [reloadKey, setReloadKey] = useState(0);
  const [copiedCode, setCopiedCode] = useState(false);
  const [copiedCli, setCopiedCli] = useState(false);

  const cliCommand = `npx shadcn@latest add http://localhost:3000/api/reactbits/blocks/registry/${block.slug}`;
  const activeSource = lang === "ts" ? block.code : block.jsCode;
  const catMeta = RB_BLOCK_CATEGORY_META[block.category];

  const handleCopyCode = async () => {
    try {
      await navigator.clipboard.writeText(activeSource);
      setCopiedCode(true);
      setTimeout(() => setCopiedCode(false), 1800);
    } catch {
      // ignore clipboard restrictions
    }
  };

  const handleCopyCli = async () => {
    try {
      await navigator.clipboard.writeText(cliCommand);
      setCopiedCli(true);
      setTimeout(() => setCopiedCli(false), 1800);
    } catch {
      // ignore
    }
  };

  const handleDownloadTsx = () => {
    const ext = lang === "ts" ? "tsx" : "jsx";
    const blob = new Blob([activeSource], { type: "text/plain;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${block.slug}.${ext}`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  };

  const frameWidth =
    viewport === "desktop" ? "100%" : viewport === "tablet" ? "768px" : "390px";

  return (
    <article
      id={`block-${block.slug}`}
      className="group overflow-hidden rounded-2xl border border-[#271E37] bg-[#0D0716]/90 shadow-[0_20px_60px_-24px_rgba(82,39,255,0.28)] transition hover:border-[#B497CF]/35"
    >
      {/* Top Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#271E37] bg-[#0B0614]/95 px-4 py-3 sm:px-5">
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <span
              className="inline-flex items-center rounded-full border px-2.5 py-0.5 text-[11px] font-semibold uppercase tracking-wider"
              style={{
                borderColor: `${catMeta.accent}55`,
                backgroundColor: `${catMeta.accent}18`,
                color: "#ECECEF",
              }}
            >
              {catMeta.label}
            </span>
            <h2 className="truncate text-[16px] font-bold tracking-[-0.02em] text-white">
              {block.title}
            </h2>
            <span className="hidden font-mono text-[11px] text-[#9E95B0] sm:inline">
              {block.lineCount} lines
            </span>
          </div>
          <p className="mt-1 truncate text-[12.5px] text-[#9E95B0]">
            {block.description}
          </p>
        </div>

        {/* Controls */}
        <div className="flex flex-wrap items-center gap-2">
          {/* Preview | Code | CLI */}
          <div className="inline-flex items-center rounded-xl border border-[#271E37] bg-[#130B20] p-0.5">
            {(
              [
                { id: "preview", label: "Preview", icon: Eye },
                { id: "code", label: "Code", icon: Code2 },
                { id: "cli", label: "CLI", icon: Terminal },
              ] as const
            ).map(({ id, label, icon: Icon }) => (
              <button
                key={id}
                type="button"
                onClick={() => setTab(id)}
                className={`inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1 text-[12px] font-medium transition ${
                  tab === id
                    ? "bg-[#5227FF] text-white shadow-[0_0_16px_rgba(82,39,255,0.45)]"
                    : "text-[#9E95B0] hover:text-white"
                }`}
              >
                <Icon className="h-3.5 w-3.5" />
                <span>{label}</span>
              </button>
            ))}
          </div>

          {/* Viewport Switcher (Preview tab) */}
          {tab === "preview" && (
            <div className="hidden items-center rounded-xl border border-[#271E37] bg-[#130B20] p-0.5 sm:inline-flex">
              {(
                [
                  { id: "desktop", title: "Desktop (100%)", icon: Monitor },
                  { id: "tablet", title: "Tablet (768px)", icon: Tablet },
                  { id: "mobile", title: "Mobile (390px)", icon: Smartphone },
                ] as const
              ).map(({ id, title, icon: Icon }) => (
                <button
                  key={id}
                  type="button"
                  title={title}
                  onClick={() => setViewport(id)}
                  className={`rounded-lg p-1.5 transition ${
                    viewport === id
                      ? "bg-[#271E37] text-white"
                      : "text-[#9E95B0] hover:text-white"
                  }`}
                >
                  <Icon className="h-3.5 w-3.5" />
                </button>
              ))}
            </div>
          )}

          {/* TS / JS Toggle (Code tab) */}
          {tab === "code" && (
            <div className="inline-flex items-center rounded-xl border border-[#271E37] bg-[#130B20] p-0.5">
              {(["ts", "js"] as const).map((l) => (
                <button
                  key={l}
                  type="button"
                  onClick={() => setLang(l)}
                  className={`rounded-lg px-2.5 py-1 font-mono text-[11.5px] font-semibold uppercase transition ${
                    lang === l
                      ? "bg-[#271E37] text-white"
                      : "text-[#9E95B0] hover:text-white"
                  }`}
                >
                  {l === "ts" ? "TS+TW" : "JS+TW"}
                </button>
              ))}
            </div>
          )}

          {/* Action Buttons */}
          {tab === "preview" && (
            <>
              <button
                type="button"
                onClick={() => setReloadKey((k) => k + 1)}
                title="Reload block preview"
                className="inline-flex h-8 w-8 items-center justify-center rounded-xl border border-[#271E37] bg-[#130B20] text-[#9E95B0] transition hover:border-[#B497CF]/40 hover:text-white"
              >
                <RotateCcw className="h-3.5 w-3.5" />
              </button>
              <a
                href={block.previewUrl}
                target="_blank"
                rel="noreferrer"
                title="Open full-screen preview"
                className="inline-flex h-8 w-8 items-center justify-center rounded-xl border border-[#271E37] bg-[#130B20] text-[#9E95B0] transition hover:border-[#B497CF]/40 hover:text-white"
              >
                <ExternalLink className="h-3.5 w-3.5" />
              </a>
            </>
          )}

          <button
            type="button"
            onClick={handleCopyCode}
            className="inline-flex items-center gap-1.5 rounded-xl border border-[#271E37] bg-[#130B20] px-2.5 py-1.5 text-[12px] font-medium text-[#ECECEF] transition hover:border-[#5227FF]/60 hover:bg-[#1A1128]"
          >
            {copiedCode ? (
              <>
                <Check className="h-3.5 w-3.5 text-emerald-400" />
                <span>Copied</span>
              </>
            ) : (
              <>
                <Copy className="h-3.5 w-3.5 text-[#B497CF]" />
                <span>Copy</span>
              </>
            )}
          </button>

          <button
            type="button"
            onClick={handleDownloadTsx}
            title="Download .tsx file"
            className="inline-flex items-center gap-1.5 rounded-xl border border-[#271E37] bg-[#130B20] px-2.5 py-1.5 text-[12px] font-medium text-[#ECECEF] transition hover:border-[#B497CF]/40 hover:bg-[#1A1128]"
          >
            <Download className="h-3.5 w-3.5 text-[#B497CF]" />
            <span className="hidden md:inline">.{lang === "ts" ? "tsx" : "jsx"}</span>
          </button>
        </div>
      </div>

      {/* Stage Area */}
      {tab === "preview" && (
        <div className="rb-dot-grid relative flex w-full justify-center bg-[#06040D] p-3 sm:p-4">
          <div
            className="overflow-hidden rounded-xl border border-[#271E37] bg-[#060010] shadow-2xl transition-all duration-300"
            style={{ width: frameWidth, maxWidth: "100%" }}
          >
            <iframe
              key={`${block.slug}-${reloadKey}`}
              src={block.previewUrl}
              title={`${block.title} Live Preview`}
              loading="lazy"
              sandbox="allow-scripts allow-same-origin"
              className="block h-[540px] w-full border-0 bg-[#060010]"
            />
          </div>
        </div>
      )}

      {tab === "code" && (
        <div className="relative bg-[#06040D]">
          <pre className="rb-scrollbar max-h-[540px] overflow-auto p-5 font-mono text-[12.5px] leading-relaxed text-[#E2D4F8]">
            <code>{activeSource}</code>
          </pre>
        </div>
      )}

      {tab === "cli" && (
        <div className="space-y-4 bg-[#06040D] p-6">
          <div>
            <p className="text-[13px] font-semibold text-white">
              Install via shadcn CLI (100% Offline Local Registry)
            </p>
            <p className="mt-1 text-[12.5px] text-[#9E95B0]">
              Drops a zero-dependency self-contained block directly into{" "}
              <code className="rounded bg-[#1A1128] px-1.5 py-0.5 font-mono text-[11.5px] text-[#B497CF]">
                components/reactbits-blocks/{block.slug}.tsx
              </code>
              .
            </p>
          </div>
          <div className="flex items-center justify-between gap-3 rounded-xl border border-[#271E37] bg-[#0D0716] px-4 py-3">
            <code className="overflow-x-auto font-mono text-[12.5px] text-[#ECECEF]">
              {cliCommand}
            </code>
            <button
              type="button"
              onClick={handleCopyCli}
              className="inline-flex shrink-0 items-center gap-1.5 rounded-lg bg-[#5227FF] px-3 py-1.5 text-[12px] font-semibold text-white transition hover:bg-[#643DFF]"
            >
              {copiedCli ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
              <span>{copiedCli ? "Copied" : "Copy"}</span>
            </button>
          </div>
          <div className="flex flex-wrap gap-2">
            {block.tags.map((tag) => (
              <span
                key={tag}
                className="rounded-full border border-[#271E37] bg-[#130B20] px-2.5 py-0.5 font-mono text-[11px] text-[#9E95B0]"
              >
                #{tag}
              </span>
            ))}
          </div>
        </div>
      )}
    </article>
  );
}

export function RbBlocksClient({ blocks, counts }: Props) {
  const [selectedCategory, setSelectedCategory] = useState<RbBlockCategory | "all">("all");
  const [query, setQuery] = useState("");

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return blocks.filter((b) => {
      if (selectedCategory !== "all" && b.category !== selectedCategory) return false;
      if (!q) return true;
      return (
        b.title.toLowerCase().includes(q) ||
        b.slug.toLowerCase().includes(q) ||
        b.category.toLowerCase().includes(q) ||
        b.description.toLowerCase().includes(q) ||
        b.tags.some((t) => t.toLowerCase().includes(q))
      );
    });
  }, [blocks, selectedCategory, query]);

  return (
    <main className="relative min-h-screen overflow-x-hidden pb-24">
      {/* Obsidian Aurora Hero Header */}
      <section className="relative overflow-hidden border-b border-[#271E37] bg-[#060010]">
        <div className="rb-aurora-mesh rb-aurora-mesh--a" />
        <div className="rb-aurora-mesh rb-aurora-mesh--b" />
        <div className="relative mx-auto max-w-[1440px] px-4 py-14 sm:px-6 sm:py-16">
          <div className="inline-flex items-center gap-2 rounded-full border border-[#5227FF]/40 bg-[#130B20]/85 px-3.5 py-1 text-[12px] font-semibold text-[#E2D4F8] shadow-[0_0_24px_rgba(82,39,255,0.3)]">
            <Sparkles className="h-3.5 w-3.5 text-[#B84DFF]" />
            <span>100% Offline MIT-Style Interactive Blocks</span>
          </div>

          <h1 className="rb-headline-gradient mt-4 text-4xl font-extrabold tracking-[-0.04em] sm:text-5xl">
            React Bits Blocks
          </h1>
          <p className="mt-3 max-w-2xl text-[15.5px] leading-relaxed text-[#9E95B0]">
            {blocks.length} production-ready obsidian sections across 8 categories — live
            interactive previews, desktop/tablet/mobile viewports, TS+TW &amp; JS+TW source,
            and 1-click offline shadcn CLI installation.
          </p>

          {/* Search & Category Filter Bar */}
          <div className="mt-8 flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={() => setSelectedCategory("all")}
                className={`inline-flex items-center gap-1.5 rounded-full border px-3.5 py-1.5 text-[12.5px] font-semibold transition ${
                  selectedCategory === "all"
                    ? "border-[#5227FF] bg-[#5227FF] text-white shadow-[0_0_20px_rgba(82,39,255,0.45)]"
                    : "border-[#271E37] bg-[#0D0716]/90 text-[#9E95B0] hover:border-[#B497CF]/40 hover:text-white"
                }`}
              >
                <Layers className="h-3.5 w-3.5" />
                <span>All ({blocks.length})</span>
              </button>

              {RB_BLOCK_CATEGORIES.map((cat) => {
                const meta = RB_BLOCK_CATEGORY_META[cat];
                const active = selectedCategory === cat;
                return (
                  <button
                    key={cat}
                    type="button"
                    onClick={() => setSelectedCategory(cat)}
                    className={`rounded-full border px-3.5 py-1.5 text-[12.5px] font-medium transition ${
                      active
                        ? "border-[#B84DFF] bg-[#1A1128] text-white shadow-[0_0_18px_rgba(184,77,255,0.3)]"
                        : "border-[#271E37] bg-[#0D0716]/90 text-[#9E95B0] hover:border-[#B497CF]/40 hover:text-white"
                    }`}
                  >
                    {meta.label}{" "}
                    <span className="ml-0.5 text-[11px] opacity-70">({counts[cat] || 0})</span>
                  </button>
                );
              })}
            </div>

            <div className="relative w-full lg:w-80">
              <Search className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-[#9E95B0]" />
              <input
                type="search"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Filter blocks, tags, categories..."
                className="w-full rounded-xl border border-[#271E37] bg-[#0D0716]/95 py-2 pl-10 pr-9 text-[13px] text-white placeholder-[#9E95B0] outline-none transition focus:border-[#5227FF]"
              />
              {query && (
                <button
                  type="button"
                  onClick={() => setQuery("")}
                  aria-label="Clear search"
                  className="absolute right-2.5 top-1/2 -translate-y-1/2 rounded p-1 text-[#9E95B0] hover:text-white"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              )}
            </div>
          </div>
        </div>
      </section>

      {/* Blocks Stack */}
      <section className="mx-auto max-w-[1440px] space-y-8 px-4 pt-10 sm:px-6">
        {filtered.length === 0 ? (
          <div className="rounded-2xl border border-[#271E37] bg-[#0D0716] p-12 text-center">
            <p className="text-[16px] font-semibold text-white">No blocks matched your filter.</p>
            <p className="mt-1 text-[13px] text-[#9E95B0]">
              Try clearing your search or switching back to All ({blocks.length}).
            </p>
            <button
              type="button"
              onClick={() => {
                setSelectedCategory("all");
                setQuery("");
              }}
              className="mt-4 rounded-xl bg-[#5227FF] px-4 py-2 text-[13px] font-semibold text-white hover:bg-[#643DFF]"
            >
              Reset Filters
            </button>
          </div>
        ) : (
          filtered.map((block) => <BlockPlaygroundCard key={block.id} block={block} />)
        )}
      </section>
    </main>
  );
}
