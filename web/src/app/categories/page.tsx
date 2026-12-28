import { ArrowRight, Layers } from "lucide-react";
import Link from "next/link";
import { SiteFooter } from "@/components/site-footer";
import { SiteHeader } from "@/components/site-header";
import { formatCount, labelOf } from "@/lib/catalog";
import { getLiveManifest } from "@/lib/live-manifest";
import { loadVerifiedStore } from "@/lib/verified-store";


export const dynamic = "force-dynamic";


export default function CategoriesPage() {
  const manifest = getLiveManifest();
  const { categories: liveCategories } = loadVerifiedStore();
  const totalCats = Object.keys(liveCategories).length || Object.keys(manifest.categories).length;


  return (
    <>
      <SiteHeader />
      <main className="bg-grid-light min-h-[calc(100vh-4rem)] py-16">
        <div className="mx-auto max-w-7xl px-4 sm:px-6">
          <div className="mb-12 flex flex-col justify-between gap-5 md:flex-row md:items-end">
            <div>
              <span className="inline-flex items-center gap-1.5 rounded-md border-2 border-slate-900 bg-[#fde047] px-2.5 py-1 font-mono text-[11px] font-bold uppercase tracking-wider text-slate-950">
                <Layers className="h-3 w-3" /> {totalCats} Fine-Grained Categories
              </span>
              <h1 className="font-heading mt-3 text-4xl font-extrabold tracking-tight text-slate-950 sm:text-5xl">
                Category Directory
              </h1>
              <p className="mt-3 max-w-xl text-[15.5px] leading-relaxed text-slate-600">
                Every component from{" "}
                <span className="font-mono font-semibold text-slate-900">
                  {manifest.total_components.toLocaleString()}
                </span>{" "}
                indexed files ({manifest.verified_count.toLocaleString()} Vite-verified) is organized
                into 8 clean product groups so you can jump straight to what you need.
              </p>
            </div>
            <Link
              href="/explore"
              className="inline-flex h-11 shrink-0 items-center gap-2 rounded-xl border-2 border-slate-900 bg-slate-950 px-5 text-[13.5px] font-bold text-white studio-shadow-sm transition hover:bg-[#fde047] hover:text-slate-950"
            >
              Open Full Explorer <ArrowRight className="h-4 w-4" />
            </Link>
          </div>


          <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-4">
            {manifest.category_groups.map(([groupName, cats], gIdx) => (
              <div
                key={groupName}
                className="flex flex-col rounded-2xl border-2 border-slate-900 bg-white p-5 studio-shadow-sm"
              >
                <div className="mb-4 flex items-center justify-between border-b border-slate-200 pb-3">
                  <h2 className="font-heading text-[16px] font-extrabold text-slate-950">
                    {groupName}
                  </h2>
                  <span
                    className={`rounded border border-slate-900 px-2 py-0.5 font-mono text-[10.5px] font-bold ${
                      gIdx % 2 === 0 ? "bg-[#fde047]" : "bg-[#7dd3fc]"
                    }`}
                  >
                    {cats.length}
                  </span>
                </div>
                <div className="flex flex-wrap gap-2">
                  {cats.map((cat) => (
                    <Link
                      key={cat}
                      href={`/explore?cat=${encodeURIComponent(cat)}`}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-[12px] font-semibold text-slate-700 transition hover:border-slate-900 hover:bg-[#fde047] hover:text-slate-950"
                    >
                      <span>{labelOf(cat)}</span>
                      <span className="font-mono text-[10px] text-slate-400">
                        {formatCount(liveCategories[cat] ?? manifest.verified_categories[cat] ?? 0)}
                      </span>
                    </Link>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </div>
      </main>
      <SiteFooter />
    </>
  );
}