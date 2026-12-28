import { ArrowRight, Check, ShieldCheck, Zap } from "lucide-react";
import Link from "next/link";
import { SiteFooter } from "@/components/site-footer";
import { SiteHeader } from "@/components/site-header";
import { getLiveManifest, getLiveQaStats } from "@/lib/live-manifest";

export const dynamic = "force-dynamic";

export default function PipelinePage() {
  const manifest = getLiveManifest();
  const live = getLiveQaStats();
  const cliCoveragePct = manifest.total_components
    ? Math.round((manifest.cli_install_coverage / manifest.total_components) * 100)
    : 0;

  const steps = [
    {
      step: "01",
      title: "Index & Deduplicate",
      metric: manifest.total_components.toLocaleString(),
      sub: "Unique MIT & Apache-2.0 React/Tailwind/3D components indexed with zero duplicates across shards.",
    },
    {
      step: "02",
      title: "Tested in Sandbox",
      metric: (live?.total_tested ?? manifest.verified_count).toLocaleString(),
      sub: "Isolated Vite compile & headless Chromium render attempts tracked continuously across shard workers.",
    },
    {
      step: "03",
      title: "Visual Pass Verified",
      metric: manifest.verified_count.toLocaleString(),
      sub: `${(live?.pass_count ?? manifest.verified_count).toLocaleString()} passed build checks; ${manifest.verified_count.toLocaleString()} passed live visual DOM verification.`,
    },
    {
      step: "04",
      title: "CLI Install Ready",
      metric: `${cliCoveragePct}%`,
      sub: `${manifest.cli_install_coverage.toLocaleString()} indexed components ship with one-command shadcn / npm install strings and full license attribution.`,
    },
  ];

  return (
    <>
      <SiteHeader />
      <main className="bg-grid-dark min-h-[calc(100vh-4rem)] py-16 text-white">
        <div className="mx-auto max-w-7xl px-4 sm:px-6">
          <div className="mb-14 max-w-2xl">
            <span className="inline-flex items-center gap-1.5 rounded-md border border-[#fde047]/40 bg-[#fde047]/10 px-2.5 py-1 font-mono text-[11px] font-bold uppercase tracking-wider text-[#fde047]">
              <Zap className="h-3 w-3" /> Live Vite QA Engine
            </span>
            <h1 className="font-heading mt-3 text-4xl font-extrabold tracking-tight text-white sm:text-5xl">
              Built like a compiler, not a link dump.
            </h1>
            <p className="mt-4 text-[16px] leading-relaxed text-slate-400">
              Every number on this page reads directly from our live Vite QA summary — zero stale
              hardcoded counts.
            </p>
          </div>

          <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-4">
            {steps.map((p, idx) => (
              <div
                key={p.step}
                className={`rounded-2xl border border-white/15 bg-[#111318] p-6 transition hover:-translate-y-1 ${
                  idx % 2 === 0 ? "hover:border-[#fde047]" : "hover:border-[#7dd3fc]"
                }`}
              >
                <div className="flex items-center justify-between">
                  <span
                    className={`rounded px-2 py-0.5 font-mono text-[11px] font-bold text-slate-950 ${
                      idx % 2 === 0 ? "bg-[#fde047]" : "bg-[#7dd3fc]"
                    }`}
                  >
                    {p.step}
                  </span>
                  <span className="font-mono text-[10px] uppercase tracking-wider text-emerald-400">
                    Live
                  </span>
                </div>
                <div className="font-heading mt-6 text-3xl font-extrabold tracking-tight text-white">
                  {p.metric}
                </div>
                <h2 className="font-heading mt-1 text-[17px] font-bold text-slate-100">
                  {p.title}
                </h2>
                <p className="mt-2 text-[13.5px] leading-relaxed text-slate-400">{p.sub}</p>
              </div>
            ))}
          </div>

          <div className="mt-14 grid gap-6 lg:grid-cols-2">
            <div className="rounded-2xl border border-white/15 bg-[#111318] p-7">
              <div className="flex items-center gap-2.5 text-[#fde047]">
                <ShieldCheck className="h-5 w-5" />
                <h3 className="font-heading text-lg font-extrabold text-white">
                  Attribution &amp; License Governance
                </h3>
              </div>
              <ul className="mt-4 space-y-3 text-[13.5px] text-slate-300">
                <li className="flex items-start gap-2.5">
                  <Check className="mt-0.5 h-4 w-4 shrink-0 text-emerald-400" />
                  Only permissive MIT and Apache-2.0 repositories are allowed into the index.
                </li>
                <li className="flex items-start gap-2.5">
                  <Check className="mt-0.5 h-4 w-4 shrink-0 text-emerald-400" />
                  Every card preserves original repo name, author avatar, star count, and license tag.
                </li>
                <li className="flex items-start gap-2.5">
                  <Check className="mt-0.5 h-4 w-4 shrink-0 text-emerald-400" />
                  Broken compile errors, empty renders, and timeouts are quarantined out of verified feeds.
                </li>
              </ul>
            </div>

            <div className="flex flex-col justify-between rounded-2xl border-2 border-[#fde047] bg-[#0a0a0a] p-7 studio-shadow-sky">
              <div>
                <h3 className="font-heading text-2xl font-extrabold text-white">
                  Ready to explore verified builds?
                </h3>
                <p className="mt-2 text-[14.5px] text-slate-400">
                  Jump into the interactive registry and filter by tier, stack, category, or CLI
                  install availability.
                </p>
              </div>
              <div className="mt-6 flex flex-wrap gap-3">
                <Link
                  href="/explore"
                  className="inline-flex h-11 items-center gap-2 rounded-xl bg-[#fde047] px-5 text-[13.5px] font-bold text-slate-950 transition hover:bg-[#7dd3fc]"
                >
                  Open Component Explorer <ArrowRight className="h-4 w-4" />
                </Link>
                <Link
                  href="/categories"
                  className="inline-flex h-11 items-center gap-2 rounded-xl border border-white/20 bg-white/5 px-5 text-[13.5px] font-semibold text-white transition hover:border-white/50"
                >
                  Browse Categories
                </Link>
              </div>
            </div>
          </div>
        </div>
      </main>
      <SiteFooter />
    </>
  );
}
