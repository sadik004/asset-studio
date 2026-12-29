"use client";

import { ChevronDown, ChevronRight, Menu, Search, X } from "lucide-react";
import Link from "next/link";
import { useEffect, useMemo, useRef, useState } from "react";
import {
  RB_CATEGORY_META,
  RB_CATEGORY_ORDER,
  type RbCategorySlug,
  type RbComponentSummary,
} from "@/lib/reactbits-types";

interface Props {
  byCategory: Record<RbCategorySlug, RbComponentSummary[]>;
  activeCategory: RbCategorySlug;
  activeSlug: string;
}

export function RbSidebar({ byCategory, activeCategory, activeSlug }: Props) {
  const [filter, setFilter] = useState("");
  const [mobileOpen, setMobileOpen] = useState(false);
  const [collapsed, setCollapsed] = useState<Record<string, boolean>>({});
  const activeLinkRef = useRef<HTMLAnchorElement | null>(null);

  useEffect(() => {
    setMobileOpen(false);
    setCollapsed((prev) => ({ ...prev, [activeCategory]: false }));
    const t = setTimeout(() => {
      activeLinkRef.current?.scrollIntoView({ block: "nearest", behavior: "smooth" });
    }, 60);
    return () => clearTimeout(t);
  }, [activeCategory, activeSlug]);

  const q = filter.trim().toLowerCase();

  const filteredGroups = useMemo(() => {
    return RB_CATEGORY_ORDER.map((cat) => {
      const list = byCategory[cat] || [];
      const matched = q
        ? list.filter(
            (x) =>
              x.title.toLowerCase().includes(q) ||
              x.slug.toLowerCase().includes(q) ||
              x.dependencies.some((d) => d.toLowerCase().includes(q))
          )
        : list;
      return { cat, meta: RB_CATEGORY_META[cat], items: matched };
    });
  }, [byCategory, q]);

  const sidebarContent = (
    <div className="flex h-full flex-col">
      {/* Sidebar Search */}
      <div className="border-b border-[#271E37] p-3">
        <div className="relative">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[#9E95B0]" />
          <input
            type="search"
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
            placeholder="Filter sidebar..."
            className="h-8 w-full rounded-lg border border-[#271E37] bg-[#0D0716] pl-8 pr-7 text-[12.5px] text-white placeholder:text-[#9E95B0]/70 outline-none focus:border-[#5227FF]"
          />
          {filter && (
            <button
              type="button"
              onClick={() => setFilter("")}
              className="absolute right-2 top-1/2 -translate-y-1/2 text-[#9E95B0] hover:text-white"
            >
              <X className="h-3 w-3" />
            </button>
          )}
        </div>
      </div>

      {/* Category Accordions */}
      <nav className="rb-scrollbar flex-1 overflow-y-auto px-2.5 py-3">
        {filteredGroups.map(({ cat, meta, items }) => {
          if (q && items.length === 0) return null;
          const isCollapsed = !q && Boolean(collapsed[cat]);
          return (
            <div key={cat} className="mb-4">
              <button
                type="button"
                onClick={() => setCollapsed((p) => ({ ...p, [cat]: !p[cat] }))}
                className="flex w-full items-center justify-between rounded-lg px-2 py-1.5 text-left text-[11.5px] font-bold uppercase tracking-[0.08em] text-[#B497CF] transition hover:bg-[#0D0716] hover:text-white"
              >
                <span className="flex items-center gap-1.5">
                  {isCollapsed ? (
                    <ChevronRight className="h-3.5 w-3.5 text-[#9E95B0]" />
                  ) : (
                    <ChevronDown className="h-3.5 w-3.5 text-[#9E95B0]" />
                  )}
                  {meta.label}
                </span>
                <span className="font-mono text-[10.5px] text-[#9E95B0]">{items.length}</span>
              </button>

              {!isCollapsed && (
                <ul className="mt-1 space-y-0.5 border-l border-[#271E37] pl-2">
                  {items.map((item) => {
                    const isActive = item.category === activeCategory && item.slug === activeSlug;
                    return (
                      <li key={item.id}>
                        <Link
                          ref={isActive ? activeLinkRef : undefined}
                          href={`/reactbits/${item.category}/${item.slug}`}
                          className={`relative flex items-center justify-between rounded-lg px-2.5 py-1.5 text-[13px] transition ${
                            isActive
                              ? "bg-[#170D28] font-semibold text-white before:absolute before:-left-[9px] before:top-1.5 before:bottom-1.5 before:w-[2px] before:rounded-full before:bg-[#5227FF]"
                              : "text-[#9E95B0] hover:bg-[#0D0716] hover:text-[#ECECEF]"
                          }`}
                        >
                          <span className="truncate">{item.title}</span>
                        </Link>
                      </li>
                    );
                  })}
                </ul>
              )}
            </div>
          );
        })}
      </nav>
    </div>
  );

  return (
    <>
      {/* Mobile Sidebar Toggle Bar */}
      <div className="flex items-center justify-between border-b border-[#271E37] bg-[#06040D] px-4 py-2.5 lg:hidden">
        <button
          type="button"
          onClick={() => setMobileOpen(true)}
          className="inline-flex items-center gap-2 rounded-lg border border-[#271E37] bg-[#0D0716] px-3 py-1.5 text-[12.5px] font-semibold text-white"
        >
          <Menu className="h-4 w-4 text-[#B497CF]" />
          Browse 237 Components
        </button>
        <span className="font-mono text-[11px] text-[#9E95B0]">
          {RB_CATEGORY_META[activeCategory].label}
        </span>
      </div>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div
          className="fixed inset-0 z-50 flex bg-black/75 backdrop-blur-sm lg:hidden"
          onClick={() => setMobileOpen(false)}
        >
          <div
            className="flex h-full w-72 flex-col border-r border-[#271E37] bg-[#060010]"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between border-b border-[#271E37] px-4 py-3">
              <span className="text-[13.5px] font-bold text-white">Components</span>
              <button
                type="button"
                onClick={() => setMobileOpen(false)}
                className="rounded-lg p-1 text-[#9E95B0] hover:bg-[#130B20] hover:text-white"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="min-h-0 flex-1">{sidebarContent}</div>
          </div>
        </div>
      )}

      {/* Desktop Sticky 240px Sidebar */}
      <aside className="sticky top-16 hidden h-[calc(100vh-4rem)] w-[240px] shrink-0 border-r border-[#271E37] bg-[#060010] lg:block">
        {sidebarContent}
      </aside>
    </>
  );
}
