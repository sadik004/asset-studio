import fs from "fs";
import path from "path";
import ts from "typescript";
import {
  RB_BLOCK_CATEGORIES,
  RB_BLOCK_CATEGORY_META,
  type RbBlockCategory,
  type RbBlockItem,
  type RbBlockView,
} from "@/lib/reactbits-blocks-types";

export {
  RB_BLOCK_CATEGORIES,
  RB_BLOCK_CATEGORY_META,
  type RbBlockCategory,
  type RbBlockItem,
  type RbBlockView,
};

interface BlocksCache {
  mtimeMs: number;
  items: RbBlockView[];
  bySlug: Map<string, RbBlockView>;
  counts: Record<RbBlockCategory, number>;
}

declare global {
  // eslint-disable-next-line no-var
  var __rbBlocksCache: BlocksCache | undefined;
}

const DEFAULT_BLOCKS_PATH = "E:\\Asset\\reactbits_offline_vault\\blocks\\reactbits_blocks.json";

function resolveBlocksJsonPath(): string {
  const candidates = [
    process.env.REACTBITS_BLOCKS_JSON_PATH,
    DEFAULT_BLOCKS_PATH,
    path.join(process.cwd(), "..", "reactbits_offline_vault", "blocks", "reactbits_blocks.json"),
    path.join(process.cwd(), "reactbits_offline_vault", "blocks", "reactbits_blocks.json"),
  ].filter((p): p is string => Boolean(p && p.trim()));

  for (const candidate of candidates) {
    try {
      if (fs.existsSync(candidate)) {
        return candidate;
      }
    } catch {
      // keep probing
    }
  }
  return candidates[0] || DEFAULT_BLOCKS_PATH;
}

function normalizeCategory(raw: string): RbBlockCategory {
  const c = (raw || "").trim().toLowerCase() as RbBlockCategory;
  return RB_BLOCK_CATEGORIES.includes(c) ? c : "hero";
}

export function transpileTsxToJsx(tsxSource: string): string {
  try {
    const out = ts.transpileModule(tsxSource, {
      compilerOptions: {
        target: ts.ScriptTarget.ESNext,
        module: ts.ModuleKind.ESNext,
        jsx: ts.JsxEmit.Preserve,
        removeComments: false,
      },
      reportDiagnostics: false,
    });
    return out.outputText.trim();
  } catch {
    return tsxSource;
  }
}

function loadBlocksCache(): BlocksCache {
  const filePath = resolveBlocksJsonPath();
  let mtimeMs = 0;
  try {
    const stat = fs.statSync(filePath);
    mtimeMs = stat.mtimeMs;
  } catch {
    // file missing; return empty cache without throwing
    return {
      mtimeMs: 0,
      items: [],
      bySlug: new Map(),
      counts: {
        hero: 0,
        features: 0,
        pricing: 0,
        testimonials: 0,
        cta: 0,
        navigation: 0,
        dashboard: 0,
        footer: 0,
      },
    };
  }

  if (globalThis.__rbBlocksCache && globalThis.__rbBlocksCache.mtimeMs === mtimeMs) {
    return globalThis.__rbBlocksCache;
  }

  let parsed: unknown = [];
  try {
    const raw = fs.readFileSync(filePath, "utf-8");
    parsed = JSON.parse(raw);
  } catch {
    parsed = [];
  }

  const rawList = Array.isArray(parsed) ? parsed : [];
  const items: RbBlockView[] = [];
  const bySlug = new Map<string, RbBlockView>();
  const counts: Record<RbBlockCategory, number> = {
    hero: 0,
    features: 0,
    pricing: 0,
    testimonials: 0,
    cta: 0,
    navigation: 0,
    dashboard: 0,
    footer: 0,
  };

  for (const entry of rawList) {
    if (!entry || typeof entry !== "object") continue;
    const obj = entry as Record<string, unknown>;
    const slug = String(obj.slug || "").trim();
    const code = String(obj.code || "");
    if (!slug || !code) continue;

    const category = normalizeCategory(String(obj.category || "hero"));
    const title = String(obj.title || slug).trim();
    const id = String(obj.id || `rb-block-${slug}`).trim();
    const description = String(obj.description || "").trim();
    const tags = Array.isArray(obj.tags)
      ? obj.tags.map((t) => String(t).trim()).filter(Boolean)
      : [];

    const view: RbBlockView = {
      id,
      slug,
      title,
      category,
      description,
      tags,
      code,
      jsCode: transpileTsxToJsx(code),
      lineCount: code.split(/\r?\n/).length,
      previewUrl: `/api/reactbits/blocks/preview/${encodeURIComponent(slug)}`,
      registryUrl: `/api/reactbits/blocks/registry/${encodeURIComponent(slug)}`,
    };

    items.push(view);
    bySlug.set(slug, view);
    counts[category] += 1;
  }

  const cache: BlocksCache = { mtimeMs, items, bySlug, counts };
  globalThis.__rbBlocksCache = cache;
  return cache;
}

export function getAllBlocks(): RbBlockView[] {
  return loadBlocksCache().items;
}

export function getBlockBySlug(slug: string): RbBlockView | null {
  if (!slug) return null;
  return loadBlocksCache().bySlug.get(slug.trim()) ?? null;
}

export function getBlockCategoryCounts(): Record<RbBlockCategory, number> {
  return loadBlocksCache().counts;
}
