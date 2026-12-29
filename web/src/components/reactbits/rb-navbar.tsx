"use client";

import { ArrowLeft, ArrowRight, Command, Search, Sparkles, X } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";
import { RB_CATEGORY_META, type RbComponentSummary } from "@/lib/reactbits-types";

interface Props {
  items: RbComponentSummary[];
  total: number;
}

export function RbNavbar({ items, total }: Props) {
  const pathname = usePathname();
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [activeIdx, setActiveIdx] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);

  const firstDocHref = items[0]
    ? `/reactbits/${items[0].category}/${items[0].slug}`
    : "/reactbits";
  const firstBg = items.find((x) => x.category === "backgrounds");
  const firstBgHref = firstBg
    ? `/reactbits/${firstBg.category}/${firstBg.slug}`
    : "/reactbits#directory";

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setOpen((prev) => !prev);
      } else if (e.key === "Escape") {
        setOpen(false);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  useEffect(() => {
    if (open) {
      setQuery("");
      setActiveIdx(0);
      setTimeout(() => inputRef.current?.focus(), 20);
    }
  }, [open]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return items.slice(0, 14);
    return items
      .filter(
        (x) =>
          x.title.toLowerCase().includes(q) ||
          x.slug.toLowerCase().includes(q) ||
          x.category.toLowerCase().includes(q) ||
          x.description.toLowerCase().includes(q) ||
          x.dependencies.some((d) => d.toLowerCase().includes(q))
      )
      .slice(0, 20);
  }, [items, query]);

  const go = (item: RbComponentSummary) => {
    setOpen(false);
    router.push(`/reactbits/${item.category}/${item.slug}`);
  };

  return (
    <>
      <header className="sticky top-0 z-50 h-16 border-b border-[#271E37] bg-[#060010]/85 backdrop-blur-xl">
        <div className="mx-auto flex h-full max-w-[1440px] items-center justify-between gap-4 px-4 sm:px-6">
          {/* Left: Back to Asset Studio + React Bits Brand */}
          <div className="flex items-center gap-3 sm:gap-5">
            <Link
              href="/explore"
              className="inline-flex items-center gap-1.5 rounded-full border border-[#271E37] bg-[#0D0716] px-2.5 py-1 text-[11.5px] font-medium text-[#9E95B0] transition hover:border-[#B497CF]/40 hover:text-white"
              title="Back to Asset Studio"
            >
              <ArrowLeft className="h-3 w-3" />
              <span className="hidden sm:inline">Asset Studio</span>
            </Link>

            <Link href="/reactbits" className="group flex items-center gap-2.5">
              <span className="relative flex h-7 w-7 items-center justify-center rounded-lg bg-gradient-to-br from-[#5227FF] via-[#8B5CF6] to-[#FF9FFC] shadow-[0_0_20px_rgba(82,39,255,0.55)] transition group-hover:scale-105">
                <Sparkles className="h-3.5 w-3.5 text-white" />
              </span>
              <span className="text-[16px] font-bold tracking-[-0.03em] text-white">
                React Bits
              </span>
            </Link>

            <nav className="hidden items-center gap-1 md:flex">
              {[
                { href: "/reactbits", label: "Home", exact: true },
                {
                  href: firstDocHref,
                  label: "Docs",
                  matchPrefix: "/reactbits/",
                  excludePrefix: "/reactbits/blocks",
                },
                { href: "/reactbits#directory", label: "Components" },
                {
                  href: "/reactbits/blocks",
                  label: "Blocks",
                  matchPrefix: "/reactbits/blocks",
                },
                { href: firstBgHref, label: "Backgrounds" },
              ].map((link) => {
                const isActive = link.exact
                  ? pathname === "/reactbits"
                  : link.matchPrefix
                  ? Boolean(
                      pathname?.startsWith(link.matchPrefix) &&
                        (!link.excludePrefix ||
                          !pathname.startsWith(link.excludePrefix))
                    )
                  : false;
                return (
                  <Link
                    key={link.label}
                    href={link.href}
                    className={`rounded-full px-3.5 py-1.5 text-[13.5px] font-medium transition ${
                      isActive
                        ? "bg-[#130B20] text-white"
                        : "text-[#9E95B0] hover:bg-[#0D0716] hover:text-white"
                    }`}
                  >
                    {link.label}
                  </Link>
                );
              })}
            </nav>
          </div>

          {/* Right: Cmd+K Search + Local Vault Badge */}
          <div className="flex items-center gap-2.5">
            <button
              type="button"
              onClick={() => setOpen(true)}
              className="flex h-9 items-center gap-2.5 rounded-full border border-[#271E37] bg-[#0D0716] px-3.5 text-[12.5px] text-[#9E95B0] transition hover:border-[#B497CF]/40 hover:text-white"
            >
              <Search className="h-3.5 w-3.5 text-[#B497CF]" />
              <span className="hidden sm:inline">Search components...</span>
              <kbd className="hidden items-center gap-0.5 rounded-md border border-[#271E37] bg-[#130B20] px-1.5 py-0.5 font-mono text-[10px] text-[#B497CF] sm:inline-flex">
                <Command className="h-2.5 w-2.5" />K
              </kbd>
            </button>

            <Link
              href={firstDocHref}
              className="inline-flex h-9 items-center gap-1.5 rounded-full border border-[#5227FF]/60 bg-[#5227FF]/15 px-3.5 text-[12px] font-semibold text-[#ECECEF] transition hover:bg-[#5227FF] hover:text-white"
            >
              <span className="h-1.5 w-1.5 rounded-full bg-[#4ADE80] shadow-[0_0_8px_#4ADE80]" />
              <span className="font-mono">{total}</span>
              <span className="hidden sm:inline">Local</span>
            </Link>
          </div>
        </div>
      </header>

      {/* Global Cmd+K Modal */}
      {open && (
        <div
          className="fixed inset-0 z-[100] flex items-start justify-center bg-black/75 px-4 pt-[12vh] backdrop-blur-md"
          onClick={() => setOpen(false)}
        >
          <div
            role="dialog"
            aria-modal="true"
            aria-label="Search React Bits"
            className="w-full max-w-xl overflow-hidden rounded-2xl border border-[#271E37] bg-[#0D0716] shadow-[0_24px_80px_rgba(0,0,0,0.8),0_0_40px_rgba(82,39,255,0.2)]"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center gap-3 border-b border-[#271E37] px-4 py-3.5">
              <Search className="h-4 w-4 text-[#B497CF]" />
              <input
                ref={inputRef}
                type="text"
                value={query}
                onChange={(e) => {
                  setQuery(e.target.value);
                  setActiveIdx(0);
                }}
                onKeyDown={(e) => {
                  if (e.key === "ArrowDown") {
                    e.preventDefault();
                    setActiveIdx((i) => Math.min(i + 1, Math.max(filtered.length - 1, 0)));
                  } else if (e.key === "ArrowUp") {
                    e.preventDefault();
                    setActiveIdx((i) => Math.max(i - 1, 0));
                  } else if (e.key === "Enter" && filtered[activeIdx]) {
                    e.preventDefault();
                    go(filtered[activeIdx]);
                  }
                }}
                placeholder="Search 237 React Bits (BlurText, Aurora, Dock, gsap, ogl)..."
                className="flex-1 bg-transparent text-[14px] text-white placeholder:text-[#9E95B0]/70 outline-none"
              />
              <button
                type="button"
                onClick={() => setOpen(false)}
                className="rounded-lg p-1 text-[#9E95B0] hover:bg-[#130B20] hover:text-white"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="rb-scrollbar max-h-[55vh] overflow-y-auto p-2">
              {filtered.length === 0 ? (
                <div className="py-10 text-center text-[13px] text-[#9E95B0]">
                  No React Bits matched &ldquo;{query}&rdquo;.
                </div>
              ) : (
                filtered.map((item, idx) => {
                  const active = idx === activeIdx;
                  const meta = RB_CATEGORY_META[item.category];
                  return (
                    <Link
                      key={item.id}
                      href={`/reactbits/${item.category}/${item.slug}`}
                      onMouseEnter={() => setActiveIdx(idx)}
                      onClick={() => setOpen(false)}
                      className={`flex w-full items-center justify-between gap-3 rounded-xl px-3 py-2.5 text-left transition ${
                        active
                          ? "bg-[#170D28] text-white ring-1 ring-[#5227FF]/50"
                          : "text-[#ECECEF] hover:bg-[#130B20]"
                      }`}
                    >
                      <div className="min-w-0">
                        <div className="flex items-center gap-2">
                          <span className="truncate text-[13.5px] font-semibold">
                            {item.title}
                          </span>
                          <span className="rounded-full border border-[#271E37] bg-[#060010] px-2 py-0.5 font-mono text-[10px] text-[#B497CF]">
                            {meta.shortLabel}
                          </span>
                        </div>
                        {item.description && (
                          <p className="mt-0.5 truncate text-[12px] text-[#9E95B0]">
                            {item.description}
                          </p>
                        )}
                      </div>
                      <ArrowRight
                        className={`h-3.5 w-3.5 shrink-0 transition ${
                          active ? "translate-x-0.5 text-[#B84DFF]" : "text-[#9E95B0]/40"
                        }`}
                      />
                    </Link>
                  );
                })
              )}
            </div>

            <div className="flex items-center justify-between border-t border-[#271E37] bg-[#060010]/70 px-4 py-2 font-mono text-[10.5px] text-[#9E95B0]">
              <span>↑↓ Navigate · Enter Open · Esc Close</span>
              <span>{total} local components</span>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
