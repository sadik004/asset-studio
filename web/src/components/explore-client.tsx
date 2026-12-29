"use client";


import {
  Bookmark,
  ChevronDown,
  ChevronRight,
  Columns3,
  Grid,
  LayoutGrid,
  Loader2,
  Search,
  SlidersHorizontal,
  Sparkles,
  X,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ComponentCard } from "@/components/component-card";
import { ReactBitsPanel } from "@/components/react-bits-panel";
import { formatCount, labelOf } from "@/lib/catalog";
import type { CatalogComponent, CatalogManifest } from "@/lib/types";


const SAVED_KEY = "asset_studio_saved_ids_v1";
const SAVED_ITEMS_KEY = "asset_studio_saved_items_v1";


interface Props {
  initialItems: CatalogComponent[];
  initialTotal: number;
  initialTotalVerified: number;
  initialHasMore: boolean;
  verifiedCategories: Record<string, number>;
  manifest: CatalogManifest;
  initialCategory?: string;
  initialPreviewOnly?: boolean;
  initialReactBits?: boolean;
}


export function ExploreClient({
  initialItems,
  initialTotal,
  initialTotalVerified,
  initialHasMore,
  verifiedCategories,
  manifest,
  initialCategory = "",
  initialPreviewOnly = true,
  initialReactBits = false,
}: Props) {
  const [items, setItems] = useState<CatalogComponent[]>(initialItems);
  const [total, setTotal] = useState(initialTotal);
  const [totalVerified, setTotalVerified] = useState(initialTotalVerified || manifest.verified_count);
  const [hasMore, setHasMore] = useState(initialHasMore);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(false);


  const [query, setQuery] = useState("");
  const [debouncedQuery, setDebouncedQuery] = useState("");
  const [category, setCategory] = useState(initialCategory);
  const [catFilter, setCatFilter] = useState("");
  const [tier, setTier] = useState<"all" | "pro" | "plus" | "std">("all");
  const [cliOnly, setCliOnly] = useState(false);
  const [previewOnly, setPreviewOnly] = useState(initialPreviewOnly);
  const [savedOnly, setSavedOnly] = useState(false);
  const [reactBitsCat, setReactBitsCat] = useState<string | null>(initialReactBits ? "all" : null);
  const [colCount, setColCount] = useState(3);

  useEffect(() => {
    setReactBitsCat(initialReactBits ? "all" : null);
  }, [initialReactBits]);
  const [sortBy, setSortBy] = useState<"best" | "stars" | "dom">("best");
  const [viewMode, setViewMode] = useState<"masonry" | "grid">("masonry");
  const [collapsed, setCollapsed] = useState<Record<string, boolean>>({});
  const [savedIds, setSavedIds] = useState<string[]>([]);
  const [savedItemsMap, setSavedItemsMap] = useState<Record<string, CatalogComponent>>({});
  const [mobileDrawerOpen, setMobileDrawerOpen] = useState(false);
  const isFirstMount = useRef(true);
  const urlReady = useRef(false);
  const abortRef = useRef<AbortController | null>(null);
  const sentinelRef = useRef<HTMLDivElement>(null);
  const searchInputRef = useRef<HTMLInputElement>(null);


  useEffect(() => {
    try {
      const raw = JSON.parse(localStorage.getItem(SAVED_KEY) || "[]");
      if (Array.isArray(raw)) setSavedIds(raw);
      const rawItems = JSON.parse(localStorage.getItem(SAVED_ITEMS_KEY) || "{}");
      if (rawItems && typeof rawItems === "object") setSavedItemsMap(rawItems);
    } catch {
      setSavedIds([]);
      setSavedItemsMap({});
    }


    const sp = new URLSearchParams(window.location.search);
    const urlQ = sp.get("q") || "";
    const urlTier = sp.get("tier") as "all" | "pro" | "plus" | "std" | null;
    const urlCli = sp.get("cli") === "1";
    const urlPreviewParam = sp.get("preview");
    const urlSort = sp.get("sort") as "best" | "stars" | "dom" | null;
    const urlSaved = sp.get("saved") === "1";
    if (urlQ) {
      setQuery(urlQ);
      setDebouncedQuery(urlQ);
    }
    if (urlTier && ["all", "pro", "plus", "std"].includes(urlTier)) setTier(urlTier);
    if (urlCli) setCliOnly(true);
    if (urlPreviewParam === "0") setPreviewOnly(false);
    else if (urlPreviewParam === "1") setPreviewOnly(true);
    if (urlSort && ["best", "stars", "dom"].includes(urlSort)) setSortBy(urlSort);
    if (urlSaved) setSavedOnly(true);
    urlReady.current = true;


    return () => abortRef.current?.abort();
  }, []);


  // Responsive column count for row-first masonry (matches sm:2 xl:3)
  useEffect(() => {
    const mqXl = window.matchMedia("(min-width: 1280px)");
    const mqSm = window.matchMedia("(min-width: 640px)");
    const updateCols = () => {
      setColCount(mqXl.matches ? 3 : mqSm.matches ? 2 : 1);
    };
    updateCols();
    mqXl.addEventListener("change", updateCols);
    mqSm.addEventListener("change", updateCols);
    return () => {
      mqXl.removeEventListener("change", updateCols);
      mqSm.removeEventListener("change", updateCols);
    };
  }, []);


  // Keyboard shortcuts: Cmd/Ctrl+K or '/' focuses search, Escape closes mobile category sheet
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        searchInputRef.current?.focus();
        searchInputRef.current?.select();
        return;
      }
      if (e.key === "Escape" && mobileDrawerOpen) {
        setMobileDrawerOpen(false);
        return;
      }
      if (e.key === "/" && !e.metaKey && !e.ctrlKey && !e.altKey) {
        const active = document.activeElement as HTMLElement | null;
        const tag = active?.tagName;
        if (tag !== "INPUT" && tag !== "TEXTAREA" && tag !== "SELECT" && !active?.isContentEditable) {
          e.preventDefault();
          searchInputRef.current?.focus();
        }
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [mobileDrawerOpen]);


  useEffect(() => {
    const t = setTimeout(() => setDebouncedQuery(query), 220);
    return () => clearTimeout(t);
  }, [query]);


  useEffect(() => {
    if (!urlReady.current) return;
    const sp = new URLSearchParams();
    if (category) sp.set("cat", category);
    if (debouncedQuery.trim()) sp.set("q", debouncedQuery.trim());
    if (tier !== "all") sp.set("tier", tier);
    if (cliOnly) sp.set("cli", "1");
    if (!previewOnly) sp.set("preview", "0");
    if (sortBy !== "best") sp.set("sort", sortBy);
    if (savedOnly) sp.set("saved", "1");
    const qs = sp.toString();
    const nextUrl = qs ? `${window.location.pathname}?${qs}` : window.location.pathname;
    window.history.replaceState(null, "", nextUrl);
  }, [debouncedQuery, category, tier, cliOnly, previewOnly, sortBy, savedOnly]);


  const fetchPage = useCallback(
    async (targetPage: number, append: boolean) => {
      abortRef.current?.abort();
      const controller = new AbortController();
      abortRef.current = controller;
      setLoading(true);
      try {
        const sp = new URLSearchParams({
          q: debouncedQuery,
          cat: category,
          tier,
          cli: cliOnly ? "1" : "0",
          preview: previewOnly ? "1" : "0",
          sort: sortBy,
          page: String(targetPage),
          limit: "36",
        });
        const res = await fetch(`/api/components?${sp.toString()}`, {
          cache: "no-store",
          signal: controller.signal,
        });
        if (!res.ok || controller.signal.aborted) return;
        const data = await res.json();
        if (controller.signal.aborted) return;
        setItems((prev) => {
          const incoming: CatalogComponent[] = data.items || [];
          if (!append) return incoming;
          const seen = new Set(prev.map((x) => x.id));
          return [...prev, ...incoming.filter((x) => !seen.has(x.id))];
        });
        setTotal(Number(data.total) || 0);
        setTotalVerified((prev) => Number(data.total_verified) || prev);
        setHasMore(Boolean(data.has_more));
        setPage(targetPage);
      } catch (err) {
        if ((err as Error)?.name === "AbortError") return;
      } finally {
        if (abortRef.current === controller) setLoading(false);
      }
    },
    [debouncedQuery, category, tier, cliOnly, previewOnly, sortBy]
  );


  useEffect(() => {
    if (isFirstMount.current) {
      isFirstMount.current = false;
      return;
    }
    fetchPage(1, false);
  }, [fetchPage]);


  // Pinterest-style automatic infinite scroll across all verified components
  useEffect(() => {
    if (savedOnly || !hasMore || loading) return;
    const el = sentinelRef.current;
    if (!el) return;
    const io = new IntersectionObserver(
      (entries) => {
        if (entries[0]?.isIntersecting) {
          fetchPage(page + 1, true);
        }
      },
      { rootMargin: "420px" }
    );
    io.observe(el);
    return () => io.disconnect();
  }, [savedOnly, hasMore, loading, page, fetchPage]);


  const toggleSave = (id: string) => {
    const isRemoving = savedIds.includes(id);
    setSavedIds((prev) => {
      const next = isRemoving ? prev.filter((x) => x !== id) : [...prev, id];
      try {
        localStorage.setItem(SAVED_KEY, JSON.stringify(next));
      } catch {
        // ignore storage quota errors
      }
      return next;
    });
    setSavedItemsMap((prev) => {
      const next = { ...prev };
      if (isRemoving) {
        delete next[id];
      } else {
        const found = items.find((c) => c.id === id);
        if (found) next[id] = { ...found, code: "" };
      }
      try {
        localStorage.setItem(SAVED_ITEMS_KEY, JSON.stringify(next));
      } catch {
        // ignore storage quota errors
      }
      return next;
    });
  };


  const baseItems = savedOnly
    ? savedIds
        .map((id) => savedItemsMap[id] ?? items.find((c) => c.id === id))
        .filter((c): c is CatalogComponent => {
          if (!c) return false;
          if (tier !== "all" && c.tier?.toLowerCase() !== tier) return false;
          if (cliOnly && !c.cli_install_cmd) return false;
          if (debouncedQuery.trim()) {
            const q = debouncedQuery.trim().toLowerCase();
            return (
              c.name.toLowerCase().includes(q) ||
              (c.repo || "").toLowerCase().includes(q) ||
              (c.category || "").toLowerCase().includes(q)
            );
          }
          return true;
        })
    : items;


  const displayedItems = useMemo(
    () =>
      previewOnly
        ? baseItems.filter((c) => Boolean(c.thumbnail_url && c.thumbnail_url.trim()))
        : baseItems,
    [baseItems, previewOnly]
  );


  const masonryColumns = useMemo(() => {
    const cols: Array<Array<{ item: CatalogComponent; index: number }>> = Array.from(
      { length: colCount },
      () => []
    );
    displayedItems.forEach((item, index) => {
      cols[index % colCount].push({ item, index });
    });
    return cols;
  }, [displayedItems, colCount]);
  const catSearchLower = catFilter.trim().toLowerCase();


  const renderSidebarContent = (closeOnSelect = false) => (
    <>
      <div className="space-y-1.5">
        <button
          type="button"
          onClick={() => {
            setSavedOnly(false);
            setReactBitsCat(null);
            setCategory("");
            if (closeOnSelect) setMobileDrawerOpen(false);
          }}
          className={`flex w-full items-center justify-between rounded-xl border px-3 py-2 text-[12.5px] font-bold transition ${
            !savedOnly && !reactBitsCat && !category
              ? "border-slate-900 bg-[#f4efe3] text-slate-950 studio-shadow-sm"
              : "border-transparent text-slate-600 hover:border-slate-200 hover:bg-slate-50 hover:text-slate-950"
          }`}
        >
          <span className="flex items-center gap-2">
            <Grid className="h-3.5 w-3.5" /> All Verified
          </span>
          <span className="font-mono text-[10.5px]">{formatCount(totalVerified)}</span>
        </button>


        <button
          type="button"
          onClick={() => {
            setSavedOnly(true);
            setReactBitsCat(null);
            setCategory("");
            if (closeOnSelect) setMobileDrawerOpen(false);
          }}
          className={`flex w-full items-center justify-between rounded-xl border px-3 py-2 text-[12.5px] font-bold transition ${
            savedOnly && !reactBitsCat
              ? "border-slate-900 bg-[#edf2f5] text-slate-950 studio-shadow-sm"
              : "border-transparent text-slate-600 hover:border-slate-200 hover:bg-slate-50 hover:text-slate-950"
          }`}
        >
          <span className="flex items-center gap-2">
            <Bookmark className="h-3.5 w-3.5" /> Saved
          </span>
          <span className="font-mono text-[10.5px]">{savedIds.length}</span>
        </button>
      </div>


      <div className="mt-4">
        <input
          type="search"
          value={catFilter}
          onChange={(e) => setCatFilter(e.target.value)}
          placeholder={`Filter ${Object.keys(manifest.categories).length} categories...`}
          className="h-9 w-full rounded-lg border border-slate-900/15 bg-slate-50 px-3 text-[12px] font-medium text-slate-950 placeholder:text-slate-400 outline-none focus:bg-white focus:ring-2 focus:ring-[#7baac6]"
        />
      </div>


      <div className="mt-5 space-y-3.5">
        {manifest.category_groups.map(([groupName, slugs]) => {
          const visibleSlugs = slugs.filter((s) => {
            const count = verifiedCategories[s] || 0;
            if (!count) return false;
            if (
              catSearchLower &&
              !s.includes(catSearchLower) &&
              !labelOf(s).toLowerCase().includes(catSearchLower)
            ) {
              return false;
            }
            return true;
          });
          if (!visibleSlugs.length) return null;
          const isCol = !catSearchLower && Boolean(collapsed[groupName]);


          return (
            <div key={groupName}>
              <button
                type="button"
                onClick={() => setCollapsed((p) => ({ ...p, [groupName]: !p[groupName] }))}
                className="flex w-full items-center justify-between px-2 py-1 font-mono text-[10.5px] font-bold uppercase tracking-wider text-slate-400 hover:text-slate-900"
              >
                <span>{groupName}</span>
                {isCol ? (
                  <ChevronRight className="h-3 w-3" />
                ) : (
                  <ChevronDown className="h-3 w-3" />
                )}
              </button>
              {!isCol && (
                <div className="mt-1 space-y-0.5">
                  {visibleSlugs.map((slug) => {
                    const active = !savedOnly && !reactBitsCat && category === slug;
                    const cnt = verifiedCategories[slug] || 0;
                    return (
                      <button
                        key={slug}
                        type="button"
                        onClick={() => {
                          setSavedOnly(false);
                          setReactBitsCat(null);
                          setCategory(slug);
                          if (closeOnSelect) setMobileDrawerOpen(false);
                        }}
                        className={`flex w-full items-center justify-between rounded-lg px-2.5 py-1.5 text-[12.5px] transition ${
                          active
                            ? "border border-slate-900 bg-[#f4efe3] font-bold text-slate-950"
                            : "font-medium text-slate-600 hover:bg-slate-100 hover:text-slate-950"
                        }`}
                      >
                        <span className="truncate">{labelOf(slug)}</span>
                        <span className="font-mono text-[10px] text-slate-400">
                          {formatCount(cnt)}
                        </span>
                      </button>
                    );
                  })}
                </div>
              )}
            </div>
          );
        })}

        {/* React Bits Section (right after Categories) */}
        <div className="border-t border-slate-900/10 pt-3.5">
          <div className="flex items-center justify-between px-2 py-1 font-mono text-[10.5px] font-bold uppercase tracking-wider text-slate-900">
            <span className="flex items-center gap-1.5">
              <Sparkles className="h-3 w-3 text-[#b58d37]" /> REACT BITS
            </span>
            <span className="text-[10px] text-slate-400">237</span>
          </div>
          <div className="mt-1 space-y-0.5">
            {[
              ["all", "All React Bits", 237],
              ["backgrounds", "Backgrounds", 66],
              ["micro", "Micro Interactions", 50],
              ["components", "Components", 49],
              ["animations", "Animations", 39],
              ["text-animations", "Text Animations", 33],
            ].map(([slug, label, cnt]) => {
              const s = String(slug);
              const active = reactBitsCat === s;
              return (
                <button
                  key={s}
                  type="button"
                  onClick={() => {
                    setSavedOnly(false);
                    setCategory("");
                    setReactBitsCat(s);
                    if (closeOnSelect) setMobileDrawerOpen(false);
                  }}
                  className={`flex w-full items-center justify-between rounded-lg px-2.5 py-1.5 text-[12.5px] transition ${
                    active
                      ? "border border-slate-900 bg-[#f4efe3] font-bold text-slate-950"
                      : "font-medium text-slate-600 hover:bg-slate-100 hover:text-slate-950"
                  }`}
                >
                  <span className="truncate">{label}</span>
                  <span className="font-mono text-[10px] text-slate-400">{cnt}</span>
                </button>
              );
            })}
          </div>
        </div>
      </div>
    </>
  );


  return (
    <div className="bg-grid-light mx-auto grid min-h-[calc(100vh-4rem)] max-w-[1480px] grid-cols-1 lg:grid-cols-[260px_minmax(0,1fr)]">
      {/* Desktop Sidebar */}
      <aside className="hidden border-r border-slate-900/12 bg-white px-3.5 py-5 lg:sticky lg:top-16 lg:block lg:h-[calc(100vh-4rem)] lg:overflow-y-auto">
        {renderSidebarContent(false)}
      </aside>


      {/* Mobile Category Drawer (<1024px) */}
      {mobileDrawerOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden" role="dialog" aria-modal="true" aria-label="Categories">
          <div
            className="fixed inset-0 bg-slate-950/60 backdrop-blur-xs"
            onClick={() => setMobileDrawerOpen(false)}
          />
          <div className="relative z-10 flex h-full w-[290px] max-w-[85vw] flex-col border-r border-slate-900/12 bg-white shadow-2xl">
            <div className="flex items-center justify-between border-b border-slate-900/12 px-4 py-3.5">
              <span className="font-heading text-[15px] font-extrabold text-slate-950">
                Browse Categories
              </span>
              <button
                type="button"
                onClick={() => setMobileDrawerOpen(false)}
                aria-label="Close categories"
                className="inline-flex h-8 w-8 items-center justify-center rounded-lg border border-slate-900/15 bg-slate-50 text-slate-900 hover:bg-[#f4efe3]"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="flex-1 overflow-y-auto px-3.5 py-4">
              {renderSidebarContent(true)}
            </div>
          </div>
        </div>
      )}


      {/* Main Content */}
      <main className="px-4 py-7 sm:px-8">
        {reactBitsCat !== null ? (
          <ReactBitsPanel
            activeSubCat={reactBitsCat}
            onSelectSubCat={(c) => setReactBitsCat(c)}
          />
        ) : (
        <>
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <span className="inline-flex items-center gap-1.5 rounded-md border border-slate-900/15 bg-[#f4efe3] px-2.5 py-0.5 font-mono text-[10.5px] font-bold uppercase tracking-wider text-slate-950">
              LIVE · {totalVerified.toLocaleString()} Vite-Verified
            </span>
            <h1 className="font-heading mt-2 text-3xl font-extrabold tracking-tight text-slate-950 sm:text-4xl">
              {savedOnly
                ? "Saved Components"
                : category
                ? `${labelOf(category)} Components`
                : "Full Verified Registry"}
            </h1>
            <p className="mt-1 text-[13.5px] text-slate-600">
              Showing{" "}
              <strong className="font-mono text-slate-950">{displayedItems.length}</strong> of{" "}
              <strong className="font-mono text-slate-950">
                {(savedOnly ? savedIds.length : total).toLocaleString()}
              </strong>{" "}
              {savedOnly
                ? "bookmarked components (saved locally)."
                : "matching Vite-verified components (live server search)."}
            </p>
          </div>


          <div className="inline-flex items-center rounded-xl border border-slate-900/15 bg-white p-1 studio-shadow-sm">
            <button
              type="button"
              onClick={() => setViewMode("masonry")}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-[12px] font-bold transition ${
                viewMode === "masonry"
                  ? "bg-slate-950 text-[#d7b261]"
                  : "text-slate-600 hover:text-slate-950"
              }`}
            >
              <Columns3 className="h-3.5 w-3.5" /> Masonry
            </button>
            <button
              type="button"
              onClick={() => setViewMode("grid")}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-[12px] font-bold transition ${
                viewMode === "grid"
                  ? "bg-slate-950 text-[#d7b261]"
                  : "text-slate-600 hover:text-slate-950"
              }`}
            >
              <LayoutGrid className="h-3.5 w-3.5" /> Grid
            </button>
          </div>
        </div>


        {/* Search & Filters Bar */}
        <div className="sticky top-[4.5rem] z-30 mt-6 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-900/15 bg-white/95 p-3 backdrop-blur-md studio-shadow-sm">
          <div className="relative min-w-[220px] max-w-md flex-1">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input
              ref={searchInputRef}
              type="search"
              value={query}
              onChange={(e) => {
                const next = e.target.value;
                setQuery(next);
                if (next.trim()) {
                  if (category) setCategory("");
                  if (savedOnly) setSavedOnly(false);
                  if (tier !== "all") setTier("all");
                  if (cliOnly) setCliOnly(false);
                }
              }}
              placeholder={`Search all ${totalVerified.toLocaleString()} verified components...`}
              className="h-9 w-full rounded-lg border border-slate-900/10 bg-slate-50 pl-9 pr-14 text-[13px] font-medium text-slate-950 placeholder:text-slate-400 outline-none focus:border-slate-900 focus:bg-white"
            />
            {query ? (
              <button
                type="button"
                onClick={() => setQuery("")}
                aria-label="Clear search"
                className="absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-900"
              >
                <X className="h-4 w-4" />
              </button>
            ) : (
              <kbd className="pointer-events-none absolute right-2.5 top-1/2 hidden -translate-y-1/2 items-center rounded border border-slate-300 bg-white px-1.5 py-0.5 font-mono text-[10px] font-bold text-slate-400 sm:inline-flex">
                ⌘K
              </kbd>
            )}
          </div>


          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => setMobileDrawerOpen(true)}
              className={`inline-flex h-9 items-center gap-1.5 rounded-lg border px-3 text-[12px] font-bold transition lg:hidden ${
                category || savedOnly
                  ? "border-slate-900 bg-[#f4efe3] text-slate-950"
                  : "border-slate-900 bg-white text-slate-900 hover:bg-slate-100"
              }`}
            >
              <SlidersHorizontal className="h-3.5 w-3.5" />
              {savedOnly ? "Saved" : category ? labelOf(category) : "Categories"}
            </button>


            <div className="inline-flex rounded-lg border border-slate-900/15 bg-slate-100 p-0.5">
              {(["all", "pro", "plus", "std"] as const).map((t) => (
                <button
                  key={t}
                  type="button"
                  onClick={() => setTier(t)}
                  className={`rounded-md px-2.5 py-1 font-mono text-[11px] font-bold uppercase transition ${
                    tier === t
                      ? "bg-slate-950 text-[#d7b261]"
                      : "text-slate-600 hover:text-slate-950"
                  }`}
                >
                  {t}
                </button>
              ))}
            </div>


            <button
              type="button"
              onClick={() => setCliOnly((p) => !p)}
              aria-pressed={cliOnly}
              className={`h-9 rounded-lg border px-3 text-[12px] font-bold transition ${
                cliOnly
                  ? "border-slate-900 bg-[#edf2f5] text-slate-950"
                  : "border-slate-200 bg-white text-slate-600 hover:border-slate-900 hover:text-slate-950"
              }`}
            >
              CLI Only
            </button>


            <select
              value={sortBy}
              onChange={(e) => setSortBy(e.target.value as "best" | "stars" | "dom")}
              className="h-9 rounded-lg border border-slate-900/15 bg-white px-2.5 text-[12px] font-bold text-slate-950 outline-none"
            >
              <option value="best">Best Tier (PRO → PLUS)</option>
              <option value="stars">Most Stars</option>
              <option value="dom">DOM Richness</option>
            </select>
          </div>
        </div>


        {/* Gallery */}
        {loading && items.length === 0 ? (
          <div className="mt-16 flex flex-col items-center justify-center gap-3 text-slate-500">
            <Loader2 className="h-7 w-7 animate-spin text-slate-900" />
            <span className="font-mono text-[12.5px]">Searching verified registry...</span>
          </div>
        ) : displayedItems.length ? (
          <>
            {viewMode === "masonry" ? (
              <div className="mt-7 flex items-start gap-5">
                {masonryColumns.map((col, colIdx) => (
                  <div
                    key={colIdx}
                    className="flex min-w-0 flex-1 flex-col gap-5 [&>*]:mb-0"
                  >
                    {col.map(({ item, index }) => (
                      <ComponentCard
                        key={item.id}
                        item={item}
                        saved={savedIds.includes(item.id)}
                        onToggleSave={toggleSave}
                        variant="masonry"
                        index={index}
                      />
                    ))}
                  </div>
                ))}
              </div>
            ) : (
              <div className="mt-7 grid gap-5 sm:grid-cols-2 xl:grid-cols-3">
                {displayedItems.map((item, idx) => (
                  <ComponentCard
                    key={item.id}
                    item={item}
                    saved={savedIds.includes(item.id)}
                    onToggleSave={toggleSave}
                    variant="grid"
                    index={idx}
                  />
                ))}
              </div>
            )}


            {!savedOnly && hasMore && (
              <div ref={sentinelRef} className="mt-10 flex justify-center">
                <button
                  type="button"
                  disabled={loading}
                  onClick={() => fetchPage(page + 1, true)}
                  className="inline-flex h-12 items-center gap-2 rounded-xl border border-slate-900/15 bg-[#f4efe3] px-7 text-[14px] font-extrabold text-slate-950 studio-shadow-sm transition hover:-translate-y-0.5 hover:bg-[#edf2f5] disabled:opacity-60"
                >
                  {loading ? (
                    <>
                      <Loader2 className="h-4 w-4 animate-spin" /> Loading next 36...
                    </>
                  ) : (
                    <>
                      Load More ({(total - items.length).toLocaleString()} of {total.toLocaleString()} remaining)
                    </>
                  )}
                </button>
              </div>
            )}
          </>
        ) : (
          <div className="mt-10 rounded-2xl border border-dashed border-slate-300 bg-white px-6 py-16 text-center">
            <p className="font-heading text-lg font-bold text-slate-900">
              {savedOnly
                ? savedIds.length > 0
                  ? "No saved components match your current filters."
                  : "No saved components yet."
                : "No components match your current filters."}
            </p>
            <p className="mt-1 text-[13.5px] text-slate-500">
              {savedOnly
                ? "Hover any card and click the bookmark icon to save it here."
                : "Try clearing search or switching tier/category."}
            </p>
          </div>
        )}
        </>
        )}
      </main>
    </div>
  );
}