"use client";

import { motion } from "framer-motion";
import {
  ArrowUpRight,
  Bell,
  Check,
  Command,
  Compass,
  Folder,
  Home,
  Layers,
  Lock,
  Search,
  Send,
  Settings,
  Sparkles,
  Terminal,
  TrendingUp,
} from "lucide-react";
import { useState } from "react";

/** 1. Live Interactive AI Chat Demo */
export function AiChatDemo({ light = false }: { light?: boolean } = {}) {
  if (light) {
    return (
      <div className="flex h-full w-full flex-col justify-between bg-slate-50 p-4 text-slate-950">
        <div className="flex items-center justify-between border-b border-slate-200 pb-2">
          <div className="flex items-center gap-1.5 text-[11.5px] font-bold text-slate-800">
            <span className="h-2 w-2 rounded-full bg-emerald-500" />
            Assistant · Ready
          </div>
          <span className="rounded border border-slate-900 bg-[#7dd3fc] px-1.5 py-0.5 font-mono text-[9.5px] font-bold text-slate-950">
            AI
          </span>
        </div>

        <div className="my-2 space-y-2">
          <div className="ml-auto max-w-[82%] rounded-xl rounded-br-sm border border-slate-900 bg-[#fde047] px-3 py-1.5 text-[11px] font-semibold text-slate-950">
            Build a pricing card with motion
          </div>
          <motion.div
            initial={{ opacity: 0.85 }}
            animate={{ opacity: 1 }}
            transition={{ duration: 1.4, repeat: Infinity, repeatType: "reverse" }}
            className="max-w-[92%] rounded-xl rounded-bl-sm border border-slate-200 bg-white px-3 py-2 text-[11px] leading-relaxed text-slate-700"
          >
            <span className="font-mono font-bold text-emerald-600">✓</span> Generated{" "}
            <span className="font-mono font-semibold text-slate-950">PricingCard.tsx</span> with
            spring toggle &amp; Tailwind tokens.
          </motion.div>
        </div>

        <div className="flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5">
          <span className="flex-1 text-[11px] text-slate-400">Ask to refine layout...</span>
          <span className="flex h-5 w-5 items-center justify-center rounded-md bg-slate-950 text-white">
            <Send className="h-2.5 w-2.5" />
          </span>
        </div>
      </div>
    );
  }
  return (
    <div className="flex h-full w-full flex-col justify-between bg-[#0a0a0e] p-4 text-zinc-100">
      <div className="flex items-center justify-between border-b border-white/[0.06] pb-2">
        <div className="flex items-center gap-1.5 text-[11px] font-medium text-zinc-300">
          <span className="h-1.5 w-1.5 rounded-full bg-emerald-400 shadow-[0_0_8px_#34d399]" />
          Assistant · Ready
        </div>
        <Sparkles className="h-3.5 w-3.5 text-indigo-400" />
      </div>

      <div className="my-2 space-y-2">
        <div className="ml-auto max-w-[82%] rounded-xl rounded-br-sm bg-indigo-500/20 px-2.5 py-1.5 text-[11px] text-indigo-100 ring-1 ring-indigo-500/30">
          Build a glass pricing card with motion
        </div>
        <motion.div
          initial={{ opacity: 0.7 }}
          animate={{ opacity: 1 }}
          transition={{ duration: 1.4, repeat: Infinity, repeatType: "reverse" }}
          className="max-w-[90%] rounded-xl rounded-bl-sm bg-white/[0.05] px-2.5 py-2 text-[10.5px] leading-relaxed text-zinc-300 ring-1 ring-white/[0.08]"
        >
          <span className="font-mono text-emerald-400">✓</span> Generated <span className="font-mono text-zinc-100">PricingCard.tsx</span> with spring toggle &amp; Tailwind v4 tokens.
        </motion.div>
      </div>

      <div className="flex items-center gap-2 rounded-lg border border-white/[0.1] bg-white/[0.04] px-2.5 py-1.5">
        <span className="flex-1 text-[10.5px] text-zinc-500">Ask to refine layout...</span>
        <span className="flex h-5 w-5 items-center justify-center rounded-md bg-white text-zinc-950">
          <Send className="h-2.5 w-2.5" />
        </span>
      </div>
    </div>
  );
}

