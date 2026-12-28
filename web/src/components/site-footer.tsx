import Link from "next/link";

export function SiteFooter() {
  return (
    <footer className="border-t-2 border-slate-900 bg-white">
      <div className="mx-auto flex max-w-7xl flex-col gap-6 px-4 py-10 sm:flex-row sm:items-center sm:justify-between sm:px-6">
        <div className="flex items-center gap-3">
          <img src="/logo.svg" alt="Asset Studio" width={26} height={26} className="rounded-md" />
          <div className="text-[13px] text-slate-600">
            <span className="font-heading font-extrabold text-slate-950">ASSET STUDIO</span>
            <span className="mx-2 text-slate-300">·</span>
            Vite-verified open-source UI registry with MIT &amp; Apache-2.0 attribution.
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-5 text-[13px] font-medium text-slate-600">
          <Link href="/explore" className="transition hover:text-slate-950">
            Components
          </Link>
          <Link href="/categories" className="transition hover:text-slate-950">
            Categories
          </Link>
          <Link href="/pipeline" className="transition hover:text-slate-950">
            QA Pipeline
          </Link>
          <Link href="/pricing" className="transition hover:text-slate-950">
            Pricing
          </Link>
        </div>
      </div>
    </footer>
  );
}
