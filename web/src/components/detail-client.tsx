"use client";

import {
  Check,
  Code2,
  Copy,
  Eye,
  ExternalLink,
  Loader2,
  Monitor,
  Moon,
  RotateCcw,
  RotateCw,
  Smartphone,
  Sun,
  Tablet,
  Terminal,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";
import type { CatalogComponent } from "@/lib/types";

const PREVIEW_READY_TIMEOUT_MS = 12000;
const PREVIEW_PING_INTERVAL_MS = 600;
const PREVIEW_LEGACY_REVEAL_MS = 3500;

const DESKTOP_LOGICAL_WIDTH = 1280;
const DESKTOP_MIN_LOGICAL_HEIGHT = 720;
const DESKTOP_VISUAL_HEIGHT = 560;
const COMPACT_VISUAL_HEIGHT = 540;
const MIN_SCALE_FACTOR = 0.25;

export function DetailClient({ item }: { item: CatalogComponent }) {
  const [tab, setTab] = useState<"preview" | "code">("preview");
  const [viewport, setViewport] = useState<"desktop" | "tablet" | "mobile">("desktop");
  const [canvasTheme, setCanvasTheme] = useState<"light" | "dark">("dark");
  const [stageWidth, setStageWidth] = useState<number>(DESKTOP_LOGICAL_WIDTH);
  const [iframeLoaded, setIframeLoaded] = useState(false);
  const [previewReady, setPreviewReady] = useState(false);
  const [previewErr, setPreviewErr] = useState<string | null>(null);
  const [retryNonce, setRetryNonce] = useState(0);
  const [copiedCli, setCopiedCli] = useState(false);
  const [copiedCode, setCopiedCode] = useState(false);

  const iframeRef = useRef<HTMLIFrameElement>(null);
  const stageContainerRef = useRef<HTMLDivElement>(null);
  const sentVisibleForRef = useRef<string | null>(null);
  const pendingReplayRef = useRef<boolean>(false);
  const previewPhaseRef = useRef<"loading" | "ready" | "failed">("loading");
  const emptyGraceTimerRef = useRef<number | null>(null);

  const previewUrl = `/api/preview/${encodeURIComponent(item.id)}?theme=${canvasTheme}`;
  const previewInstanceKey = `${previewUrl}#${retryNonce}`;
  const showSnapshotFallback = Boolean(previewErr && item.thumbnail_url);

  const isDesktop = viewport === "desktop";
  const scaleFactor = isDesktop
    ? stageWidth > 0
      ? Math.min(1, Math.max(MIN_SCALE_FACTOR, stageWidth / DESKTOP_LOGICAL_WIDTH))
      : 1
    : 1;
  const desktopLogicalHeight = Math.max(
    DESKTOP_MIN_LOGICAL_HEIGHT,
    Math.round(DESKTOP_VISUAL_HEIGHT / scaleFactor),
  );
  const desktopVisualHeight = Math.round(desktopLogicalHeight * scaleFactor);

  // Measure desktop stage width so the iframe renders at true 1280px logical width and scales proportionally
  useEffect(() => {
    if (tab !== "preview" || viewport !== "desktop") return;
    const node = stageContainerRef.current;
    if (!node) return;

    const updateWidth = () => {
      const nextWidth = Math.round(node.getBoundingClientRect().width);
      if (nextWidth > 0) {
        setStageWidth((prev) => (prev === nextWidth ? prev : nextWidth));
      }
    };

    updateWidth();

    if (typeof ResizeObserver === "function") {
      const observer = new ResizeObserver((entries) => {
        const entry = entries[0];
        if (!entry) return;
        const measured = Math.round(entry.contentRect.width);
        if (measured > 0) {
          setStageWidth((prev) => (prev === measured ? prev : measured));
        }
      });
      observer.observe(node);
      return () => observer.disconnect();
    }

    window.addEventListener("resize", updateWidth);
    return () => window.removeEventListener("resize", updateWidth);
  }, [tab, viewport]);

  useEffect(() => {
    previewPhaseRef.current = "loading";
    if (emptyGraceTimerRef.current !== null) {
      window.clearTimeout(emptyGraceTimerRef.current);
      emptyGraceTimerRef.current = null;
    }
    setIframeLoaded(false);
    setPreviewReady(false);
    setPreviewErr(null);
    setRetryNonce(0);
    sentVisibleForRef.current = null;
    pendingReplayRef.current = false;
  }, [item.id]);

  useEffect(() => {
    const clearEmptyGrace = () => {
      if (emptyGraceTimerRef.current !== null) {
        window.clearTimeout(emptyGraceTimerRef.current);
        emptyGraceTimerRef.current = null;
      }
    };
    const onMsg = (ev: MessageEvent) => {
      const data = ev?.data;
      if (!data || typeof data !== "object") return;
      const iframeWin = iframeRef.current?.contentWindow;
      const fromOurIframe = iframeWin
        ? ev.source === iframeWin
        : typeof data.componentId === "string" && data.componentId === item.id;
      if (!fromOurIframe) return;

      if (data.type === "preview-ready" || data.type === "preview-replayed") {
        clearEmptyGrace();
        previewPhaseRef.current = "ready";
        setPreviewReady(true);
        setIframeLoaded(true);
        setPreviewErr(null);
      } else if (
        data.type === "preview-error" ||
        data.type === "asset-preview-error"
      ) {
        // Monotonic phase lock: never clobber an already-live preview with late async errors
        if (previewPhaseRef.current === "ready") return;
        clearEmptyGrace();
        previewPhaseRef.current = "failed";
        setPreviewReady(false);
        setPreviewErr(String(data.message || "Live sandbox could not render this component"));
      } else if (data.type === "preview-empty") {
        // Ignore post-ready empty signals; otherwise allow 4000ms grace with active re-ping
        if (previewPhaseRef.current === "ready") return;
        if (emptyGraceTimerRef.current !== null) return;
        const msgText = String(data.message || "Sandbox rendered empty DOM");
        try {
          iframeRef.current?.contentWindow?.postMessage(
            { type: "preview-ping", componentId: item.id },
            "*",
          );
        } catch {
          // ignore
        }
        emptyGraceTimerRef.current = window.setTimeout(() => {
          emptyGraceTimerRef.current = null;
          if (previewPhaseRef.current === "ready") return;
          previewPhaseRef.current = "failed";
          setPreviewReady(false);
          setPreviewErr((prev) => prev || msgText);
        }, 4000);
      }
    };
    window.addEventListener("message", onMsg);
    return () => {
      clearEmptyGrace();
      window.removeEventListener("message", onMsg);
    };
  }, [item.id]);

  // Active handshake: ping iframe periodically until it confirms ready or errors
  useEffect(() => {
    if (tab !== "preview" || previewReady || previewErr) return;
    const sendPing = () => {
      try {
        iframeRef.current?.contentWindow?.postMessage(
          { type: "preview-ping", componentId: item.id },
          "*",
        );
      } catch {
        // ignore cross-origin transient errors
      }
    };
    if (iframeLoaded) {
      sendPing();
    }
    const interval = window.setInterval(sendPing, PREVIEW_PING_INTERVAL_MS);
    return () => window.clearInterval(interval);
  }, [tab, item.id, canvasTheme, retryNonce, iframeLoaded, previewReady, previewErr]);

  // Notify iframe ONCE when loading overlay hides so entrance animations play visibly,
  // and flush any replay request queued before the iframe became ready.
  useEffect(() => {
    if (tab !== "preview" || !iframeLoaded || !previewReady || previewErr) return;
    const win = iframeRef.current?.contentWindow;
    if (!win) return;
    if (sentVisibleForRef.current !== previewInstanceKey) {
      sentVisibleForRef.current = previewInstanceKey;
      try {
        win.postMessage({ type: "preview-visible", componentId: item.id }, "*");
      } catch {
        // ignore cross-origin transient errors
      }
    }
    if (pendingReplayRef.current) {
      pendingReplayRef.current = false;
      try {
        win.postMessage({ type: "preview-replay", componentId: item.id }, "*");
      } catch {
        // ignore cross-origin transient errors
      }
    }
  }, [tab, item.id, previewInstanceKey, iframeLoaded, previewReady, previewErr]);

  // Graceful reveal if iframe loaded cleanly with zero errors (e.g. legacy viewer without preview-ready)
  useEffect(() => {
    if (tab !== "preview" || !iframeLoaded || previewReady || previewErr) return;
    const revealTimer = window.setTimeout(() => {
      setPreviewReady(true);
    }, PREVIEW_LEGACY_REVEAL_MS);
    return () => window.clearTimeout(revealTimer);
  }, [tab, item.id, canvasTheme, retryNonce, iframeLoaded, previewReady, previewErr]);

  // 12-second hard watchdog: only triggers if iframe never even finished loading or reported error
  useEffect(() => {
    if (tab !== "preview" || previewReady || previewErr) return;
    const timer = window.setTimeout(() => {
      setPreviewErr((prev) => prev || "Live sandbox timed out waiting for render");
    }, PREVIEW_READY_TIMEOUT_MS);
    return () => window.clearTimeout(timer);
  }, [tab, item.id, canvasTheme, retryNonce, previewReady, previewErr]);

  const handleRetryLive = () => {
    previewPhaseRef.current = "loading";
    if (emptyGraceTimerRef.current !== null) {
      window.clearTimeout(emptyGraceTimerRef.current);
      emptyGraceTimerRef.current = null;
    }
    sentVisibleForRef.current = null;
    pendingReplayRef.current = false;
    setPreviewErr(null);
    setPreviewReady(false);
    setIframeLoaded(false);
    setRetryNonce((n) => n + 1);
  };

  const handleReplayMotion = () => {
    const win = iframeRef.current?.contentWindow;
    if (iframeLoaded && !previewErr && win) {
      try {
        win.postMessage({ type: "preview-replay", componentId: item.id }, "*");
        return;
      } catch {
        // Fall through to full iframe reload if postMessage fails
      }
    }
    if (!previewErr && !iframeLoaded) {
      pendingReplayRef.current = true;
      return;
    }
    handleRetryLive();
  };

  const handleToggleCanvasTheme = () => {
    previewPhaseRef.current = "loading";
    if (emptyGraceTimerRef.current !== null) {
      window.clearTimeout(emptyGraceTimerRef.current);
      emptyGraceTimerRef.current = null;
    }
    sentVisibleForRef.current = null;
    pendingReplayRef.current = false;
    setIframeLoaded(false);
    setPreviewReady(false);
    setPreviewErr(null);
    setCanvasTheme((t) => (t === "light" ? "dark" : "light"));
  };

  const widthClass =
    viewport === "mobile" ? "max-w-[390px] w-full" : viewport === "tablet" ? "max-w-[768px] w-full" : "w-full";

  const copyCli = async () => {
    if (!item.cli_install_cmd) return;
    try {
      await navigator.clipboard.writeText(item.cli_install_cmd);
      setCopiedCli(true);
      setTimeout(() => setCopiedCli(false), 1600);
    } catch {
      // clipboard unavailable
    }
  };

  const copyCode = async () => {
    if (!item.code) return;
    try {
      await navigator.clipboard.writeText(item.code);
      setCopiedCode(true);
      setTimeout(() => setCopiedCode(false), 1600);
    } catch {
      // clipboard unavailable
    }
  };

  const canvasBgClass = canvasTheme === "light" ? "bg-white" : "bg-[#090d16]";

  return (
    <div className="space-y-5">
      {/* Tabs + Viewport Switcher + Replay Motion + Copy */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="inline-flex rounded-xl border border-slate-900/15 bg-slate-100 p-1">
          <button
            type="button"
            onClick={() => setTab("preview")}
            className={`inline-flex items-center gap-1.5 rounded-lg px-3.5 py-1.5 text-[12.5px] font-bold transition ${
              tab === "preview"
                ? "bg-slate-950 text-[#d7b261]"
                : "text-slate-600 hover:text-slate-950"
            }`}
          >
            <Eye className="h-3.5 w-3.5" /> Live Preview
          </button>
          <button
            type="button"
            onClick={() => setTab("code")}
            className={`inline-flex items-center gap-1.5 rounded-lg px-3.5 py-1.5 text-[12.5px] font-bold transition ${
              tab === "code"
                ? "bg-slate-950 text-[#d7b261]"
                : "text-slate-600 hover:text-slate-950"
            }`}
          >
            <Code2 className="h-3.5 w-3.5" /> Source Code
          </button>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {tab === "preview" && (
            <>
              <div className="inline-flex items-center rounded-lg border border-slate-900/15 bg-white p-0.5">
                <button
                  type="button"
                  onClick={() => setViewport("desktop")}
                  title="Desktop (1280px logical width)"
                  className={`rounded p-1.5 ${viewport === "desktop" ? "bg-[#f4efe3] text-slate-950" : "text-slate-500"}`}
                >
                  <Monitor className="h-3.5 w-3.5" />
                </button>
                <button
                  type="button"
                  onClick={() => setViewport("tablet")}
                  title="Tablet (768px)"
                  className={`rounded p-1.5 ${viewport === "tablet" ? "bg-[#f4efe3] text-slate-950" : "text-slate-500"}`}
                >
                  <Tablet className="h-3.5 w-3.5" />
                </button>
                <button
                  type="button"
                  onClick={() => setViewport("mobile")}
                  title="Mobile (390px)"
                  className={`rounded p-1.5 ${viewport === "mobile" ? "bg-[#f4efe3] text-slate-950" : "text-slate-500"}`}
                >
                  <Smartphone className="h-3.5 w-3.5" />
                </button>
              </div>

              <button
                type="button"
                onClick={handleReplayMotion}
                title="Replay entrance and loop animations"
                className="inline-flex h-9 items-center gap-1.5 rounded-xl border border-slate-900/15 bg-white px-3 text-[12px] font-bold text-slate-950 transition hover:bg-[#f4efe3]"
              >
                <RotateCcw className="h-3.5 w-3.5" /> Replay Motion
              </button>
            </>
          )}

          <a
            href={previewUrl}
            target="_blank"
            rel="noreferrer"
            className="inline-flex h-9 items-center gap-1.5 rounded-xl border border-slate-900/15 bg-white px-3 text-[12px] font-bold text-slate-950 transition hover:bg-[#edf2f5]"
          >
            <ExternalLink className="h-3.5 w-3.5" /> Fullscreen
          </a>

          <button
            type="button"
            onClick={copyCode}
            disabled={!item.code}
            className="inline-flex h-9 items-center gap-1.5 rounded-xl border border-slate-900/15 bg-white px-3.5 text-[12.5px] font-bold text-slate-950 studio-shadow-sm transition hover:bg-[#f4efe3] disabled:opacity-50"
          >
            {copiedCode ? (
              <Check className="h-3.5 w-3.5 text-emerald-600" />
            ) : (
              <Copy className="h-3.5 w-3.5" />
            )}
            {copiedCode ? "Copied TSX" : "Copy TSX"}
          </button>
        </div>
      </div>

      {/* Real Live Interactive Preview or Verified Snapshot Fallback */}
      {tab === "preview" ? (
        <div className="relative overflow-hidden rounded-2xl border border-slate-200/90 bg-slate-950/95 p-2.5 studio-shadow">
          <div className="mb-2 flex items-center justify-between px-1.5 text-[11px] font-mono text-slate-400">
            <span>
              {viewport.toUpperCase()}
              {isDesktop ? ` · ${DESKTOP_LOGICAL_WIDTH}×${desktopLogicalHeight}` : viewport === "tablet" ? " · 768px" : " · 390px"}
              {" · "}
              {showSnapshotFallback ? "VERIFIED SNAPSHOT" : "LIVE SANDBOX"}
            </span>
            <button
              type="button"
              onClick={handleToggleCanvasTheme}
              className="inline-flex items-center gap-1.5 rounded-md border border-white/15 bg-white/5 px-2 py-0.5 text-[11px] font-medium text-slate-200 transition hover:bg-white/10"
            >
              {canvasTheme === "light" ? (
                <Sun className="h-3 w-3 text-amber-300" />
              ) : (
                <Moon className="h-3 w-3 text-sky-300" />
              )}
              {canvasTheme === "light" ? "Light Canvas" : "Dark Canvas"}
            </button>
          </div>
          <div ref={stageContainerRef} className="flex w-full justify-center">
            <div
              className={`relative overflow-hidden rounded-xl border border-white/10 ${canvasBgClass} ${widthClass}`}
              style={{
                height: isDesktop ? `${desktopVisualHeight}px` : `${COMPACT_VISUAL_HEIGHT}px`,
              }}
            >
              {showSnapshotFallback ? (
                <div className="relative flex h-full w-full items-center justify-center bg-[#090c14] p-4">
                  <img
                    src={item.thumbnail_url}
                    alt={`Static verified snapshot of ${item.name}`}
                    className="max-h-full max-w-full rounded-lg object-contain shadow-lg"
                  />
                  <div className="absolute bottom-3 left-3 right-3 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-amber-400/30 bg-slate-950/90 px-3.5 py-2.5 text-[11.5px] font-mono text-amber-100 backdrop-blur">
                    <span className="truncate">
                      Static Verified Snapshot (Live sandbox needs full Vite deps)
                    </span>
                    <button
                      type="button"
                      onClick={handleRetryLive}
                      className="inline-flex shrink-0 items-center gap-1.5 rounded-md bg-white/15 px-2.5 py-1 font-semibold text-white transition hover:bg-white/25"
                    >
                      <RotateCw className="h-3 w-3" />
                      Retry Live
                    </button>
                  </div>
                </div>
              ) : previewErr ? (
                <div className="flex h-full w-full flex-col items-center justify-center gap-3 bg-slate-950 p-6 text-center font-mono text-[12px] text-slate-300">
                  <div className="max-w-md rounded-xl border border-amber-400/30 bg-amber-950/30 px-4 py-3 text-amber-200">
                    Live sandbox needs full Vite deps: {previewErr}
                  </div>
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={handleRetryLive}
                      className="inline-flex items-center gap-1.5 rounded-lg bg-white/15 px-3 py-1.5 font-semibold text-white transition hover:bg-white/25"
                    >
                      <RotateCw className="h-3.5 w-3.5" />
                      Retry Live
                    </button>
                    <button
                      type="button"
                      onClick={() => setTab("code")}
                      className="inline-flex items-center gap-1.5 rounded-lg bg-[#f4efe3] px-3 py-1.5 font-semibold text-slate-950 transition hover:bg-[#edf2f5]"
                    >
                      <Code2 className="h-3.5 w-3.5" />
                      View Source Code
                    </button>
                  </div>
                </div>
              ) : (
                <>
                  {(!iframeLoaded || !previewReady) && (
                    <div className="pointer-events-none absolute inset-0 z-10 flex flex-col items-center justify-center gap-2 bg-slate-950/90 font-mono text-[12px] text-slate-400">
                      <Loader2 className="h-5 w-5 animate-spin text-sky-400" />
                      <span>Rendering isolated sandbox preview...</span>
                    </div>
                  )}
                  <iframe
                    ref={iframeRef}
                    key={previewInstanceKey}
                    src={previewUrl}
                    title={`Live preview of ${item.name}`}
                    onLoad={() => {
                      setIframeLoaded(true);
                      try {
                        iframeRef.current?.contentWindow?.postMessage(
                          { type: "preview-ping", componentId: item.id },
                          "*",
                        );
                      } catch {
                        // ignore
                      }
                    }}
                    style={
                      isDesktop
                        ? {
                            width: `${DESKTOP_LOGICAL_WIDTH}px`,
                            height: `${desktopLogicalHeight}px`,
                            transform: `scale(${scaleFactor})`,
                            transformOrigin: "top left",
                            position: "absolute",
                            top: 0,
                            left: 0,
                          }
                        : {
                            width: "100%",
                            height: "100%",
                          }
                    }
                    className="border-0 bg-transparent"
                    sandbox="allow-scripts allow-forms"
                  />
                </>
              )}
            </div>
          </div>
        </div>
      ) : (
        <div className="overflow-hidden rounded-2xl border border-slate-900/15 bg-[#141413] studio-shadow-sky">
          <div className="flex items-center justify-between border-b border-white/10 px-4 py-2.5 font-mono text-[11px] text-slate-400">
            <span className="text-[#67c2e8]">{item.file_path}</span>
            <span>{item.line_count} lines</span>
          </div>
          <pre className="max-h-[560px] overflow-auto p-5 font-mono text-[12.5px] leading-relaxed text-slate-200">
            <code>{item.code || "// Source code unavailable for this component."}</code>
          </pre>
        </div>
      )}

      {/* CLI Install Box */}
      {item.cli_install_cmd && (
        <div className="flex items-center justify-between gap-3 rounded-2xl border border-slate-900/15 bg-[#141413] px-4 py-3 text-white studio-shadow-sm">
          <div className="flex min-w-0 items-center gap-2.5">
            <Terminal className="h-4 w-4 shrink-0 text-[#d7b261]" />
            <code className="truncate font-mono text-[12.5px] text-slate-200">
              {item.cli_install_cmd}
            </code>
          </div>
          <button
            type="button"
            onClick={copyCli}
            className="inline-flex h-8 shrink-0 items-center gap-1.5 rounded-lg bg-[#f4efe3] px-3 text-[12px] font-bold text-slate-950 transition hover:bg-[#edf2f5]"
          >
            {copiedCli ? <Check className="h-3.5 w-3.5 text-emerald-600" /> : <Copy className="h-3.5 w-3.5" />}
            {copiedCli ? "Copied" : "Copy CLI"}
          </button>
        </div>
      )}
    </div>
  );
}
