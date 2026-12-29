"use client";

import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  Bot,
  Check,
  Code2,
  Copy,
  Download,
  ExternalLink,
  Eye,
  Grid2x2,
  Loader2,
  Maximize2,
  Minimize2,
  Moon,
  RotateCcw,
  SlidersHorizontal,
  Sun,
  Terminal,
} from "lucide-react";
import Link from "next/link";
import { useEffect, useMemo, useRef, useState } from "react";
import {
  RB_CATEGORY_META,
  type RbComponentDetail,
  type RbPropDef,
} from "@/lib/reactbits-types";

interface Props {
  detail: RbComponentDetail;
}

type MainTab = "preview" | "code" | "cli" | "usage";
type CodeLang = "ts" | "js";
type PkgMgr = "npm" | "pnpm" | "bun";
type StageState = "loading" | "ready" | "error";

const PREVIEW_TIMEOUT_MS = 8500;

function stripOuterQuotes(raw: string): string {
  const s = raw.trim();
  if (
    s.length >= 2 &&
    ((s[0] === '"' && s[s.length - 1] === '"') || (s[0] === "'" && s[s.length - 1] === "'"))
  ) {
    return s.slice(1, -1);
  }
  return s;
}

function toHex6(input: string, fallback = "#5227FF"): string {
  const s = input.trim();
  const m6 = /^#([0-9a-fA-F]{6})([0-9a-fA-F]{2})?$/.exec(s);
  if (m6) return `#${m6[1].toLowerCase()}`;
  const m3 = /^#([0-9a-fA-F])([0-9a-fA-F])([0-9a-fA-F])([0-9a-fA-F])?$/.exec(s);
  if (m3) return `#${m3[1]}${m3[1]}${m3[2]}${m3[2]}${m3[3]}${m3[3]}`.toLowerCase();
  const mr =
    /^rgba?\(\s*(\d{1,3})\s*[,\s]\s*(\d{1,3})\s*[,\s]\s*(\d{1,3})(?:\s*[,/]\s*[\d.]+%?)?\s*\)$/i.exec(
      s
    );
  if (mr) {
    const ch = (v: string) =>
      Math.max(0, Math.min(255, Number(v)))
        .toString(16)
        .padStart(2, "0");
    return `#${ch(mr[1])}${ch(mr[2])}${ch(mr[3])}`;
  }
  return fallback;
}

function escapeJsxAttrString(val: string): string {
  return val
    .replace(/\\/g, "\\\\")
    .replace(/"/g, '\\"')
    .replace(/\r/g, "\\r")
    .replace(/\n/g, "\\n")
    .replace(/\t/g, "\\t");
}

function formatByteSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  return `${(bytes / 1024).toFixed(1)} KB`;
}

function parseInitialPropValues(
  props: RbPropDef[],
  category: RbComponentDetail["category"]
): Record<string, string | number | boolean> {
  const out: Record<string, string | number | boolean> = {};
  const isTextAnim = category === "text-animations";

  for (const p of props) {
    if (p.controlKind === "readonly") continue;
    const raw = p.defaultValue === "—" ? "" : p.defaultValue.trim();

    if (p.controlKind === "toggle") {
      out[p.name] = stripOuterQuotes(raw).toLowerCase() === "true";
    } else if (p.controlKind === "slider") {
      const n = Number(stripOuterQuotes(raw));
      out[p.name] = Number.isFinite(n) ? n : p.min ?? 0;
    } else if (p.controlKind === "color") {
      const clean = stripOuterQuotes(raw);
      out[p.name] = clean ? toHex6(clean, "#5227FF") : "#5227FF";
    } else if (p.controlKind === "select") {
      const clean = stripOuterQuotes(raw);
      out[p.name] = clean && (!p.options || p.options.includes(clean)) ? clean : p.options?.[0] ?? "";
    } else {
      const cleanText = stripOuterQuotes(raw);
      if (!cleanText && isTextAnim && /^(text|label|title|heading|message|content)$/i.test(p.name)) {
        out[p.name] = "Isn't this so cool?!";
      } else {
        out[p.name] = cleanText;
      }
    }
  }
  return out;
}

