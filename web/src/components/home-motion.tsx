"use client";

import Link from "next/link";
import { motion, useScroll, useSpring } from "framer-motion";
import { Check, Sparkles } from "lucide-react";
import { useState, type MouseEvent, type ReactNode } from "react";
import { cn } from "@/lib/utils";

export function ScrollProgress() {
  const { scrollYProgress } = useScroll();
  const scaleX = useSpring(scrollYProgress, { stiffness: 180, damping: 28, restDelta: 0.001 });
  return (
    <motion.div
      style={{ scaleX }}
      className="fixed inset-x-0 top-0 z-50 h-[2px] origin-left bg-gradient-to-r from-blue-500 via-indigo-400 to-violet-500"
    />
  );
}

export function FadeUp({
  children,
  delay = 0,
  className,
}: {
  children: ReactNode;
  delay?: number;
  className?: string;
}) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 18, filter: "blur(6px)" }}
      whileInView={{ opacity: 1, y: 0, filter: "blur(0px)" }}
      viewport={{ once: true, amount: 0.15 }}
      transition={{ duration: 0.52, delay, ease: [0.22, 1, 0.36, 1] }}
      className={className}
    >
      {children}
    </motion.div>
  );
}

export function HeroReveal({
  children,
  delay = 0,
  className,
}: {
  children: ReactNode;
  delay?: number;
  className?: string;
}) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 16, filter: "blur(8px)" }}
      animate={{ opacity: 1, y: 0, filter: "blur(0px)" }}
      transition={{ duration: 0.6, delay, ease: [0.22, 1, 0.36, 1] }}
      className={className}
    >
      {children}
    </motion.div>
  );
}

export function SpotlightCard({ children, className }: { children: ReactNode; className?: string }) {
  const [pos, setPos] = useState({ x: 50, y: 50, active: false });

  const handleMove = (e: MouseEvent<HTMLDivElement>) => {
    const r = e.currentTarget.getBoundingClientRect();
    setPos({ x: e.clientX - r.left, y: e.clientY - r.top, active: true });
  };

  return (
    <motion.div
      onMouseMove={handleMove}
      onMouseLeave={() => setPos((p) => ({ ...p, active: false }))}
      whileHover={{ y: -2 }}
      transition={{ duration: 0.18, ease: [0.22, 1, 0.36, 1] }}
      className={cn(
        "relative overflow-hidden rounded-xl border border-[var(--border)] bg-[var(--bg)] p-6 transition-colors hover:border-[var(--border-strong)]",
        className
      )}
    >
      <div
        className="pointer-events-none absolute inset-0 transition-opacity duration-300"
        style={{
          opacity: pos.active ? 1 : 0,
          background: `radial-gradient(340px circle at ${pos.x}px ${pos.y}px, rgba(99, 102, 241, 0.12), transparent 65%)`,
        }}
      />
      <div className="relative z-10">{children}</div>
    </motion.div>
  );
}

export function TechMarquee({ items }: { items: string[] }) {
  const doubled = [...items, ...items];
  return (
    <div className="relative overflow-hidden border-b border-[var(--border)] bg-[var(--bg-elev)] py-4">
      <div className="pointer-events-none absolute inset-y-0 left-0 z-10 w-24 bg-gradient-to-r from-[var(--bg-elev)] to-transparent" />
      <div className="pointer-events-none absolute inset-y-0 right-0 z-10 w-24 bg-gradient-to-l from-[var(--bg-elev)] to-transparent" />
      <motion.div
        className="flex w-max items-center gap-8"
        animate={{ x: ["0%", "-50%"] }}
        transition={{ repeat: Infinity, duration: 28, ease: "linear" }}
      >
        {doubled.map((item, idx) => (
          <span
            key={`${item}-${idx}`}
            className="whitespace-nowrap font-mono text-[12px] tracking-wide text-[var(--text-dim)]"
          >
            {item}
          </span>
        ))}
      </motion.div>
    </div>
  );
}

