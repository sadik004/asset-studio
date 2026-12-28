"use client";

import { Check } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

const FAQS = [
  {
    q: "Are the open-source components free to use commercially?",
    a: "Yes. Every indexed repository is filtered for permissive MIT or Apache-2.0 licenses, and each component card preserves full upstream attribution.",
  },
  {
    q: "What does Vite-verified mean?",
    a: "Components pass isolated Vite build checks and headless DOM rendering inside sandbox shards so you avoid broken imports and empty renders.",
  },
  {
    q: "Can I use my own CLI workflow?",
    a: "Yes. Copy ready-to-run shadcn registry commands or inspect the raw TSX source and npm dependency list on any component detail page.",
  },
];

export function PricingClient({ verifiedCount }: { verifiedCount: number }) {
  const [annual, setAnnual] = useState(true);

  return (
    <main className="bg-grid-yellow min-h-[calc(100vh-4rem)] py-16">
      <div className="mx-auto max-w-7xl px-4 sm:px-6">
        <div className="mb-12 flex flex-col items-start justify-between gap-5 sm:flex-row sm:items-end">
          <div>
            <span className="inline-flex items-center rounded-md border-2 border-slate-900 bg-white px-2.5 py-1 font-mono text-[11px] font-bold uppercase tracking-wider text-slate-950">
              Simple SaaS Pricing
            </span>
            <h1 className="font-heading mt-3 text-4xl font-extrabold tracking-tight text-slate-950 sm:text-5xl">
              Start free. Scale your registry.
            </h1>
            <p className="mt-3 max-w-xl text-[15.5px] text-slate-800">
              Browse {verifiedCount.toLocaleString()}+ verified open-source blocks free forever.
              Upgrade for saved collections, full dependency graphs, and private team registries.
            </p>
          </div>

          <button
            type="button"
            onClick={() => setAnnual((a) => !a)}
            className="inline-flex items-center gap-2.5 rounded-full border-2 border-slate-900 bg-white px-4 py-2 text-[13px] font-bold text-slate-950 studio-shadow-sm"
          >
            <span className={!annual ? "underline" : "text-slate-400"}>Monthly</span>
            <span className="relative h-5 w-10 rounded-full bg-slate-950 p-0.5">
              <span
                className={`block h-4 w-4 rounded-full bg-[#fde047] transition-transform ${
                  annual ? "translate-x-5" : "translate-x-0"
                }`}
              />
            </span>
            <span className={annual ? "underline" : "text-slate-400"}>
              Annual <span className="text-emerald-700">-20%</span>
            </span>
          </button>
        </div>

        <div className="grid gap-6 md:grid-cols-3">
          {[
            {
              name: "Open Source",
              price: 0,
              desc: "For solo builders exploring verified MIT & Apache-2.0 blocks.",
              features: [
                `Browse ${verifiedCount.toLocaleString()}+ verified components`,
                "65 categories & instant search",
                "1-click CLI & TSX copy",
                "Full license attribution",
              ],
              cta: "Start Free",
              href: "/explore",
              featured: false,
            },
            {
              name: "Pro Studio",
              price: annual ? 15 : 19,
              desc: "For designers & frontend engineers shipping weekly.",
              features: [
                "Everything in Open Source",
                "Full TSX + dependency graphs",
                "Unlimited saved collections",
                "Priority Vite-verified drops",
              ],
              cta: "Get Pro Studio",
              href: "/explore",
              featured: true,
            },
            {
              name: "Team Registry",
              price: annual ? 49 : 59,
              desc: "For product teams running a shared internal UI registry.",
              features: [
                "Everything in Pro Studio",
                "Private shadcn registry URL",
                "Custom brand token presets",
                "SSO & audit attribution export",
              ],
              cta: "Explore Plans",
              href: "/explore",
              featured: false,
            },
          ].map((plan) => (
            <div
              key={plan.name}
              className={`flex flex-col rounded-2xl border-2 border-slate-900 p-7 ${
                plan.featured
                  ? "bg-[#0a0a0a] text-white studio-shadow-sky"
                  : "bg-white text-slate-950 studio-shadow"
              }`}
            >
              <div className="flex items-center justify-between">
                <span className="font-heading text-xl font-extrabold">{plan.name}</span>
                {plan.featured && (
                  <span className="rounded bg-[#fde047] px-2 py-0.5 font-mono text-[10px] font-bold uppercase text-slate-950">
                    Popular
                  </span>
                )}
              </div>
              <div className="mt-4 flex items-baseline gap-1">
                <span className="font-heading text-4xl font-extrabold tracking-tight">
                  ${plan.price}
                </span>
                <span
                  className={`text-[13px] ${
                    plan.featured ? "text-slate-400" : "text-slate-500"
                  }`}
                >
                  / month
                </span>
              </div>
              <p
                className={`mt-2 text-[13.5px] ${
                  plan.featured ? "text-slate-300" : "text-slate-600"
                }`}
              >
                {plan.desc}
              </p>
              <ul className="mt-6 space-y-2.5 text-[13.5px]">
                {plan.features.map((f) => (
                  <li key={f} className="flex items-center gap-2">
                    <Check
                      className={`h-4 w-4 shrink-0 ${
                        plan.featured ? "text-[#fde047]" : "text-emerald-600"
                      }`}
                    />
                    <span>{f}</span>
                  </li>
                ))}
              </ul>
              <Link
                href={plan.href}
                className={`mt-8 inline-flex h-11 items-center justify-center rounded-xl border-2 text-[13.5px] font-bold transition ${
                  plan.featured
                    ? "border-[#fde047] bg-[#fde047] text-slate-950 hover:border-[#7dd3fc] hover:bg-[#7dd3fc]"
                    : "border-slate-900 bg-slate-950 text-white hover:bg-[#fde047] hover:text-slate-950"
                }`}
              >
                {plan.cta}
              </Link>
            </div>
          ))}
        </div>

        <div className="mt-16 grid gap-5 md:grid-cols-3">
          {FAQS.map((item) => (
            <div
              key={item.q}
              className="rounded-2xl border-2 border-slate-900 bg-white p-5 studio-shadow-sm"
            >
              <h2 className="font-heading text-[15.5px] font-extrabold text-slate-950">
                {item.q}
              </h2>
              <p className="mt-2 text-[13.5px] leading-relaxed text-slate-600">{item.a}</p>
            </div>
          ))}
        </div>
      </div>
    </main>
  );
}
