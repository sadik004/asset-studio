"use client";


import { motion } from "framer-motion";
import { Bookmark, Check, Copy, ExternalLink, Star } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { formatCount, labelOf, ownerOf } from "@/lib/catalog";
import type { CatalogComponent } from "@/lib/types";
import { ComponentThumbnail } from "./component-thumbnail";


interface Props {
  item: CatalogComponent;
  saved?: boolean;
  onToggleSave?: (id: string) => void;
  variant?: "masonry" | "grid";
  index?: number;
}


export function ComponentCard({
  item,
  saved = false,
  onToggleSave,
  variant = "grid",
  index = 0,
}: Props) {
  const [copied, setCopied] = useState(false);
  const [avatarFailed, setAvatarFailed] = useState(false);
  const owner = ownerOf(item.repo);


  // Subtle deterministic height rhythm for Pinterest-style Masonry mode
  const heights = ["h-44", "h-56", "h-48", "h-60", "h-44", "h-52"];
  const previewHeight =
    variant === "masonry" ? heights[index % heights.length] : "aspect-[16/10]";


  const handleCopy = async (e: React.MouseEvent) => {
    e.preventDefault();
    e.stopPropagation();
    if (!item.cli_install_cmd) return;
    try {
      await navigator.clipboard.writeText(item.cli_install_cmd);
      setCopied(true);
      setTimeout(() => setCopied(false), 1600);
    } catch {
      // clipboard unavailable
    }
  };


  const handleBookmark = (e: React.MouseEvent) => {
    e.preventDefault();
    e.stopPropagation();
    onToggleSave?.(item.id);
  };


  return (
    <motion.div
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.24, delay: Math.min(index * 0.015, 0.16), ease: [0.22, 1, 0.36, 1] }}
      className={variant === "masonry" ? "mb-5 inline-block w-full break-inside-avoid" : ""}
    >
      <Link
        href={`/c/${encodeURIComponent(item.id)}`}
        className="motion-card group flex flex-col overflow-hidden rounded-2xl border border-slate-200/90 bg-white studio-shadow-sm"
      >
        <div
          className={`relative w-full overflow-hidden border-b border-slate-200/80 bg-[#0b0e14] ${previewHeight}`}
        >
          <div className="h-full w-full transition-transform duration-300 ease-out group-hover:scale-[1.03]">
            <ComponentThumbnail item={item} priority={index < 6} />
          </div>


          {/* Floating tier + category badges */}
          <div className="pointer-events-none absolute left-2.5 top-2.5 z-10 flex items-center gap-1.5">
            {item.tier === "pro" && (
              <span className="rounded-md border border-slate-900 bg-[#f4efe3] px-1.5 py-0.5 font-mono text-[9.5px] font-bold uppercase text-slate-950">
                PRO
              </span>
            )}
            {item.tier === "plus" && (
              <span className="rounded-md border border-slate-900 bg-[#edf2f5] px-1.5 py-0.5 font-mono text-[9.5px] font-bold uppercase text-slate-950">
                PLUS
              </span>
            )}
            <span className="rounded-md border border-white/20 bg-slate-950/75 px-1.5 py-0.5 font-mono text-[9.5px] font-semibold text-white backdrop-blur">
              {labelOf(item.category)}
            </span>
          </div>


          {/* Hover actions bar */}
          <div className="absolute inset-x-0 bottom-0 z-20 flex items-center justify-between gap-2 bg-gradient-to-t from-black/85 via-black/40 to-transparent p-3 opacity-0 transition-opacity duration-200 group-hover:opacity-100">
            {item.cli_install_cmd ? (
              <button
                type="button"
                onClick={handleCopy}
                className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-slate-900 bg-[#f4efe3] px-3 text-[11px] font-bold text-slate-950 transition hover:bg-[#edf2f5]"
              >
                {copied ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
                {copied ? "Copied!" : "Copy CLI"}
              </button>
            ) : (
              <span />
            )}


            <div className="flex items-center gap-1.5">
              {onToggleSave && (
                <button
                  type="button"
                  onClick={handleBookmark}
                  aria-label="Bookmark component"
                  className={`inline-flex h-8 w-8 items-center justify-center rounded-lg border border-white/20 bg-black/70 backdrop-blur transition hover:scale-105 ${
                    saved ? "text-[#d7b261]" : "text-white hover:text-[#d7b261]"
                  }`}
                >
                  <Bookmark className="h-3.5 w-3.5" fill={saved ? "currentColor" : "none"} />
                </button>
              )}
              <button
                type="button"
                onClick={(e) => {
                  e.preventDefault();
                  e.stopPropagation();
                  window.open(
                    `https://github.com/${item.repo}/search?q=${encodeURIComponent(item.name)}`,
                    "_blank",
                    "noopener,noreferrer"
                  );
                }}
                aria-label="Open on GitHub"
                className="inline-flex h-8 w-8 items-center justify-center rounded-lg border border-white/20 bg-black/70 text-white backdrop-blur transition hover:scale-105 hover:text-[#67c2e8]"
              >
                <ExternalLink className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>
        </div>


        {/* Crisp card footer */}
        <div className="p-3.5">
          <div className="flex items-start justify-between gap-2">
            <div className="flex min-w-0 items-center gap-2.5">
              {!avatarFailed && owner ? (
                <img
                  src={`https://github.com/${encodeURIComponent(owner)}.png?size=64`}
                  alt={owner}
                  loading="lazy"
                  onError={() => setAvatarFailed(true)}
                  className="h-7 w-7 shrink-0 rounded-lg border border-slate-200 bg-slate-100 object-cover"
                />
              ) : (
                <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg border border-slate-200 bg-slate-100 font-mono text-[10px] font-bold uppercase text-slate-600">
                  {(owner || "?").slice(0, 2)}
                </div>
              )}
              <div className="min-w-0">
                <div className="font-heading truncate text-[14px] font-extrabold tracking-tight text-slate-950 transition group-hover:text-[#0284c7]">
                  {item.name}
                </div>
                <div className="truncate text-[11.5px] font-medium text-slate-500">
                  {item.repo}
                </div>
              </div>
            </div>


            <span className="inline-flex shrink-0 items-center gap-1 rounded-md border border-slate-200 bg-slate-50 px-1.5 py-0.5 font-mono text-[11px] font-bold text-slate-700">
              <Star className="h-3 w-3 fill-amber-400 text-amber-500" />
              {formatCount(item.stars)}
            </span>
          </div>


          <div className="mt-2.5 flex flex-wrap items-center gap-1.5 border-t border-slate-100 pt-2.5 font-mono text-[10px] font-semibold">
            <span className="rounded bg-emerald-50 px-1.5 py-0.5 text-emerald-700">
              ✓ {item.dom_nodes} nodes
            </span>
            <span className="rounded bg-slate-100 px-1.5 py-0.5 text-slate-600">
              {item.license}
            </span>
            <span className="rounded bg-slate-100 px-1.5 py-0.5 text-slate-500">
              {item.line_count}L
            </span>
          </div>
        </div>
      </Link>
    </motion.div>
  );
}