export function PricingSection() {
  const [annual, setAnnual] = useState(true);

  return (
    <section id="pricing" className="border-t border-[var(--border)] bg-[var(--bg-elev)]">
      <div className="mx-auto max-w-5xl px-4 py-20 sm:px-6">
        <FadeUp className="mb-10 text-center">
          <h2 className="text-3xl font-semibold tracking-tight">Simple, transparent pricing</h2>
          <p className="mt-2 text-[14px] text-[var(--text-muted)]">
            Start browsing free. Upgrade when you need unlimited CLI &amp; cloud collections.
          </p>

          <div className="mt-6 inline-flex items-center rounded-full border border-[var(--border)] bg-[var(--bg)] p-1">
            {(["monthly", "annual"] as const).map((mode) => {
              const active = (mode === "annual") === annual;
              return (
                <button
                  key={mode}
                  type="button"
                  onClick={() => setAnnual(mode === "annual")}
                  className={cn(
                    "relative rounded-full px-4 py-1.5 text-[12.5px] font-medium transition-colors",
                    active ? "text-[var(--bg)]" : "text-[var(--text-muted)] hover:text-[var(--text)]"
                  )}
                >
                  {active && (
                    <motion.span
                      layoutId="pricing-pill"
                      transition={{ type: "spring", stiffness: 380, damping: 32 }}
                      className="absolute inset-0 rounded-full bg-[var(--text)]"
                    />
                  )}
                  <span className="relative z-10">{mode === "monthly" ? "Monthly" : "Annual (−20%)"}</span>
                </button>
              );
            })}
          </div>
        </FadeUp>

        <div className="grid gap-6 md:grid-cols-2">
          <FadeUp delay={0.05}>
            <SpotlightCard className="flex h-full flex-col rounded-2xl p-7">
              <div className="text-[13px] font-medium text-[var(--text-muted)]">Hobby</div>
              <div className="mt-2 flex items-baseline gap-1">
                <span className="text-4xl font-semibold tracking-tight">$0</span>
                <span className="text-[13px] text-[var(--text-dim)]">/ month</span>
              </div>
              <p className="mt-2 text-[13px] text-[var(--text-muted)]">
                Explore the full verified directory and save favorites locally.
              </p>
              <ul className="mt-6 space-y-2.5 text-[13px] text-[var(--text-muted)]">
                <li className="flex items-center gap-2">
                  <Check className="h-4 w-4 text-emerald-500" /> Browse 31k+ verified components
                </li>
                <li className="flex items-center gap-2">
                  <Check className="h-4 w-4 text-emerald-500" /> Search &amp; filter 65 categories
                </li>
                <li className="flex items-center gap-2">
                  <Check className="h-4 w-4 text-emerald-500" /> Direct GitHub attribution links
                </li>
                <li className="flex items-center gap-2">
                  <Check className="h-4 w-4 text-emerald-500" /> Local bookmarks collection
                </li>
              </ul>
              <Link
                href="/explore"
                className="mt-8 inline-flex h-10 items-center justify-center rounded-lg border border-[var(--border-strong)] bg-[var(--surface)] text-[13px] font-medium text-[var(--text)] transition hover:bg-[var(--bg-elev)]"
              >
                Start Free
              </Link>
            </SpotlightCard>
          </FadeUp>

          <FadeUp delay={0.12}>
            <SpotlightCard className="flex h-full flex-col rounded-2xl border-[var(--text)]/25 p-7 shadow-sm">
              <div className="flex items-center justify-between">
                <span className="text-[13px] font-medium text-[var(--text)]">Pro</span>
                <span className="inline-flex items-center gap-1 rounded-full bg-[var(--text)] px-2.5 py-0.5 text-[10.5px] font-semibold text-[var(--bg)]">
                  <Sparkles className="h-3 w-3" /> Coming Soon
                </span>
              </div>
              <div className="mt-2 flex items-baseline gap-1">
                <motion.span
                  key={annual ? "15" : "19"}
                  initial={{ opacity: 0, y: 6 }}
                  animate={{ opacity: 1, y: 0 }}
                  className="text-4xl font-semibold tracking-tight tabular-nums"
                >
                  ${annual ? 15 : 19}
                </motion.span>
                <span className="text-[13px] text-[var(--text-dim)]">/ month</span>
              </div>
              <p className="mt-2 text-[13px] text-[var(--text-muted)]">
                For builders &amp; agencies shipping client products every week.
              </p>
              <ul className="mt-6 space-y-2.5 text-[13px] text-[var(--text-muted)]">
                <li className="flex items-center gap-2">
                  <Check className="h-4 w-4 text-emerald-500" /> Unlimited CLI registry &amp; source copies
                </li>
                <li className="flex items-center gap-2">
                  <Check className="h-4 w-4 text-emerald-500" /> Cloud-synced private collections
                </li>
                <li className="flex items-center gap-2">
                  <Check className="h-4 w-4 text-emerald-500" /> API access &amp; AI prompt export
                </li>
                <li className="flex items-center gap-2">
                  <Check className="h-4 w-4 text-emerald-500" /> Priority R2 thumbnail CDN
                </li>
              </ul>
              <Link
                href="/explore"
                className="mt-8 inline-flex h-10 items-center justify-center rounded-lg bg-[var(--text)] text-[13px] font-semibold text-[var(--bg)] transition hover:opacity-90"
              >
                Explore Before Launch
              </Link>
            </SpotlightCard>
          </FadeUp>
        </div>
      </div>
    </section>
  );
}
