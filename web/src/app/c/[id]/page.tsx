import { ComponentCard } from "@/components/component-card";
import { DetailClient } from "@/components/detail-client";
import { SiteFooter } from "@/components/site-footer";
import { SiteHeader } from "@/components/site-header";
import {
  formatCount,
  getComponentById,
  labelOf,
  ownerOf,
} from "@/lib/catalog";
import type { CatalogComponent } from "@/lib/types";
import { isPurgedComponentId, loadVerifiedStore } from "@/lib/verified-store";
import { ArrowLeft, ExternalLink, ShieldCheck, Star } from "lucide-react";
import Link from "next/link";
import { notFound } from "next/navigation";

export const dynamic = "force-dynamic";

async function fetchFullComponent(id: string): Promise<CatalogComponent | null> {
  if (isPurgedComponentId(id)) return null;

  const verifiedItem = loadVerifiedStore().items.find((c) => c.id === id);
  const seedItem = getComponentById(id);
  const base = verifiedItem || seedItem || null;

  try {
    const viewerBase = (process.env.ASSET_VIEWER_URL || "http://127.0.0.1:8787").replace(/\/+$/, "");
    const res = await fetch(`${viewerBase}/api/component/${encodeURIComponent(id)}`, {
      cache: "no-store",
      signal: AbortSignal.timeout(4000),
    });
    if (res.ok) {
      const full = await res.json();
      const rawTags: string[] = Array.isArray(full.stack_tags) ? full.stack_tags : [];
      const tier = rawTags.includes("tier:pro")
        ? "pro"
        : rawTags.includes("tier:plus")
        ? "plus"
        : base?.tier || "std";

      return {
        id: full.id || id,
        name: full.name || base?.name || id,
        repo: full.repo || base?.repo || "",
        license: full.license || base?.license || "MIT",
        stars: Number(full.stars ?? base?.stars ?? 0),
        category: base?.category || full.category || "block",
        base_category: full.category || base?.base_category || "block",
        tier,
        dom_nodes: Number(full.dom_nodes ?? base?.dom_nodes ?? 0),
        line_count: Number(full.line_count ?? base?.line_count ?? 0),
        file_path: full.file_path || base?.file_path || "",
        stack_tags: rawTags.filter((t) => !t.startsWith("tier:")),
        cli_install_cmd: full.cli_install_cmd || base?.cli_install_cmd || "",
        npm_deps: Array.isArray(full.npm_deps) ? full.npm_deps : base?.npm_deps || [],
        code: typeof full.code === "string" && full.code.length > 0 ? full.code : base?.code || "",
        thumbnail_url: verifiedItem?.thumbnail_url || seedItem?.thumbnail_url,
      };
    }
  } catch {
    // Fallback cleanly to local verified store / seed snapshot
  }

  return base;
}

