"use client";

import {
  Check,
  Code2,
  Copy,
  Eye,
  Loader2,
  Play,
  Search,
  Sparkles,
  Terminal,
  X,
} from "lucide-react";
import { useEffect, useState } from "react";

export interface ReactBitSummary {
  id: string;
  name: string;
  title: string;
  category: string;
  description: string;
  source_url: string;
  docs_url: string;
  dependencies: string[];
  line_count: number;
  file_count: number;
  thumbnail_url?: string;
  preview_url?: string;
}

interface ReactBitDetail extends ReactBitSummary {
  files: Array<{ path: string; content: string; type?: string }>;
}

const CAT_LABELS: Record<string, string> = {
  all: "All React Bits",
  backgrounds: "Backgrounds",
  micro: "Micro Interactions",
  components: "Components",
  animations: "Animations",
  "text-animations": "Text Animations",
};

interface Props {
  activeSubCat: string;
  onSelectSubCat: (cat: string) => void;
}

export function ReactBitsPanel({ activeSubCat, onSelectSubCat }: Props) {
  const [items, setItems] = useState<ReactBitSummary[]>([]);
  const [categories, setCategories] = useState<Record<string, number>>({});
  const [totalAll, setTotalAll] = useState(237);
  const [loading, setLoading] = useState(true);
  const [q, setQ] = useState("");
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [liveCardIds, setLiveCardIds] = useState<Record<string, boolean>>({});

  const [detail, setDetail] = useState<ReactBitDetail | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [modalTab, setModalTab] = useState<"preview" | "code">("preview");
  const [activeFileIdx, setActiveFileIdx] = useState(0);
  const [copiedCode, setCopiedCode] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    const params = new URLSearchParams();
    if (activeSubCat && activeSubCat !== "all") params.set("cat", activeSubCat);
    if (q.trim()) params.set("q", q.trim());

    fetch(`/api/reactbits?${params.toString()}`, { signal: controller.signal })
      .then((r) => r.json())
      .then((data) => {
        if (controller.signal.aborted) return;
        setItems(Array.isArray(data.items) ? data.items : []);
        if (data.categories) setCategories(data.categories);
        if (typeof data.total_all === "number") setTotalAll(data.total_all);
      })
      .catch(() => {})
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });

    return () => controller.abort();
  }, [activeSubCat, q]);

  const openInspector = async (id: string, tab: "preview" | "code" = "preview") => {
    setDetailLoading(true);
    setModalTab(tab);
    setActiveFileIdx(0);
    setCopiedCode(false);
    try {
      const res = await fetch(`/api/reactbits?id=${encodeURIComponent(id)}`);
      if (res.ok) {
        const data: ReactBitDetail = await res.json();
        setDetail({
          ...data,
          preview_url: `/api/preview/${encodeURIComponent(data.id)}`,
        });
      }
    } finally {
      setDetailLoading(false);
    }
  };

  const copyCli = (item: ReactBitSummary) => {
    const cmd = `npx shadcn@latest add ${item.source_url}`;
    navigator.clipboard?.writeText(cmd).catch(() => {});
    setCopiedId(item.id);
    setTimeout(() => setCopiedId((prev) => (prev === item.id ? null : prev)), 1500);
  };

  const copyActiveFileCode = () => {
    const code = detail?.files[activeFileIdx]?.content || "";
    if (!code) return;
    navigator.clipboard?.writeText(code).catch(() => {});
    setCopiedCode(true);
    setTimeout(() => setCopiedCode(false), 1500);
  };

  const catList = ["all", "backgrounds", "micro", "components", "animations", "text-animations"];

  return (
    <div>
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <span className="inline-flex items-center gap-1.5 rounded-md border border-slate-900/15 bg-[#f4efe3] px-2.5 py-0.5 font-mono text-[10.5px] font-bold uppercase tracking-wider text-slate-950">
            <Sparkles className="h-3 w-3" /> 100% LOCAL VAULT · {totalAll} React Bits
          </span>
          <h1 className="font-heading mt-2 text-3xl font-extrabold tracking-tight text-slate-950 sm:text-4xl">
            {CAT_LABELS[activeSubCat] || "React Bits"}
          </h1>
          <p className="mt-1 text-[13.5px] text-slate-600">
            Showing <strong className="font-mono text-slate-950">{items.length}</strong> of{" "}
            <strong className="font-mono text-slate-950">{totalAll}</strong> locally saved React
            Bits — 100% offline live preview &amp; full TSX source right here.
          </p>
        </div>
      </div>

      {/* Search & Category Pills */}
      <div className="sticky top-[4.5rem] z-30 mt-6 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-900/15 bg-white/95 p-3 backdrop-blur-md studio-shadow-sm">
        <div className="relative min-w-[220px] max-w-md flex-1">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <input
            type="search"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Search React Bits (e.g. BlurText, Aurora, Dock, gsap, three)..."
            className="h-9 w-full rounded-lg border border-slate-900/10 bg-slate-50 pl-9 pr-8 text-[13px] font-medium text-slate-950 placeholder:text-slate-400 outline-none focus:border-slate-900 focus:bg-white"
          />
          {q && (
            <button
              type="button"
              onClick={() => setQ("")}
              className="absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-900"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          {catList.map((c) => {
            const cnt = c === "all" ? totalAll : categories[c] || 0;
            const active = activeSubCat === c;
            return (
              <button
                key={c}
                type="button"
                onClick={() => onSelectSubCat(c)}
                className={`rounded-lg border px-2.5 py-1 text-[11.5px] font-bold transition ${
                  active
                    ? "border-slate-900 bg-slate-950 text-[#d7b261]"
                    : "border-slate-900/10 bg-slate-50 text-slate-600 hover:border-slate-900/25 hover:text-slate-950"
                }`}
              >
                {CAT_LABELS[c]} <span className="font-mono opacity-75">{cnt}</span>
              </button>
            );
          })}
        </div>
      </div>

      {/* Cards Grid */}
      {loading ? (
        <div className="mt-16 flex items-center justify-center gap-2 text-slate-500">
          <Loader2 className="h-5 w-5 animate-spin" /> Loading React Bits...
        </div>
      ) : items.length === 0 ? (
        <div className="mt-16 rounded-2xl border border-dashed border-slate-300 bg-white p-10 text-center text-slate-500">
          No React Bits components matched &ldquo;{q}&rdquo;.
        </div>
      ) : (
        <div className="mt-6 grid grid-cols-1 gap-5 sm:grid-cols-2 xl:grid-cols-3">
          {items.map((item) => {
            const isLive = Boolean(liveCardIds[item.id]);
            const previewUrl = item.preview_url || `/api/preview/${encodeURIComponent(item.id)}`;
            return (
              <article
                key={item.id}
                className="flex flex-col overflow-hidden rounded-2xl border border-slate-900/12 bg-white transition hover:border-slate-900/35 studio-shadow-sm"
              >
                {/* Visual Stage (Local Thumbnail or Live Interactive Iframe) */}
                <div className="relative aspect-[16/10] w-full overflow-hidden border-b border-slate-900/10 bg-[#0b1020]">
                  {isLive ? (
                    <iframe
                      src={previewUrl}
                      title={item.title}
                      className="h-full w-full border-0 bg-white"
                      loading="lazy"
                    />
                  ) : item.thumbnail_url ? (
                    <img
                      src={item.thumbnail_url}
                      alt={item.title}
                      loading="lazy"
                      className="h-full w-full object-cover object-top"
                    />
                  ) : (
                    <div className="flex h-full w-full flex-col items-center justify-center gap-2 bg-gradient-to-br from-slate-900 via-slate-800 to-slate-950 px-4 text-center">
                      <Sparkles className="h-6 w-6 text-[#d7b261]" />
                      <span className="font-heading text-sm font-bold text-white">{item.title}</span>
                      <button
                        type="button"
                        onClick={() => setLiveCardIds((p) => ({ ...p, [item.id]: true }))}
                        className="inline-flex items-center gap-1.5 rounded-lg bg-[#d7b261] px-3 py-1 text-[11.5px] font-bold text-slate-950 hover:bg-[#e5c47a]"
                      >
                        <Play className="h-3 w-3" /> Run Local Live Preview
                      </button>
                    </div>
                  )}

                  {/* Quick Live Toggle */}
                  <button
                    type="button"
                    onClick={() =>
                      setLiveCardIds((p) => ({ ...p, [item.id]: !p[item.id] }))
                    }
                    className="absolute right-2.5 top-2.5 inline-flex items-center gap-1 rounded-md border border-white/20 bg-slate-950/80 px-2 py-1 font-mono text-[10px] font-bold text-white backdrop-blur-sm hover:bg-slate-900"
                  >
                    {isLive ? (
                      <>
                        <X className="h-3 w-3 text-[#d7b261]" /> Stop Live
                      </>
                    ) : (
                      <>
                        <Play className="h-3 w-3 text-[#d7b261]" /> Live
                      </>
                    )}
                  </button>
                </div>

                {/* Card Body */}
                <div className="flex flex-1 flex-col justify-between p-4">
                  <div>
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <h3 className="font-heading text-[15.5px] font-extrabold text-slate-950">
                          {item.title}
                        </h3>
                        <span className="mt-0.5 inline-block rounded bg-[#f4efe3] px-1.5 py-0.5 font-mono text-[10px] font-bold uppercase text-slate-700">
                          {item.category}
                        </span>
                      </div>
                      <span className="font-mono text-[10.5px] text-slate-400">
                        {item.line_count} LOC
                      </span>
                    </div>

                    {item.description && (
                      <p className="mt-2 line-clamp-2 text-[12.5px] leading-relaxed text-slate-600">
                        {item.description}
                      </p>
                    )}

                    {item.dependencies.length > 0 && (
                      <div className="mt-2.5 flex flex-wrap gap-1">
                        {item.dependencies.slice(0, 4).map((dep) => (
                          <span
                            key={dep}
                            className="rounded-md border border-slate-200 bg-slate-50 px-1.5 py-0.5 font-mono text-[10px] text-slate-600"
                          >
                            {dep.split("@")[0] || dep}
                          </span>
                        ))}
                      </div>
                    )}
                  </div>

                  <div className="mt-4 flex items-center gap-2 border-t border-slate-100 pt-3">
                    <button
                      type="button"
                      onClick={() => openInspector(item.id, "preview")}
                      className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-lg bg-slate-950 px-3 py-1.5 text-[12px] font-bold text-[#d7b261] transition hover:bg-slate-800"
                    >
                      <Eye className="h-3.5 w-3.5" /> Live Preview
                    </button>
                    <button
                      type="button"
                      onClick={() => openInspector(item.id, "code")}
                      className="inline-flex items-center gap-1 rounded-lg border border-slate-900/15 bg-white px-2.5 py-1.5 text-[11.5px] font-bold text-slate-800 transition hover:bg-[#f4efe3]"
                    >
                      <Code2 className="h-3.5 w-3.5" /> Code
                    </button>
                    <button
                      type="button"
                      onClick={() => copyCli(item)}
                      title="Copy shadcn CLI command"
                      className="inline-flex items-center gap-1 rounded-lg border border-slate-900/15 bg-slate-50 px-2 py-1.5 text-[11.5px] font-bold text-slate-800 transition hover:bg-[#f4efe3]"
                    >
                      {copiedId === item.id ? (
                        <Check className="h-3.5 w-3.5 text-emerald-600" />
                      ) : (
                        <Terminal className="h-3.5 w-3.5" />
                      )}
                    </button>
                  </div>
                </div>
              </article>
            );
          })}
        </div>
      )}

      {/* Full Local Live Preview + Code Inspector Modal */}
      {(detail || detailLoading) && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/70 p-4 backdrop-blur-xs"
          onClick={() => !detailLoading && setDetail(null)}
        >
          <div
            className="flex h-[88vh] w-full max-w-5xl flex-col overflow-hidden rounded-2xl border border-slate-900/20 bg-white shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            {detailLoading || !detail ? (
              <div className="flex h-64 items-center justify-center gap-2 text-slate-500">
                <Loader2 className="h-5 w-5 animate-spin" /> Loading local React Bit...
              </div>
            ) : (
              <>
                <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 px-5 py-3.5">
                  <div>
                    <h2 className="font-heading text-lg font-extrabold text-slate-950">
                      {detail.title}
                    </h2>
                    <p className="text-[12px] text-slate-500">{detail.description}</p>
                  </div>

                  <div className="flex items-center gap-2">
                    <div className="inline-flex rounded-lg border border-slate-200 bg-slate-100 p-0.5">
                      <button
                        type="button"
                        onClick={() => setModalTab("preview")}
                        className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1 text-[12px] font-bold ${
                          modalTab === "preview"
                            ? "bg-slate-950 text-[#d7b261]"
                            : "text-slate-600 hover:text-slate-950"
                        }`}
                      >
                        <Eye className="h-3.5 w-3.5" /> Live Preview
                      </button>
                      <button
                        type="button"
                        onClick={() => setModalTab("code")}
                        className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1 text-[12px] font-bold ${
                          modalTab === "code"
                            ? "bg-slate-950 text-[#d7b261]"
                            : "text-slate-600 hover:text-slate-950"
                        }`}
                      >
                        <Code2 className="h-3.5 w-3.5" /> Source Code
                      </button>
                    </div>

                    {modalTab === "code" && (
                      <button
                        type="button"
                        onClick={copyActiveFileCode}
                        className="inline-flex items-center gap-1.5 rounded-lg bg-slate-950 px-3 py-1.5 text-[12px] font-bold text-[#d7b261] hover:bg-slate-800"
                      >
                        {copiedCode ? (
                          <Check className="h-3.5 w-3.5" />
                        ) : (
                          <Copy className="h-3.5 w-3.5" />
                        )}
                        {copiedCode ? "Copied!" : "Copy"}
                      </button>
                    )}

                    <button
                      type="button"
                      onClick={() => setDetail(null)}
                      className="inline-flex h-8 w-8 items-center justify-center rounded-lg border border-slate-200 text-slate-600 hover:bg-slate-100"
                    >
                      <X className="h-4 w-4" />
                    </button>
                  </div>
                </div>

                {modalTab === "preview" ? (
                  <div className="flex-1 bg-[#0b1020]">
                    <iframe
                      src={detail.preview_url || `/api/preview/${encodeURIComponent(detail.id)}`}
                      title={`${detail.title} Live Preview`}
                      className="h-full w-full border-0 bg-white"
                    />
                  </div>
                ) : (
                  <>
                    {detail.files.length > 1 && (
                      <div className="flex gap-1.5 border-b border-slate-200 bg-slate-50 px-5 py-2">
                        {detail.files.map((f, i) => (
                          <button
                            key={f.path}
                            type="button"
                            onClick={() => {
                              setActiveFileIdx(i);
                              setCopiedCode(false);
                            }}
                            className={`rounded-md px-2.5 py-1 font-mono text-[11.5px] font-bold ${
                              activeFileIdx === i
                                ? "bg-slate-950 text-white"
                                : "text-slate-600 hover:bg-slate-200"
                            }`}
                          >
                            {f.path}
                          </button>
                        ))}
                      </div>
                    )}
                    <pre className="flex-1 overflow-auto bg-[#0f172a] p-5 font-mono text-[12px] leading-relaxed text-slate-100">
                      <code>{detail.files[activeFileIdx]?.content || "// Empty file"}</code>
                    </pre>
                  </>
                )}
              </>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