/** 2. Live Dashboard Analytics & Bar Chart Demo */
export function DashboardDemo({ light = false }: { light?: boolean } = {}) {
  const bars = [
    { label: "M", val: 42 },
    { label: "T", val: 68 },
    { label: "W", val: 54 },
    { label: "T", val: 88 },
    { label: "F", val: 72 },
    { label: "S", val: 96 },
    { label: "S", val: 81 },
  ];
  if (light) {
    return (
      <div className="flex h-full w-full flex-col justify-between bg-slate-50 p-4 text-slate-950">
        <div className="flex items-start justify-between">
          <div>
            <div className="font-mono text-[10px] font-bold uppercase tracking-wider text-slate-500">
              Monthly Revenue
            </div>
            <div className="font-heading mt-0.5 text-2xl font-extrabold tracking-tight tabular-nums text-slate-950">
              $48,920
            </div>
          </div>
          <span className="inline-flex items-center gap-1 rounded-md border border-slate-900 bg-[#fde047] px-2 py-0.5 font-mono text-[10.5px] font-bold text-slate-950">
            <TrendingUp className="h-3 w-3" /> +24.8%
          </span>
        </div>

        <div className="mt-2 flex h-32 items-end gap-2 rounded-xl border border-slate-200 bg-white p-3">
          {bars.map((b, i) => (
            <div key={i} className="flex h-full flex-1 flex-col items-center justify-end gap-1.5">
              <motion.div
                initial={{ height: "0%" }}
                animate={{ height: `${b.val}%` }}
                transition={{ duration: 0.7, delay: i * 0.06, ease: [0.22, 1, 0.36, 1] }}
                className={`w-full rounded-t-md border border-slate-900 ${
                  i % 2 === 0 ? "bg-[#7dd3fc]" : "bg-[#fde047]"
                }`}
              />
              <span className="font-mono text-[9.5px] font-semibold text-slate-500">
                {b.label}
              </span>
            </div>
          ))}
        </div>
      </div>
    );
  }
  return (
    <div className="flex h-full w-full flex-col justify-between bg-[#0a0a0e] p-4 text-zinc-100">
      <div className="flex items-start justify-between">
        <div>
          <div className="text-[10px] font-medium uppercase tracking-wider text-zinc-500">Monthly Revenue</div>
          <div className="mt-0.5 text-xl font-semibold tracking-tight tabular-nums">$48,920</div>
        </div>
        <span className="inline-flex items-center gap-1 rounded-full bg-emerald-500/15 px-2 py-0.5 text-[10px] font-medium text-emerald-400 ring-1 ring-emerald-500/30">
          <TrendingUp className="h-2.5 w-2.5" /> +24.8%
        </span>
      </div>

      <div className="mt-2 flex h-32 items-end gap-2 rounded-lg border border-white/[0.08] bg-white/[0.03] p-3">
        {bars.map((b, i) => (
          <div key={i} className="flex h-full flex-1 flex-col items-center justify-end gap-1.5">
            <motion.div
              initial={{ height: "0%" }}
              animate={{ height: `${b.val}%` }}
              transition={{ duration: 0.7, delay: i * 0.06, ease: [0.22, 1, 0.36, 1] }}
              className="w-full rounded-t-md bg-gradient-to-t from-sky-600 via-sky-400 to-[#fde047]"
            />
            <span className="font-mono text-[9px] text-zinc-500">{b.label}</span>
          </div>
        ))}
      </div>
    </div>
  );
}

/** 3. Live Aurora / Spotlight Hero Demo */
export function HeroDemo() {
  return (
    <div className="relative flex h-full w-full flex-col items-center justify-center overflow-hidden bg-[#07070b] p-4 text-center text-white">
      <div className="pointer-events-none absolute -top-10 left-1/2 h-32 w-56 -translate-x-1/2 rounded-full bg-indigo-500/30 blur-3xl" />
      <div className="pointer-events-none absolute -bottom-10 right-2 h-24 w-36 rounded-full bg-fuchsia-500/20 blur-2xl" />
      <div className="relative z-10 flex flex-col items-center gap-2">
        <span className="inline-flex items-center gap-1 rounded-full border border-white/15 bg-white/[0.06] px-2.5 py-0.5 text-[9.5px] font-medium text-zinc-200 backdrop-blur">
          <Sparkles className="h-2.5 w-2.5 text-amber-300" /> Introducing v2.4
        </span>
        <div className="max-w-[210px] bg-gradient-to-b from-white to-zinc-400 bg-clip-text text-[17px] font-semibold leading-tight tracking-tight text-transparent">
          Ship stunning UI at warp speed
        </div>
        <div className="mt-1 flex items-center gap-2">
          <span className="inline-flex items-center gap-1 rounded-md bg-white px-2.5 py-1 text-[10px] font-semibold text-zinc-950">
            Get Started <ArrowUpRight className="h-2.5 w-2.5" />
          </span>
          <span className="rounded-md border border-white/15 bg-white/[0.05] px-2.5 py-1 text-[10px] text-zinc-300">
            Live Demo
          </span>
        </div>
      </div>
    </div>
  );
}