export function RbDocsClient({ detail }: Props) {
  const [tab, setTab] = useState<MainTab>("preview");
  const [codeLang, setCodeLang] = useState<CodeLang>("ts");
  const [activeFileIdx, setActiveFileIdx] = useState(0);
  const [pkgMgr, setPkgMgr] = useState<PkgMgr>("npm");
  const [origin, setOrigin] = useState("http://127.0.0.1:3000");

  // Stage controls & lifecycle state machine
  const [iframeKey, setIframeKey] = useState(0);
  const [showGrid, setShowGrid] = useState(() => detail.category !== "backgrounds");
  const [stageTheme, setStageTheme] = useState<"dark" | "light">("dark");
  const [fullscreen, setFullscreen] = useState(false);
  const [stageState, setStageState] = useState<StageState>("loading");
  const [stageError, setStageError] = useState<string | null>(null);
  const [showAllProps, setShowAllProps] = useState(false);
  const [activeSection, setActiveSection] = useState<string>("preview");

  // Copy & download feedback states
  const [copiedCode, setCopiedCode] = useState(false);
  const [downloaded, setDownloaded] = useState(false);
  const [copiedAiHeader, setCopiedAiHeader] = useState(false);
  const [copiedAiRail, setCopiedAiRail] = useState(false);
  const [copiedRegistryCli, setCopiedRegistryCli] = useState(false);
  const [copiedDepsCli, setCopiedDepsCli] = useState(false);
  const [copiedUsageTab, setCopiedUsageTab] = useState(false);
  const [copiedUsageSection, setCopiedUsageSection] = useState(false);

  // Deterministic initial customize values
  const initialValues = useMemo(
    () => parseInitialPropValues(detail.props, detail.category),
    [detail.props, detail.category]
  );
  const [propValues, setPropValues] =
    useState<Record<string, string | number | boolean>>(initialValues);

  const iframeRef = useRef<HTMLIFrameElement | null>(null);
  const stageContainerRef = useRef<HTMLDivElement | null>(null);
  const stageStateRef = useRef<StageState>("loading");
  const propValuesRef = useRef(propValues);
  const prevDetailIdRef = useRef(detail.id);

  stageStateRef.current = stageState;
  propValuesRef.current = propValues;

  const postToIframe = (payload: Record<string, unknown>) => {
    try {
      const win = iframeRef.current?.contentWindow;
      if (!win) return false;
      win.postMessage(payload, window.location.origin);
      return true;
    } catch {
      return false;
    }
  };

  // Client-side origin for SSR-safe CLI commands
  useEffect(() => {
    setOrigin(window.location.origin);
  }, []);

  // Reset local state when navigating to a different component
  useEffect(() => {
    setPropValues(initialValues);
    propValuesRef.current = initialValues;
    setActiveFileIdx(0);
    setShowAllProps(false);
    setShowGrid(detail.category !== "backgrounds");
    setStageState("loading");
    setStageError(null);
    if (prevDetailIdRef.current !== detail.id) {
      prevDetailIdRef.current = detail.id;
      setIframeKey((k) => k + 1);
    }
  }, [detail.id, detail.category, initialValues]);

  // Reset stage to loading on preview remount or tab switch back to preview
  useEffect(() => {
    if (tab !== "preview") return;
    setStageState("loading");
    setStageError(null);
  }, [tab, detail.id, stageTheme, iframeKey]);

  // Listen for RB_READY / RB_ERROR from preview iframe
  useEffect(() => {
    if (tab !== "preview") return;

    const onMessage = (ev: MessageEvent) => {
      const iframeWin = iframeRef.current?.contentWindow;
      if (!iframeWin || ev.source !== iframeWin) return;
      if (ev.origin !== window.location.origin) return;
      const data = ev.data;
      if (!data || typeof data !== "object") return;

      if (data.type === "RB_READY") {
        setStageError(null);
        setStageState("ready");
        postToIframe({ type: "RB_SET_PROPS", props: propValuesRef.current });
      } else if (data.type === "RB_ERROR") {
        setStageError(
          typeof data.message === "string" && data.message.trim()
            ? data.message
            : "Component threw a runtime error inside preview Boundary."
        );
        setStageState("error");
      }
    };

    window.addEventListener("message", onMessage);
    return () => window.removeEventListener("message", onMessage);
  }, [tab, detail.id, stageTheme, iframeKey]);

  // 8.5-second safety timeout watchdog
  useEffect(() => {
    if (tab !== "preview" || stageState !== "loading") return;

    const timer = window.setTimeout(() => {
      if (stageStateRef.current !== "loading") return;
      setStageError(
        "Preview timed out. The local viewer server may be slow or unreachable (502)."
      );
      setStageState("error");
    }, PREVIEW_TIMEOUT_MS);

    return () => window.clearTimeout(timer);
  }, [tab, stageState, detail.id, stageTheme, iframeKey]);

  // Debounced live prop sync only when iframe is ready
  useEffect(() => {
    if (tab !== "preview" || stageState !== "ready") return;
    const timer = setTimeout(() => {
      postToIframe({ type: "RB_SET_PROPS", props: propValues });
    }, 50);
    return () => clearTimeout(timer);
  }, [propValues, tab, stageState]);

  // Sync native fullscreenchange + Escape fallback
  useEffect(() => {
    const onFullscreenChange = () => {
      setFullscreen(document.fullscreenElement === stageContainerRef.current);
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !document.fullscreenElement && fullscreen) {
        setFullscreen(false);
      }
    };
    document.addEventListener("fullscreenchange", onFullscreenChange);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("fullscreenchange", onFullscreenChange);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [fullscreen]);

  // Active TOC rail tracking via IntersectionObserver
  useEffect(() => {
    const ids = ["preview", "customize", "usage", "props"];
    const els = ids
      .map((id) => document.getElementById(id))
      .filter((el): el is HTMLElement => Boolean(el));
    if (els.length === 0 || typeof IntersectionObserver === "undefined") return;

    const observer = new IntersectionObserver(
      (entries) => {
        const visible = entries.find((e) => e.isIntersecting);
        if (visible?.target?.id) setActiveSection(visible.target.id);
      },
      { rootMargin: "-20% 0px -65% 0px" }
    );
    els.forEach((el) => observer.observe(el));
    return () => observer.disconnect();
  }, [detail.id]);

  const editableProps = useMemo(
    () => detail.props.filter((p) => p.controlKind !== "readonly"),
    [detail.props]
  );

  const visibleProps = showAllProps ? editableProps : editableProps.slice(0, 12);

  const dynamicUsage = useMemo(() => {
    const entries = (showAllProps ? editableProps : editableProps.slice(0, 12)).filter(
      (p) => propValues[p.name] !== undefined
    );
    if (entries.length === 0) return detail.usageSnippet;
    const lines = entries.map((p) => {
      const val = propValues[p.name];
      if (typeof val === "string") {
        if (val.includes("\n")) return `  ${p.name}={${JSON.stringify(val)}}`;
        return `  ${p.name}="${escapeJsxAttrString(val)}"`;
      }
      return `  ${p.name}={${String(val)}}`;
    });
    return `import ${detail.exportName} from '@/components/${detail.exportName}';\n\nexport default function Demo() {\n  return (\n    <${detail.exportName}\n${lines.join("\n")}\n    />\n  );\n}`;
  }, [detail.exportName, detail.usageSnippet, editableProps, propValues, showAllProps]);

  // Scoped npm package safe version stripping (preserves @scope/pkg)
  const depsNames = useMemo(
    () => detail.dependencies.map((d) => d.replace(/(?!^)@.*$/, "") || d).filter(Boolean),
    [detail.dependencies]
  );

  const registryCommand = useMemo(() => {
    const url = `${origin}/api/reactbits/registry/${encodeURIComponent(detail.slug)}`;
    if (pkgMgr === "pnpm") return `pnpm dlx shadcn@latest add ${url}`;
    if (pkgMgr === "bun") return `bunx --bun shadcn@latest add ${url}`;
    return `npx shadcn@latest add ${url}`;
  }, [pkgMgr, origin, detail.slug]);

  const depsCommand = useMemo(() => {
    if (depsNames.length === 0) return "";
    const pkgs = depsNames.join(" ");
    if (pkgMgr === "pnpm") return `pnpm add ${pkgs}`;
    if (pkgMgr === "bun") return `bun add ${pkgs}`;
    return `npm install ${pkgs}`;
  }, [pkgMgr, depsNames]);

  const activeFile = detail.files[activeFileIdx] || detail.files[0];
  const hasJsVariant = Boolean(activeFile?.jsContent);
  const displayedCode =
    codeLang === "js"
      ? activeFile?.jsContent || activeFile?.content || ""
      : activeFile?.content || "";
  const codeLines = useMemo(
    () => (displayedCode ? displayedCode.split(/\r?\n/) : []),
    [displayedCode]
  );
  const codeByteSize = useMemo(
    () => (displayedCode ? new TextEncoder().encode(displayedCode).length : 0),
    [displayedCode]
  );

  const downloadActiveFile = () => {
    if (!displayedCode) return;
    const fileName = activeFile?.path.split("/").pop() || `${detail.exportName}.tsx`;
    const outName =
      codeLang === "js" && hasJsVariant
        ? fileName.replace(/\.tsx$/i, ".jsx").replace(/\.ts$/i, ".js")
        : fileName;
    const mime = /\.css$/i.test(outName)
      ? "text/css;charset=utf-8"
      : "text/plain;charset=utf-8";
    const blob = new Blob([displayedCode], { type: mime });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = outName;
    document.body.appendChild(a);
    a.click();
    a.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    setDownloaded(true);
    window.setTimeout(() => setDownloaded(false), 1600);
  };

  const copyText = (text: string, setter: (v: boolean) => void) => {
    if (!text) return;
    navigator.clipboard?.writeText(text).catch(() => {});
    setter(true);
    window.setTimeout(() => setter(false), 1600);
  };

  const handleIframeLoad = () => {
    try {
      const bodyText = iframeRef.current?.contentDocument?.body?.innerText?.trim() || "";
      if (bodyText === "Preview unavailable" || bodyText === "Preview server unreachable") {
        setStageError(`Preview endpoint failed: ${bodyText}`);
        setStageState("error");
        return;
      }
    } catch {
      // ignore cross-origin access errors
    }
    // Flush props on load as fallback in case RB_READY is delayed
    postToIframe({ type: "RB_SET_PROPS", props: propValuesRef.current });
  };

  const reloadPreview = () => {
    setStageError(null);
    setStageState("loading");
    setIframeKey((k) => k + 1);
  };

  const handleReplay = () => {
    if (stageStateRef.current === "ready" && postToIframe({ type: "RB_REPLAY" })) {
      postToIframe({ type: "RB_SET_PROPS", props: propValuesRef.current });
      return;
    }
    reloadPreview();
  };

  const handleResetProps = () => {
    setPropValues(initialValues);
    propValuesRef.current = initialValues;
    if (stageStateRef.current === "ready") {
      postToIframe({ type: "RB_SET_PROPS", props: initialValues });
      postToIframe({ type: "RB_REPLAY" });
    } else {
      reloadPreview();
    }
  };

  const toggleFullscreen = () => {
    const el = stageContainerRef.current;
    if (!el) return;
    if (!document.fullscreenElement) {
      if (fullscreen) {
        setFullscreen(false);
        return;
      }
      el.requestFullscreen?.().catch(() => setFullscreen(true));
    } else {
      document.exitFullscreen?.().catch(() => setFullscreen(false));
    }
  };

  const scrollToSection = (e: React.MouseEvent<HTMLAnchorElement>, id: string) => {
    e.preventDefault();
    const target = document.getElementById(id);
    if (target) {
      target.scrollIntoView({ behavior: "smooth", block: "start" });
      setActiveSection(id);
    }
  };

  const meta = RB_CATEGORY_META[detail.category];
  const stageSrc = `/api/preview/${encodeURIComponent(detail.id)}?theme=${stageTheme}`;
  const isTallStage =
    detail.category === "backgrounds" || detail.slug === "card-swap" || detail.slug === "dock";

  const tocItems = [
    { id: "preview", label: "Preview & Code" },
    ...(editableProps.length > 0
      ? [{ id: "customize", label: `Customize (${editableProps.length})` }]
      : []),
    { id: "usage", label: "Usage" },
    { id: "props", label: `Props (${detail.props.length})` },
  ];

  return (
    <div className="flex min-w-0 flex-1 justify-center">
      {/* CENTER WORKSPACE */}
      <article className="min-w-0 max-w-4xl flex-1 px-4 py-8 sm:px-8 lg:px-10">
        {/* Breadcrumb */}
        <nav aria-label="Breadcrumb" className="flex flex-wrap items-center gap-2 text-[12.5px] font-medium text-[#9E95B0]">
          <Link href="/reactbits" className="transition hover:text-white">
            React Bits
          </Link>
          <span aria-hidden="true">/</span>
          <Link
            href={`/reactbits?category=${detail.category}#directory`}
            className="inline-flex items-center gap-1.5 transition hover:text-white"
          >
            <span className="h-1.5 w-1.5 rounded-full" style={{ backgroundColor: meta.accent }} />
            {meta.label}
          </Link>
          <span aria-hidden="true">/</span>
          <span className="text-[#ECECEF]">{detail.title}</span>
        </nav>

        {/* Header */}
        <div className="mt-4 flex flex-wrap items-start justify-between gap-4">
          <div className="min-w-0">
            <h1 className="rb-headline-gradient text-3xl font-extrabold tracking-[-0.03em] sm:text-4xl">
              {detail.title}
            </h1>
            {detail.description && (
              <p className="mt-2.5 max-w-2xl text-[15px] leading-relaxed text-[#B497CF]">
                {detail.description}
              </p>
            )}
          </div>

          <button
            type="button"
            onClick={() => copyText(detail.copyForAiMarkdown, setCopiedAiHeader)}
            className="inline-flex h-9 shrink-0 items-center gap-2 rounded-full border border-[#271E37] bg-[#0D0716] px-4 text-[12.5px] font-semibold text-[#ECECEF] transition hover:border-[#5227FF] hover:bg-[#1A1128]"
          >
            {copiedAiHeader ? (
              <>
                <Check className="h-3.5 w-3.5 text-[#4ADE80]" />
                Copied for AI
              </>
            ) : (
              <>
                <Bot className="h-3.5 w-3.5 text-[#B84DFF]" />
                Copy for AI
              </>
            )}
          </button>
        </div>

        {/* Dependencies Pills */}
        <div className="mt-4 flex flex-wrap items-center gap-2">
          <span className="font-mono text-[11px] uppercase tracking-wider text-[#9E95B0]">
            Deps:
          </span>
          {depsNames.length > 0 ? (
            depsNames.map((dep) => (
              <span
                key={dep}
                className="rounded-full border border-[#271E37] bg-[#0D0716] px-2.5 py-0.5 font-mono text-[11px] text-[#B497CF]"
              >
                {dep}
              </span>
            ))
          ) : (
            <span className="rounded-full border border-[#271E37] bg-[#0D0716] px-2.5 py-0.5 font-mono text-[11px] text-[#4ADE80]">
              Zero deps
            </span>
          )}
        </div>

        {/* Compact Mobile / Tablet Jump Strip (< xl) */}
        <div className="rb-scrollbar mt-5 flex items-center gap-2 overflow-x-auto pb-1 xl:hidden">
          {tocItems.map((item) => (
            <a
              key={item.id}
              href={`#${item.id}`}
              onClick={(e) => scrollToSection(e, item.id)}
              className={`shrink-0 rounded-full border px-3 py-1 font-mono text-[11px] transition ${
                activeSection === item.id
                  ? "border-[#5227FF] bg-[#5227FF]/20 text-white"
                  : "border-[#271E37] bg-[#0D0716] text-[#9E95B0] hover:text-white"
              }`}
            >
              {item.label}
            </a>
          ))}
        </div>

        {/* Segmented Tabs: Preview | Code | CLI | Usage */}
        <div id="preview" className="mt-7 flex scroll-mt-20 flex-wrap items-center justify-between gap-3">
          <div
            role="tablist"
            aria-label="Component view mode"
            className="rb-scrollbar inline-flex max-w-full items-center overflow-x-auto rounded-full border border-[#271E37] bg-[#0D0716] p-1"
          >
            {(
              [
                { id: "preview", label: "Preview", icon: Eye },
                { id: "code", label: "Code", icon: Code2 },
                { id: "cli", label: "CLI", icon: Terminal },
                { id: "usage", label: "Usage", icon: SlidersHorizontal },
              ] as const
            ).map(({ id, label, icon: Icon }) => {
              const active = tab === id;
              return (
                <button
                  key={id}
                  role="tab"
                  aria-selected={active}
                  type="button"
                  onClick={() => setTab(id)}
                  className={`inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-full px-3 py-1.5 text-[13px] font-semibold transition sm:px-4 ${
                    active
                      ? "bg-[#5227FF] text-white shadow-[0_0_18px_rgba(82,39,255,0.45)]"
                      : "text-[#9E95B0] hover:text-white"
                  }`}
                >
                  <Icon className="h-3.5 w-3.5" />
                  {label}
                </button>
              );
            })}
          </div>

          <span className="font-mono text-[11.5px] text-[#9E95B0]">
            {detail.line_count} lines · {detail.file_count} file{detail.file_count !== 1 ? "s" : ""}
          </span>
        </div>

        {/* TAB 1: LIVE INTERACTIVE PREVIEW STAGE */}
        {tab === "preview" && (
          <div
            ref={stageContainerRef}
            className={`relative mt-4 overflow-hidden rounded-[20px] border border-[#271E37] overscroll-contain ${
              stageTheme === "dark" ? "bg-[#06040D]" : "bg-[#F8F8FA]"
            } ${
              fullscreen
                ? "fixed inset-4 z-[90] h-auto"
                : isTallStage
                ? "h-[480px] sm:h-[520px]"
                : "h-[420px] sm:h-[460px]"
            }`}
          >
            {showGrid && (
              <div
                className={`pointer-events-none absolute inset-0 opacity-70 ${
                  stageTheme === "dark" ? "rb-dot-grid" : "rb-dot-grid-light"
                }`}
              />
            )}

            {/* Floating Top-Right Toolbar (z-30, translucent idle -> crisp hover) */}
            <div className="absolute right-3.5 top-3.5 z-30 flex max-w-[calc(100%-1.75rem)] items-center gap-1.5 rounded-full border border-[#271E37] bg-[#060010]/85 p-1 opacity-85 backdrop-blur-md transition-opacity hover:opacity-100">
              <button
                type="button"
                onClick={handleReplay}
                title="Replay animation"
                aria-label="Replay animation"
                className="inline-flex h-7 items-center gap-1.5 rounded-full px-2.5 text-[11.5px] font-medium text-[#ECECEF] transition hover:bg-[#1A1128] hover:text-white"
              >
                <RotateCcw className="h-3.5 w-3.5 text-[#B84DFF]" />
                <span className="hidden sm:inline">Replay</span>
              </button>
              <button
                type="button"
                onClick={() => setShowGrid((g) => !g)}
                title="Toggle dot grid"
                aria-label="Toggle dot grid"
                aria-pressed={showGrid}
                className={`inline-flex h-7 w-7 items-center justify-center rounded-full transition ${
                  showGrid ? "bg-[#1A1128] text-white" : "text-[#9E95B0] hover:text-white"
                }`}
              >
                <Grid2x2 className="h-3.5 w-3.5" />
              </button>
              <button
                type="button"
                onClick={() => setStageTheme((t) => (t === "dark" ? "light" : "dark"))}
                title="Toggle stage theme"
                aria-label="Toggle stage theme"
                className="inline-flex h-7 w-7 items-center justify-center rounded-full text-[#9E95B0] transition hover:bg-[#1A1128] hover:text-white"
              >
                {stageTheme === "dark" ? <Sun className="h-3.5 w-3.5" /> : <Moon className="h-3.5 w-3.5" />}
              </button>
              <button
                type="button"
                onClick={toggleFullscreen}
                title="Toggle fullscreen"
                aria-label="Toggle fullscreen"
                aria-pressed={fullscreen}
                className="inline-flex h-7 w-7 items-center justify-center rounded-full text-[#9E95B0] transition hover:bg-[#1A1128] hover:text-white"
              >
                {fullscreen ? <Minimize2 className="h-3.5 w-3.5" /> : <Maximize2 className="h-3.5 w-3.5" />}
              </button>
            </div>

            {/* Loading Overlay */}
            {stageState === "loading" && (
              <div
                role="status"
                aria-live="polite"
                className={`pointer-events-none absolute inset-0 z-20 flex flex-col items-center justify-center gap-2.5 backdrop-blur-[2px] ${
                  stageTheme === "dark"
                    ? "bg-[#06040D]/80 text-[#B497CF]"
                    : "bg-[#F8F8FA]/80 text-slate-600"
                }`}
              >
                <Loader2 className="h-6 w-6 animate-spin text-[#B84DFF]" />
                <span className="font-mono text-[12px]">Loading live preview…</span>
              </div>
            )}

            {/* Error & Timeout Recovery Overlay */}
            {stageState === "error" && (
              <div
                role="alert"
                className={`absolute inset-0 z-[25] flex flex-col items-center justify-center gap-4 p-6 text-center ${
                  stageTheme === "dark" ? "bg-[#06040D]/95" : "bg-[#F8F8FA]/95"
                }`}
              >
                <div className="flex h-10 w-10 items-center justify-center rounded-full border border-rose-500/30 bg-rose-500/10 text-rose-400">
                  <AlertTriangle className="h-5 w-5" />
                </div>
                <div className="max-w-md space-y-1">
                  <div
                    className={`text-[14px] font-semibold ${
                      stageTheme === "dark" ? "text-white" : "text-slate-900"
                    }`}
                  >
                    Preview unavailable
                  </div>
                  <p
                    className={`font-mono text-[12px] leading-relaxed ${
                      stageTheme === "dark" ? "text-[#9E95B0]" : "text-slate-600"
                    }`}
                  >
                    {stageError || "Unable to render this component in the sandbox."}
                  </p>
                </div>
                <div className="flex flex-wrap items-center justify-center gap-2.5">
                  <button
                    type="button"
                    onClick={reloadPreview}
                    className="inline-flex h-8 items-center gap-1.5 rounded-full bg-[#5227FF] px-4 text-[12px] font-semibold text-white transition hover:bg-[#623BFF]"
                  >
                    <RotateCcw className="h-3.5 w-3.5" />
                    Retry
                  </button>
                  <a
                    href={stageSrc}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex h-8 items-center gap-1.5 rounded-full border border-[#271E37] bg-[#0D0716] px-4 text-[12px] font-semibold text-[#ECECEF] transition hover:border-[#B497CF]/50 hover:text-white"
                  >
                    <ExternalLink className="h-3.5 w-3.5 text-[#B84DFF]" />
                    Open in New Tab
                  </a>
                </div>
              </div>
            )}

            <iframe
              key={`${detail.id}-${stageTheme}-${iframeKey}`}
              ref={iframeRef}
              src={stageSrc}
              title={`${detail.title} live preview`}
              sandbox="allow-scripts allow-same-origin"
              onLoad={handleIframeLoad}
              onError={() => {
                setStageError("Failed to load preview iframe.");
                setStageState("error");
              }}
              className="relative z-10 h-full w-full border-0 bg-transparent"
            />
          </div>
        )}

        {/* TAB 2: SOURCE CODE (TS / JS) */}
        {tab === "code" && (
          <div className="mt-4 overflow-hidden rounded-[20px] border border-[#271E37] bg-[#06040D]">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#271E37] bg-[#0D0716] px-4 py-2.5">
              <div className="flex flex-wrap items-center gap-1.5">
                {detail.files.map((f, idx) => (
                  <button
                    key={f.path}
                    type="button"
                    onClick={() => setActiveFileIdx(idx)}
                    className={`rounded-lg px-2.5 py-1 font-mono text-[11.5px] font-medium transition ${
                      activeFileIdx === idx
                        ? "bg-[#1A1128] text-white ring-1 ring-[#5227FF]/50"
                        : "text-[#9E95B0] hover:text-white"
                    }`}
                  >
                    {codeLang === "js" && f.jsContent
                      ? f.path.replace(/\.tsx$/i, ".jsx").replace(/\.ts$/i, ".js")
                      : f.path}
                  </button>
                ))}
                {displayedCode && (
                  <span className="ml-1 rounded-md border border-[#271E37] bg-[#06040D] px-2 py-0.5 font-mono text-[10.5px] text-[#9E95B0]">
                    {codeLines.length} lines · {formatByteSize(codeByteSize)}
                  </span>
                )}
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <div className="inline-flex rounded-full border border-[#271E37] bg-[#060010] p-0.5 font-mono text-[11px]">
                  <button
                    type="button"
                    onClick={() => setCodeLang("ts")}
                    className={`rounded-full px-2.5 py-0.5 font-semibold transition ${
                      codeLang === "ts" ? "bg-[#5227FF] text-white" : "text-[#9E95B0] hover:text-white"
                    }`}
                  >
                    TS + TW
                  </button>
                  <button
                    type="button"
                    onClick={() => setCodeLang("js")}
                    className={`rounded-full px-2.5 py-0.5 font-semibold transition ${
                      codeLang === "js" ? "bg-[#5227FF] text-white" : "text-[#9E95B0] hover:text-white"
                    }`}
                  >
                    JS + TW
                  </button>
                </div>

                <button
                  type="button"
                  disabled={!displayedCode}
                  onClick={downloadActiveFile}
                  className="inline-flex items-center gap-1.5 rounded-full border border-[#271E37] bg-[#130B20] px-3 py-1 text-[11.5px] font-semibold text-[#ECECEF] transition hover:border-[#B497CF]/50 hover:text-white disabled:cursor-not-allowed disabled:opacity-40"
                >
                  {downloaded ? (
                    <>
                      <Check className="h-3.5 w-3.5 text-[#4ADE80]" /> Downloaded
                    </>
                  ) : (
                    <>
                      <Download className="h-3.5 w-3.5 text-[#B84DFF]" /> Download
                    </>
                  )}
                </button>

                <button
                  type="button"
                  disabled={!displayedCode}
                  onClick={() => copyText(displayedCode, setCopiedCode)}
                  className="inline-flex items-center gap-1.5 rounded-full border border-[#271E37] bg-[#130B20] px-3 py-1 text-[11.5px] font-semibold text-white transition hover:border-[#5227FF] disabled:cursor-not-allowed disabled:opacity-40"
                >
                  {copiedCode ? (
                    <>
                      <Check className="h-3.5 w-3.5 text-[#4ADE80]" /> Copied
                    </>
                  ) : (
                    <>
                      <Copy className="h-3.5 w-3.5 text-[#B497CF]" /> Copy
                    </>
                  )}
                </button>
              </div>
            </div>

            {!displayedCode ? (
              <div className="p-10 text-center text-[13px] text-[#9E95B0]">
                No source files available for this component.
              </div>
            ) : (
              <div className="rb-scrollbar max-h-[520px] overflow-auto p-4 font-mono text-[12.5px] leading-relaxed text-[#ECECEF]">
                <table className="w-full border-collapse">
                  <tbody>
                    {codeLines.map((line, i) => (
                      <tr key={i} className="hover:bg-white/[0.025]">
                        <td className="w-10 select-none pr-4 text-right align-top tabular-nums text-[#9E95B0]/45">
                          {i + 1}
                        </td>
                        <td className="whitespace-pre text-[#ECECEF]">{line || " "}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}

        {/* TAB 3: CLI INSTALL */}
        {tab === "cli" && (
          <div className="mt-4 space-y-4 overflow-hidden rounded-[20px] border border-[#271E37] bg-[#06040D] p-5">
            <div className="inline-flex rounded-full border border-[#271E37] bg-[#0D0716] p-1 font-mono text-[11.5px]">
              {(["npm", "pnpm", "bun"] as const).map((m) => (
                <button
                  key={m}
                  type="button"
                  onClick={() => setPkgMgr(m)}
                  className={`rounded-full px-3.5 py-1 font-semibold transition ${
                    pkgMgr === m ? "bg-[#5227FF] text-white" : "text-[#9E95B0] hover:text-white"
                  }`}
                >
                  {m}
                </button>
              ))}
            </div>

            {/* Registry CLI */}
            <div>
              <div className="flex items-center justify-between gap-2">
                <span className="font-mono text-[11px] font-semibold uppercase tracking-wider text-[#9E95B0]">
                  Add via Local shadcn Registry
                </span>
                <button
                  type="button"
                  onClick={() => copyText(registryCommand, setCopiedRegistryCli)}
                  className="inline-flex items-center gap-1.5 rounded-full border border-[#271E37] bg-[#130B20] px-3 py-1 text-[11.5px] font-semibold text-white transition hover:border-[#5227FF]"
                >
                  {copiedRegistryCli ? (
                    <>
                      <Check className="h-3 w-3 text-[#4ADE80]" /> Copied
                    </>
                  ) : (
                    <>
                      <Copy className="h-3 w-3 text-[#B497CF]" /> Copy
                    </>
                  )}
                </button>
              </div>
              <pre className="rb-scrollbar mt-2 overflow-x-auto rounded-xl border border-[#271E37] bg-[#0D0716] p-3.5 font-mono text-[12.5px] text-[#E2D4F8]">
                <code>{registryCommand}</code>
              </pre>
            </div>

            {/* Dependencies Install */}
            <div>
              <div className="flex items-center justify-between gap-2">
                <span className="font-mono text-[11px] font-semibold uppercase tracking-wider text-[#9E95B0]">
                  Install Peer Dependencies
                </span>
                {depsCommand && (
                  <button
                    type="button"
                    onClick={() => copyText(depsCommand, setCopiedDepsCli)}
                    className="inline-flex items-center gap-1.5 rounded-full border border-[#271E37] bg-[#130B20] px-3 py-1 text-[11.5px] font-semibold text-white transition hover:border-[#5227FF]"
                  >
                    {copiedDepsCli ? (
                      <>
                        <Check className="h-3 w-3 text-[#4ADE80]" /> Copied
                      </>
                    ) : (
                      <>
                        <Copy className="h-3 w-3 text-[#B497CF]" /> Copy
                      </>
                    )}
                  </button>
                )}
              </div>
              {depsCommand ? (
                <pre className="rb-scrollbar mt-2 overflow-x-auto rounded-xl border border-[#271E37] bg-[#0D0716] p-3.5 font-mono text-[12.5px] text-[#ECECEF]">
                  <code>{depsCommand}</code>
                </pre>
              ) : (
                <div className="mt-2 rounded-xl border border-[#271E37] bg-[#0D0716] px-4 py-3 font-mono text-[12px] text-[#4ADE80]">
                  No external dependencies required.
                </div>
              )}
            </div>
          </div>
        )}

        {/* TAB 4: USAGE */}
        {tab === "usage" && (
          <div className="mt-4 overflow-hidden rounded-[20px] border border-[#271E37] bg-[#06040D]">
            <div className="flex items-center justify-between border-b border-[#271E37] bg-[#0D0716] px-4 py-2.5">
              <span className="font-mono text-[12px] text-[#B497CF]">Usage.tsx</span>
              <button
                type="button"
                onClick={() => copyText(dynamicUsage, setCopiedUsageTab)}
                className="inline-flex items-center gap-1.5 rounded-full border border-[#271E37] bg-[#130B20] px-3 py-1 text-[11.5px] font-semibold text-white transition hover:border-[#5227FF]"
              >
                {copiedUsageTab ? (
                  <>
                    <Check className="h-3.5 w-3.5 text-[#4ADE80]" /> Copied
                  </>
                ) : (
                  <>
                    <Copy className="h-3.5 w-3.5 text-[#B497CF]" /> Copy
                  </>
                )}
              </button>
            </div>
            <pre className="rb-scrollbar overflow-x-auto p-5 font-mono text-[12.5px] leading-relaxed text-[#ECECEF]">
              <code>{dynamicUsage}</code>
            </pre>
          </div>
        )}

        {/* CUSTOMIZE PANEL */}
        {editableProps.length > 0 && (
          <section
            id="customize"
            className="mt-8 scroll-mt-20 rounded-2xl border border-[#271E37] bg-[#0D0716] p-5 sm:p-6"
          >
            <div className="flex items-center justify-between gap-3">
              <div>
                <h2 className="text-[18px] font-bold tracking-[-0.02em] text-white">Customize</h2>
                <p className="mt-0.5 text-[12.5px] text-[#9E95B0]">
                  Tweak live props parsed directly from{" "}
                  <code className="font-mono text-[#B497CF]">{detail.exportName}</code>
                </p>
              </div>
              <button
                type="button"
                onClick={handleResetProps}
                className="inline-flex items-center gap-1.5 rounded-full border border-[#271E37] bg-[#130B20] px-3 py-1 text-[12px] font-semibold text-[#B497CF] transition hover:border-[#B497CF]/40 hover:text-white"
              >
                <RotateCcw className="h-3 w-3" /> Reset
              </button>
            </div>

            <div className="mt-5 grid grid-cols-1 gap-4 sm:grid-cols-2">
              {visibleProps.map((prop) => {
                const val = propValues[prop.name];
                return (
                  <div
                    key={prop.name}
                    className="rounded-xl border border-[#271E37] bg-[#06040D] px-3.5 py-3"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <label
                        htmlFor={`rb-prop-${prop.name}`}
                        className="font-mono text-[12px] font-semibold text-[#ECECEF]"
                      >
                        {prop.name}
                      </label>
                      {prop.controlKind === "slider" && (
                        <span className="font-mono text-[11.5px] tabular-nums text-[#B84DFF]">
                          {String(val)}
                        </span>
                      )}
                    </div>

                    <div className="mt-2">
                      {prop.controlKind === "slider" && (
                        <input
                          id={`rb-prop-${prop.name}`}
                          type="range"
                          min={prop.min ?? 0}
                          max={prop.max ?? 100}
                          step={prop.step ?? 1}
                          value={Number(val ?? 0)}
                          onChange={(e) =>
                            setPropValues((prev) => ({
                              ...prev,
                              [prop.name]: Number(e.target.value),
                            }))
                          }
                          className="h-1.5 w-full cursor-pointer accent-[#5227FF]"
                        />
                      )}

                      {prop.controlKind === "toggle" && (
                        <button
                          id={`rb-prop-${prop.name}`}
                          type="button"
                          role="switch"
                          aria-checked={Boolean(val)}
                          onClick={() =>
                            setPropValues((prev) => ({ ...prev, [prop.name]: !prev[prop.name] }))
                          }
                          className={`inline-flex h-6 w-11 items-center rounded-full p-0.5 transition ${
                            val ? "bg-[#5227FF]" : "bg-[#271E37]"
                          }`}
                        >
                          <span
                            className={`h-5 w-5 rounded-full bg-white transition ${
                              val ? "translate-x-5" : "translate-x-0"
                            }`}
                          />
                        </button>
                      )}

                      {prop.controlKind === "color" && (
                        <div className="flex items-center gap-2.5">
                          <input
                            id={`rb-prop-${prop.name}`}
                            type="color"
                            value={toHex6(String(val || "#5227FF"))}
                            onChange={(e) =>
                              setPropValues((prev) => ({ ...prev, [prop.name]: e.target.value }))
                            }
                            className="h-7 w-9 shrink-0 cursor-pointer rounded border border-[#271E37] bg-transparent"
                          />
                          <input
                            type="text"
                            aria-label={`${prop.name} hex value`}
                            value={String(val ?? "")}
                            onChange={(e) =>
                              setPropValues((prev) => ({ ...prev, [prop.name]: e.target.value }))
                            }
                            className="h-7 w-full rounded-md border border-[#271E37] bg-[#0D0716] px-2 font-mono text-[11.5px] text-[#ECECEF] outline-none focus:border-[#5227FF]"
                          />
                        </div>
                      )}

                      {prop.controlKind === "select" && prop.options && (
                        <select
                          id={`rb-prop-${prop.name}`}
                          value={String(val ?? "")}
                          onChange={(e) =>
                            setPropValues((prev) => ({ ...prev, [prop.name]: e.target.value }))
                          }
                          className="h-8 w-full rounded-lg border border-[#271E37] bg-[#0D0716] px-2.5 font-mono text-[12px] text-white outline-none focus:border-[#5227FF]"
                        >
                          {prop.options.map((opt) => (
                            <option key={opt} value={opt}>
                              {opt}
                            </option>
                          ))}
                        </select>
                      )}

                      {prop.controlKind === "text" && (
                        <input
                          id={`rb-prop-${prop.name}`}
                          type="text"
                          value={String(val ?? "")}
                          onChange={(e) =>
                            setPropValues((prev) => ({ ...prev, [prop.name]: e.target.value }))
                          }
                          className="h-8 w-full rounded-lg border border-[#271E37] bg-[#0D0716] px-2.5 text-[12.5px] text-white outline-none focus:border-[#5227FF]"
                        />
                      )}
                    </div>
                  </div>
                );
              })}
            </div>

            {editableProps.length > 12 && (
              <div className="mt-4 flex justify-center">
                <button
                  type="button"
                  onClick={() => setShowAllProps((v) => !v)}
                  className="inline-flex items-center gap-1.5 rounded-full border border-[#271E37] bg-[#130B20] px-4 py-1.5 text-[12px] font-semibold text-[#B497CF] transition hover:border-[#5227FF] hover:text-white"
                >
                  {showAllProps ? "Show fewer props" : `Show all ${editableProps.length} props`}
                </button>
              </div>
            )}
          </section>
        )}

        {/* LIVE USAGE SNIPPET */}
        <section id="usage" className="mt-10 scroll-mt-20">
          <div className="flex items-center justify-between">
            <h2 className="text-xl font-bold tracking-[-0.02em] text-white">Usage</h2>
            <button
              type="button"
              onClick={() => copyText(dynamicUsage, setCopiedUsageSection)}
              className="inline-flex items-center gap-1.5 rounded-full border border-[#271E37] bg-[#0D0716] px-3 py-1 text-[11.5px] font-semibold text-[#B497CF] transition hover:text-white"
            >
              {copiedUsageSection ? (
                <>
                  <Check className="h-3 w-3 text-[#4ADE80]" /> Copied
                </>
              ) : (
                <>
                  <Copy className="h-3 w-3" /> Copy Snippet
                </>
              )}
            </button>
          </div>
          <pre className="rb-scrollbar mt-3 overflow-x-auto rounded-xl border border-[#271E37] bg-[#06040D] p-4 font-mono text-[12.5px] leading-relaxed text-[#ECECEF]">
            <code>{dynamicUsage}</code>
          </pre>
        </section>

        {/* PROPS REFERENCE TABLE */}
        <section id="props" className="mt-10 scroll-mt-20">
          <h2 className="text-xl font-bold tracking-[-0.02em] text-white">Props</h2>
          {detail.props.length === 0 ? (
            <p className="mt-3 text-[13.5px] text-[#9E95B0]">
              This component does not declare an exported Props interface. Inspect the Code tab for
              internal configuration constants.
            </p>
          ) : (
            <div className="rb-scrollbar mt-3 overflow-x-auto rounded-xl border border-[#271E37] bg-[#0D0716]">
              <table className="w-full min-w-[600px] border-collapse text-left text-[13px]">
                <thead>
                  <tr className="border-b border-[#271E37] bg-[#06040D] font-mono text-[11px] uppercase tracking-wider text-[#9E95B0]">
                    <th className="px-4 py-3">Property</th>
                    <th className="px-4 py-3">Type</th>
                    <th className="px-4 py-3">Default</th>
                    <th className="px-4 py-3">Description</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#271E37]/70">
                  {detail.props.map((p) => (
                    <tr key={p.name} className="hover:bg-[#130B20]/70">
                      <td className="whitespace-nowrap px-4 py-3 align-top font-mono text-[12.5px] font-semibold text-[#E2D4F8]">
                        {p.name}
                        {p.required && (
                          <span className="ml-2 inline-flex items-center rounded-full border border-[#FF9FFC]/30 bg-[#FF9FFC]/10 px-1.5 py-0.5 text-[9.5px] font-semibold uppercase tracking-wider text-[#FF9FFC]">
                            Required
                          </span>
                        )}
                      </td>
                      <td className="max-w-[240px] px-4 py-3 align-top font-mono text-[11.5px] text-[#B84DFF]">
                        <code className="[overflow-wrap:anywhere]">{p.type}</code>
                      </td>
                      <td className="max-w-[160px] px-4 py-3 align-top font-mono text-[11.5px] text-[#9E95B0] [overflow-wrap:anywhere]">
                        {p.defaultValue}
                      </td>
                      <td className="px-4 py-3 align-top text-[12.5px] text-[#B497CF]">
                        {p.description}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>

        {/* PREV / NEXT NAVIGATION */}
        <nav
          aria-label="Component pagination"
          className="mt-14 grid grid-cols-1 gap-4 border-t border-[#271E37] pt-8 sm:grid-cols-2"
        >
          {detail.prev ? (
            <Link
              href={`/reactbits/${detail.prev.category}/${detail.prev.slug}`}
              className="group flex items-center gap-3 rounded-2xl border border-[#271E37] bg-[#0D0716] p-4 transition hover:border-[#B497CF]/40 hover:bg-[#130B20]"
            >
              <ArrowLeft className="h-4 w-4 shrink-0 text-[#9E95B0] transition group-hover:-translate-x-0.5 group-hover:text-white" />
              <div className="min-w-0">
                <div className="font-mono text-[10.5px] uppercase tracking-wider text-[#9E95B0]">
                  Previous · {RB_CATEGORY_META[detail.prev.category].shortLabel}
                </div>
                <div className="truncate text-[14.5px] font-bold text-white">
                  {detail.prev.title}
                </div>
              </div>
            </Link>
          ) : (
            <div className="hidden sm:block" />
          )}

          {detail.next ? (
            <Link
              href={`/reactbits/${detail.next.category}/${detail.next.slug}`}
              className="group flex items-center justify-end gap-3 rounded-2xl border border-[#271E37] bg-[#0D0716] p-4 text-right transition hover:border-[#B497CF]/40 hover:bg-[#130B20]"
            >
              <div className="min-w-0">
                <div className="font-mono text-[10.5px] uppercase tracking-wider text-[#9E95B0]">
                  Next · {RB_CATEGORY_META[detail.next.category].shortLabel}
                </div>
                <div className="truncate text-[14.5px] font-bold text-white">
                  {detail.next.title}
                </div>
              </div>
              <ArrowRight className="h-4 w-4 shrink-0 text-[#9E95B0] transition group-hover:translate-x-0.5 group-hover:text-white" />
            </Link>
          ) : (
            <div className="hidden sm:block" />
          )}
        </nav>
      </article>

      {/* RIGHT TOC RAIL (196px on xl) */}
      <aside className="sticky top-16 hidden h-[calc(100vh-4rem)] w-[196px] shrink-0 px-4 py-8 xl:block">
        <div className="font-mono text-[10.5px] font-bold uppercase tracking-[0.12em] text-[#9E95B0]">
          On This Page
        </div>
        <ul className="mt-3 space-y-2 border-l border-[#271E37] pl-3 text-[12.5px]">
          {tocItems.map((item) => {
            const isActive = activeSection === item.id;
            return (
              <li key={item.id}>
                <a
                  href={`#${item.id}`}
                  onClick={(e) => scrollToSection(e, item.id)}
                  className={`block transition ${
                    isActive
                      ? "-ml-[13px] border-l-2 border-[#5227FF] pl-[11px] font-medium text-white"
                      : "text-[#9E95B0] hover:text-white"
                  }`}
                >
                  {item.label}
                </a>
              </li>
            );
          })}
        </ul>

        <div className="mt-8 rounded-xl border border-[#271E37] bg-[#0D0716] p-3.5">
          <div className="text-[12px] font-semibold text-white">Need this in Cursor / Claude?</div>
          <p className="mt-1 text-[11.5px] leading-relaxed text-[#9E95B0]">
            Copy full TSX source, install command, and props table in one click.
          </p>
          <button
            type="button"
            onClick={() => copyText(detail.copyForAiMarkdown, setCopiedAiRail)}
            className="mt-3 inline-flex w-full items-center justify-center gap-1.5 rounded-lg bg-[#5227FF] px-3 py-1.5 text-[11.5px] font-semibold text-white transition hover:bg-[#623BFF]"
          >
            {copiedAiRail ? <Check className="h-3.5 w-3.5" /> : <Bot className="h-3.5 w-3.5" />}
            {copiedAiRail ? "Copied!" : "Copy for AI"}
          </button>
        </div>
      </aside>
    </div>
  );
}