export default async function ComponentDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  let decoded: string;
  try {
    decoded = decodeURIComponent(id);
  } catch {
    notFound();
  }
  const item = await fetchFullComponent(decoded);
  if (!item) notFound();

  // Strictly select ONLY non-purged components that have verified >=4500B PNG thumbnails
  const allVerifiedWithRealThumb = loadVerifiedStore().items.filter(
    (c) => c.id !== item.id && Boolean(c.thumbnail_url) && !isPurgedComponentId(c.id)
  );
  const tierWeight = { pro: 2, plus: 1, std: 0 } as const;

  const sameCatOrRepo = allVerifiedWithRealThumb
    .filter((c) => c.category === item.category || c.repo === item.repo)
    .sort(
      (a, b) =>
        Number(b.category === item.category) - Number(a.category === item.category) ||
        tierWeight[b.tier] - tierWeight[a.tier] ||
        b.stars - a.stars ||
        b.dom_nodes - a.dom_nodes
    );

  const related: CatalogComponent[] = [...sameCatOrRepo.slice(0, 3)];
  if (related.length < 3) {
    const chosen = new Set(related.map((r) => r.id));
    const backfill = allVerifiedWithRealThumb
      .filter((c) => !chosen.has(c.id))
      .sort((a, b) => tierWeight[b.tier] - tierWeight[a.tier] || b.stars - a.stars || b.dom_nodes - a.dom_nodes);
    for (const cand of backfill) {
      if (related.length >= 3) break;
      related.push(cand);
    }
  }

  const owner = ownerOf(item.repo);

  return (
    <div className="min-h-screen bg-[var(--bg)] text-[var(--text)]">
      <SiteHeader />

      <main className="mx-auto max-w-7xl px-4 py-8 sm:px-6">
        <Link
          href="/explore"
          className="mb-6 inline-flex items-center gap-1.5 text-[12.5px] font-medium text-slate-500 transition hover:text-slate-950"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          Back to Registry
        </Link>

        <div className="grid gap-8 lg:grid-cols-[minmax(0,1fr)_300px]">
          <div className="min-w-0">
            <div className="mb-5 flex flex-wrap items-center justify-between gap-4">
              <div>
                <div className="flex flex-wrap items-center gap-2.5">
                  <h1 className="font-heading text-2xl font-extrabold tracking-tight text-slate-950 sm:text-3xl">
                    {item.name}
                  </h1>
                  {item.tier === "pro" && (
                    <span className="rounded border border-slate-900 bg-[#fde047] px-2 py-0.5 font-mono text-[10px] font-bold uppercase text-slate-950">
                      PRO
                    </span>
                  )}
                  {item.tier === "plus" && (
                    <span className="rounded border border-slate-900 bg-[#7dd3fc] px-2 py-0.5 font-mono text-[10px] font-bold uppercase text-slate-950">
                      PLUS
                    </span>
                  )}
                </div>
                <p className="mt-1 text-[13px] text-slate-500">
                  Category:{" "}
                  <Link
                    href={`/explore?cat=${encodeURIComponent(item.category)}`}
                    className="font-semibold text-slate-900 underline decoration-slate-300 underline-offset-2 hover:text-[#0284c7]"
                  >
                    {labelOf(item.category)}
                  </Link>{" "}
                  · <span className="font-mono text-[12px]">{item.file_path}</span>
                </p>
              </div>

              <a
                href={`https://github.com/${item.repo.split("/").map(encodeURIComponent).join("/")}/search?q=${encodeURIComponent(item.name)}`}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex h-9 items-center gap-1.5 rounded-xl border-2 border-slate-900 bg-white px-3.5 text-[12.5px] font-bold text-slate-950 transition hover:bg-[#fde047]"
              >
                View on GitHub <ExternalLink className="h-3.5 w-3.5" />
              </a>
            </div>

            <DetailClient item={item} />
          </div>

          <aside className="space-y-4">
            <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
              <div className="flex items-center gap-3 border-b border-slate-200 pb-3">
                <img
                  src={`https://github.com/${encodeURIComponent(owner)}.png?size=64`}
                  alt={owner}
                  className="h-9 w-9 rounded-lg border border-slate-200 object-cover"
                />
                <div className="min-w-0">
                  <div className="truncate text-[13.5px] font-bold text-slate-950">
                    {item.repo}
                  </div>
                  <div className="flex items-center gap-1.5 text-[11.5px] text-slate-500">
                    <Star className="h-3 w-3 fill-amber-400 text-amber-500" />
                    <span>{formatCount(item.stars)} stars</span>
                    <span>·</span>
                    <span>{item.license}</span>
                  </div>
                </div>
              </div>

              <dl className="mt-3 space-y-2 text-[12.5px]">
                <div className="flex items-center justify-between">
                  <dt className="text-slate-500">Verification</dt>
                  <dd className="inline-flex items-center gap-1 font-semibold text-emerald-700">
                    <ShieldCheck className="h-3.5 w-3.5" /> Vite Passed
                  </dd>
                </div>
                <div className="flex items-center justify-between">
                  <dt className="text-slate-500">DOM Nodes</dt>
                  <dd className="font-mono font-semibold text-slate-900">{item.dom_nodes}</dd>
                </div>
                <div className="flex items-center justify-between">
                  <dt className="text-slate-500">Source Lines</dt>
                  <dd className="font-mono font-semibold text-slate-900">{item.line_count}</dd>
                </div>
              </dl>
            </div>

            <div className="rounded-2xl border border-slate-200 bg-white p-4">
              <div className="mb-2.5 font-mono text-[11px] font-bold uppercase tracking-wider text-slate-500">
                Dependencies
              </div>
              {item.npm_deps.length ? (
                <div className="flex flex-wrap gap-1.5">
                  {item.npm_deps.map((dep) => (
                    <span
                      key={dep}
                      className="rounded-md border border-slate-200 bg-slate-50 px-2 py-0.5 font-mono text-[11px] text-slate-700"
                    >
                      {dep}
                    </span>
                  ))}
                </div>
              ) : (
                <p className="text-[12px] text-slate-400">No external npm deps detected.</p>
              )}
            </div>

            <div className="rounded-2xl border border-slate-200 bg-white p-4">
              <div className="mb-2.5 font-mono text-[11px] font-bold uppercase tracking-wider text-slate-500">
                Stack Tags
              </div>
              {item.stack_tags.length ? (
                <div className="flex flex-wrap gap-1.5">
                  {item.stack_tags.map((tag) => (
                    <span
                      key={tag}
                      className="rounded-md border border-slate-900/15 bg-[#fde047]/35 px-2 py-0.5 font-mono text-[11px] font-semibold text-slate-900"
                    >
                      {tag}
                    </span>
                  ))}
                </div>
              ) : (
                <p className="text-[12px] text-slate-400">Standard React + Tailwind.</p>
              )}
            </div>
          </aside>
        </div>

        {related.length > 0 && (
          <section className="mt-14 border-t-2 border-slate-200 pt-10">
            <h2 className="font-heading mb-6 text-xl font-extrabold text-slate-950">
              Related Components
            </h2>
            <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
              {related.map((r) => (
                <ComponentCard key={r.id} item={r} />
              ))}
            </div>
          </section>
        )}
      </main>

      <SiteFooter />
    </div>
  );
}