/** 4. Live Interactive Pricing Card Demo */
export function PricingDemo() {
  const [annual, setAnnual] = useState(true);
  return (
    <div className="flex h-full w-full items-center justify-center bg-[#0a0a0e] p-3.5 text-zinc-100">
      <div className="w-full max-w-[225px] rounded-xl border border-indigo-500/35 bg-gradient-to-b from-indigo-500/10 via-[#111116] to-[#0c0c10] p-3.5 shadow-[0_0_24px_rgba(99,102,241,0.12)]">
        <div className="flex items-center justify-between">
          <span className="text-[11px] font-semibold text-indigo-300">Pro Plan</span>
          <button
            type="button"
            onClick={(e) => {
              e.preventDefault();
              e.stopPropagation();
              setAnnual((p) => !p);
            }}
            className="rounded-full border border-white/15 bg-white/[0.06] px-2 py-0.5 text-[9px] font-medium text-zinc-200 hover:bg-white/10"
          >
            {annual ? "Annual" : "Monthly"}
          </button>
        </div>
        <div className="mt-2 flex items-baseline gap-1">
          <span className="text-2xl font-bold tracking-tight tabular-nums">${annual ? 15 : 19}</span>
          <span className="text-[10px] text-zinc-500">/mo</span>
        </div>
        <div className="mt-2 space-y-1 text-[10px] text-zinc-300">
          <div className="flex items-center gap-1.5"><Check className="h-3 w-3 text-emerald-400" /> Unlimited CLI installs</div>
          <div className="flex items-center gap-1.5"><Check className="h-3 w-3 text-emerald-400" /> Private cloud collections</div>
        </div>
        <div className="mt-3 rounded-md bg-white py-1.5 text-center text-[10.5px] font-semibold text-zinc-950">
          Upgrade Now
        </div>
      </div>
    </div>
  );
}

