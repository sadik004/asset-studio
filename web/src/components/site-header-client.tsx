"use client";

import { ArrowUpRight, Menu, X } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";

const NAV_LINKS = [
  { href: "/explore", label: "Components" },
  { href: "/categories", label: "Categories" },
  { href: "/reactbits", label: "React Bits" },
  { href: "/pipeline", label: "QA Pipeline" },
  { href: "/pricing", label: "Pricing" },
];

export function SiteHeaderClient({ compactVerified }: { compactVerified: string }) {
  const pathname = usePathname();
  const [mobileOpen, setMobileOpen] = useState(false);
  const isDark = pathname?.startsWith("/pipeline") ?? false;

  useEffect(() => {
    setMobileOpen(false);
  }, [pathname]);

  return (
    <header
      className={`sticky top-0 z-40 border-b backdrop-blur-xl transition-colors ${
        isDark
          ? "border-white/10 bg-[#141413]/90 text-white"
          : "border-slate-200/90 bg-white/85 text-slate-950"
      }`}
    >
      <div className="mx-auto flex h-16 max-w-7xl items-center justify-between gap-4 px-4 sm:px-6">
        <div className="flex items-center gap-8">
          <Link href="/" className="group flex items-center gap-2.5">
            <img
              src="/logo.svg"
              alt="Asset Studio"
              width={28}
              height={28}
              className={`rounded-lg border transition-transform duration-200 group-hover:scale-105 ${
                isDark ? "border-white/20" : "border-slate-900/10"
              }`}
            />
            <span
              className={`font-heading text-[15px] font-extrabold tracking-tight ${
                isDark ? "text-white" : "text-slate-950"
              }`}
            >
              ASSET STUDIO
            </span>
            <span className="hidden rounded-md border border-slate-900 bg-[#f4efe3] px-1.5 py-0.5 font-mono text-[10px] font-semibold text-slate-950 sm:inline-block">
              v3.0
            </span>
          </Link>

          <nav
            className={`hidden items-center gap-6 text-[13.5px] font-medium md:flex ${
              isDark ? "text-slate-400" : "text-slate-600"
            }`}
          >
            {NAV_LINKS.map((link) => {
              const active = pathname === link.href || pathname?.startsWith(`${link.href}/`);
              return (
                <Link
                  key={link.href}
                  href={link.href}
                  className={`transition ${
                    active
                      ? isDark
                        ? "font-semibold text-[#d7b261]"
                        : "font-semibold text-slate-950"
                      : isDark
                      ? "hover:text-white"
                      : "hover:text-slate-950"
                  }`}
                >
                  {link.label}
                </Link>
              );
            })}
          </nav>
        </div>

        <div className="flex items-center gap-2.5">
          <Link
            href="/explore"
            className={`hidden h-9 items-center gap-1.5 rounded-lg border px-3.5 text-[12.5px] font-semibold transition sm:inline-flex ${
              isDark
                ? "border-white/15 bg-white/5 text-white hover:border-white/40 hover:bg-white/10"
                : "border-slate-300 bg-white text-slate-900 hover:border-slate-900 hover:bg-slate-50"
            }`}
          >
            Browse {compactVerified}
            <ArrowUpRight className={`h-3.5 w-3.5 ${isDark ? "text-slate-400" : "text-slate-500"}`} />
          </Link>
          <Link
            href="/pricing"
            className={`spotlight-cta inline-flex h-9 items-center gap-1.5 rounded-lg border px-4 text-[12.5px] font-semibold transition ${
              isDark
                ? "border-[#d7b261]/40 bg-[#f4efe3] text-slate-950 hover:bg-[#f4efe3]"
                : "border-slate-900 bg-slate-950 text-white hover:bg-slate-800"
            }`}
          >
            Get Pro
          </Link>
          <button
            type="button"
            onClick={() => setMobileOpen((p) => !p)}
            aria-label={mobileOpen ? "Close menu" : "Open menu"}
            aria-expanded={mobileOpen}
            className={`inline-flex h-9 w-9 items-center justify-center rounded-lg border md:hidden ${
              isDark
                ? "border-white/15 bg-white/5 text-white hover:bg-white/10"
                : "border-slate-300 bg-white text-slate-900 hover:bg-slate-50"
            }`}
          >
            {mobileOpen ? <X className="h-4 w-4" /> : <Menu className="h-4 w-4" />}
          </button>
        </div>
      </div>

      {mobileOpen && (
        <div
          className={`border-t px-4 pb-4 pt-3 md:hidden ${
            isDark
              ? "border-white/10 bg-[#141413] text-white"
              : "border-slate-200 bg-white text-slate-950"
          }`}
        >
          <nav className="flex flex-col gap-1">
            {NAV_LINKS.map((link) => {
              const active = pathname === link.href || pathname?.startsWith(`${link.href}/`);
              return (
                <Link
                  key={link.href}
                  href={link.href}
                  onClick={() => setMobileOpen(false)}
                  className={`rounded-lg px-3 py-2 text-[14px] font-semibold transition ${
                    active
                      ? isDark
                        ? "bg-white/10 text-[#d7b261]"
                        : "bg-[#f4efe3] text-slate-950"
                      : isDark
                      ? "text-slate-300 hover:bg-white/5 hover:text-white"
                      : "text-slate-700 hover:bg-slate-100 hover:text-slate-950"
                  }`}
                >
                  {link.label}
                </Link>
              );
            })}
            <Link
              href="/explore"
              onClick={() => setMobileOpen(false)}
              className={`mt-2 flex items-center justify-between rounded-lg border px-3 py-2 text-[13px] font-semibold sm:hidden ${
                isDark
                  ? "border-white/15 bg-white/5 text-white"
                  : "border-slate-300 bg-slate-50 text-slate-900"
              }`}
            >
              <span>Browse {compactVerified} Verified</span>
              <ArrowUpRight className="h-4 w-4" />
            </Link>
          </nav>
        </div>
      )}
    </header>
  );
}
