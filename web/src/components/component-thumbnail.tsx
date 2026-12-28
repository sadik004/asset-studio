"use client";


import { useEffect, useState } from "react";
import type { CatalogComponent } from "@/lib/types";
import { ownerOf, labelOf } from "@/lib/catalog";


/**
 * Real visual preview surface.
 * 1) Always renders the real Vite-captured PNG screenshot (`thumbnail_url`) when available.
 * 2) Falls back cleanly to a UNIQUE component-specific preview card if no screenshot
 *    exists or if the image fails to load (`onError`).
 */
export function ComponentThumbnail({
  item,
  priority = false,
}: {
  item: CatalogComponent;
  compact?: boolean;
  priority?: boolean;
}) {
  const [imgError, setImgError] = useState(false);


  useEffect(() => {
    setImgError(false);
  }, [item.thumbnail_url]);


  if (item.thumbnail_url && !imgError) {
    return (
      <img
        src={item.thumbnail_url}
        alt={item.name}
        loading={priority ? "eager" : "lazy"}
        fetchPriority={priority ? "high" : "auto"}
        decoding={priority ? "sync" : "async"}
        onError={() => setImgError(true)}
        className="h-full w-full object-cover object-top transition duration-300 group-hover:scale-[1.02]"
      />
    );
  }


  const owner = ownerOf(item.repo || "");
  const palettes = [
    "from-sky-500/20 via-indigo-500/10 to-transparent",
    "from-amber-400/20 via-yellow-500/10 to-transparent",
    "from-emerald-500/20 via-teal-500/10 to-transparent",
    "from-fuchsia-500/20 via-purple-500/10 to-transparent",
    "from-rose-500/20 via-orange-500/10 to-transparent",
    "from-cyan-500/20 via-sky-500/10 to-transparent",
  ];
  let hash = 0;
  const key = item.id || item.name || "";
  for (let i = 0; i < key.length; i++) hash = (hash * 31 + key.charCodeAt(i)) | 0;
  const grad = palettes[Math.abs(hash) % palettes.length];


  return (
    <div className="relative flex h-full w-full flex-col justify-between overflow-hidden bg-[#0a0d14] p-4 text-white">
      <div className={`pointer-events-none absolute inset-0 bg-gradient-to-br ${grad}`} />
      <div
        className="pointer-events-none absolute inset-0 opacity-20"
        style={{
          backgroundImage:
            "linear-gradient(to right, rgba(255,255,255,0.08) 1px, transparent 1px), linear-gradient(to bottom, rgba(255,255,255,0.08) 1px, transparent 1px)",
          backgroundSize: "24px 24px",
        }}
      />


      <div className="relative z-10 flex items-center justify-end gap-1.5 font-mono text-[10px] text-zinc-400">
        <span className="rounded bg-white/10 px-1.5 py-0.5 text-emerald-300">
          ✓ {item.dom_nodes} nodes
        </span>
      </div>


      <div className="relative z-10 my-auto">
        <div className="font-mono text-[10px] font-semibold uppercase tracking-wider text-[#7dd3fc]">
          {labelOf(item.category)} · {owner}
        </div>
        <div className="font-heading mt-1 line-clamp-2 text-[18px] font-extrabold leading-tight tracking-tight text-white">
          {item.name}
        </div>
      </div>


      <div className="relative z-10 truncate rounded-md border border-white/10 bg-black/45 px-2.5 py-1.5 font-mono text-[10px] text-zinc-300 backdrop-blur transition-opacity duration-150 group-hover:opacity-0">
        {item.cli_install_cmd || item.file_path}
      </div>
    </div>
  );
}