/** 5. Live Command Palette (⌘K) Demo */
export function CommandDemo({ light = false }: { light?: boolean } = {}) {
  const rows = [
    { icon: Terminal, label: "Install pricing-card", key: "↵" },
    { icon: Layers, label: "Browse 3D shaders", key: "⌘S" },
    { icon: Compass, label: "Open Vite sandbox", key: "⌘L" },
  ];
  if (light) {
    return (
      <div className="flex h-full w-full items-center justify-center bg-slate-50 p-3.5 text-slate-950">
        <div className="w-full max-w-[260px] overflow-hidden rounded-xl border-2 border-slate-900 bg-white studio-shadow-sm">
          <div className="flex items-center gap-2 border-b border-slate-200 px-3 py-2 text-[11px] font-medium text-slate-500">
            <Search className="h-3.5 w-3.5 text-slate-400" />
            <span className="flex-1">Type a command...</span>
            <span className="rounded border border-slate-300 bg-slate-50 px-1.5 py-0.5 font-mono text-[9px] font-bold text-slate-700">
              ⌘K
            </span>
          </div>
          <div className="p-1.5 space-y-1">
            {rows.map(({ icon: Icon, label, key }, i) => (
              <div
                key={label}
                className={`flex items-center justify-between rounded-lg px-2.5 py-1.5 text-[11px] font-semibold ${
                  i === 0
                    ? "border border-slate-900 bg-[#fde047] text-slate-950"
                    : "text-slate-700"
                }`}
              >
                <span className="flex items-center gap-2">
                  <Icon className="h-3.5 w-3.5" /> {label}
                </span>
                <span className="font-mono text-[9.5px] opacity-70">{key}</span>
              </div>
            ))}
          </div>
        </div>
      </div>
    );
  }
  return (
    <div className="flex h-full w-full items-center justify-center bg-[#08080c] p-3.5 text-zinc-100">
      <div className="w-full max-w-[245px] overflow-hidden rounded-xl border border-white/15 bg-[#121218] shadow-2xl">
        <div className="flex items-center gap-2 border-b border-white/[0.08] px-3 py-2 text-[11px] text-zinc-400">
          <Search className="h-3 w-3 text-zinc-500" />
          <span className="flex-1">Type a command...</span>
          <span className="rounded border border-white/10 px-1 py-0.5 font-mono text-[8.5px]">⌘K</span>
        </div>
        <div className="p-1.5">
          {rows.map(({ icon: Icon, label, key }, i) => (
            <div
              key={label}
              className={`flex items-center justify-between rounded-md px-2 py-1.5 text-[10.5px] ${
                i === 0 ? "bg-indigo-500/20 text-white" : "text-zinc-400"
              }`}
            >
              <span className="flex items-center gap-2">
                <Icon className="h-3 w-3" /> {label}
              </span>
              <span className="font-mono text-[9px] opacity-60">{key}</span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

/** 6. Live Floating Dock Demo */
export function DockDemo() {
  const icons = [Home, Compass, Layers, Folder, Command, Settings];
  return (
    <div className="relative flex h-full w-full flex-col items-center justify-center overflow-hidden bg-gradient-to-br from-[#0b0c14] via-[#09090e] to-[#110d1b] p-4">
      <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(circle_at_50%_70%,rgba(129,140,248,0.18),transparent_60%)]" />
      <div className="relative z-10 flex items-end gap-2 rounded-2xl border border-white/15 bg-white/[0.06] px-3 py-2 backdrop-blur-xl shadow-2xl">
        {icons.map((Icon, i) => (
          <motion.div
            key={i}
            whileHover={{ y: -8, scale: 1.2 }}
            transition={{ type: "spring", stiffness: 420, damping: 20 }}
            className="flex h-9 w-9 cursor-pointer items-center justify-center rounded-xl border border-white/15 bg-zinc-900/90 text-zinc-200 shadow-md"
          >
            <Icon className="h-4 w-4" />
          </motion.div>
        ))}
      </div>
      <span className="mt-3 font-mono text-[9.5px] text-zinc-500">Hover icons to magnify</span>
    </div>
  );
}

/** 7. Live 3D / Shader Gradient Orb Demo */
export function ShaderDemo() {
  return (
    <div className="relative flex h-full w-full items-center justify-center overflow-hidden bg-[#050508]">
      <motion.div
        animate={{ rotate: 360 }}
        transition={{ duration: 16, repeat: Infinity, ease: "linear" }}
        className="h-32 w-32 rounded-full bg-[conic-gradient(from_0deg,#3b82f6,#8b5cf6,#ec4899,#06b6d4,#3b82f6)] opacity-85 blur-xl"
      />
      <div className="absolute h-24 w-24 rounded-full border border-white/25 bg-black/30 backdrop-blur-md shadow-[inset_0_1px_18px_rgba(255,255,255,0.2)]" />
      <span className="absolute bottom-3 rounded-full border border-white/15 bg-black/50 px-2.5 py-0.5 font-mono text-[9.5px] text-zinc-200 backdrop-blur">
        GLSL · WebGL Ready
      </span>
    </div>
  );
}

/** 8. Live Auth / Passkey Card Demo */
export function AuthDemo() {
  return (
    <div className="flex h-full w-full items-center justify-center bg-[#0a0a0e] p-3.5 text-zinc-100">
      <div className="w-full max-w-[225px] rounded-xl border border-white/[0.1] bg-[#111116] p-4">
        <div className="flex items-center gap-2 text-[12px] font-semibold">
          <span className="flex h-6 w-6 items-center justify-center rounded-md bg-white/10">
            <Lock className="h-3 w-3 text-zinc-200" />
          </span>
          Sign in to Studio
        </div>
        <div className="mt-3 space-y-2">
          <div className="rounded-md border border-white/10 bg-black/40 px-2.5 py-1.5 text-[10px] text-zinc-400">
            you@company.com
          </div>
          <div className="rounded-md bg-gradient-to-r from-indigo-500 to-violet-500 py-1.5 text-center text-[10.5px] font-semibold text-white">
            Continue with Passkey
          </div>
        </div>
      </div>
    </div>
  );
}

/** 9. Live Notification Feed Demo */
export function NotificationDemo() {
  const feed = [
    { title: "Vite QA passed", desc: "neural-grid-footer · 1644 DOM", tone: "bg-emerald-400" },
    { title: "New repo indexed", desc: "spectrum-ui · Apache-2.0", tone: "bg-sky-400" },
  ];
  return (
    <div className="flex h-full w-full flex-col items-center justify-center gap-2 bg-[#0a0a0e] p-4">
      {feed.map((n, i) => (
        <motion.div
          key={n.title}
          initial={{ opacity: 0.85, x: i * 4 }}
          whileHover={{ x: 4, scale: 1.02 }}
          className="flex w-full max-w-[235px] items-center gap-2.5 rounded-xl border border-white/[0.1] bg-white/[0.04] px-3 py-2 backdrop-blur"
        >
          <span className={`h-2 w-2 shrink-0 rounded-full ${n.tone}`} />
          <div className="min-w-0 flex-1">
            <div className="truncate text-[11px] font-medium text-zinc-100">{n.title}</div>
            <div className="truncate text-[9.5px] text-zinc-400">{n.desc}</div>
          </div>
          <Bell className="h-3 w-3 shrink-0 text-zinc-500" />
        </motion.div>
      ))}
    </div>
  );
}
