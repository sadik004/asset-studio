import fs from "fs";
import { NextRequest } from "next/server";

export const dynamic = "force-dynamic";

const REACTBITS_JSONL =
  process.env.REACTBITS_JSONL_PATH || "E:\\Asset\\picked_components\\by_site\\reactbits.jsonl";
const THUMBS_DIR = process.env.ASSET_THUMBS_DIR || "E:\\Asset\\web\\public\\thumbs";

export interface ReactBitFile {
  path: string;
  content: string;
  type?: string;
}

export interface ReactBitItem {
  id: string;
  name: string;
  title: string;
  category: string;
  description: string;
  source_url: string;
  docs_url: string;
  dependencies: string[];
  line_count: number;
  files: ReactBitFile[];
}

interface CacheState {
  mtimeMs: number;
  items: ReactBitItem[];
  byId: Map<string, ReactBitItem>;
  categories: Record<string, number>;
}

let cache: CacheState | null = null;

function loadReactBits(): CacheState {
  if (!fs.existsSync(REACTBITS_JSONL)) {
    return { mtimeMs: 0, items: [], byId: new Map(), categories: {} };
  }
  const stat = fs.statSync(REACTBITS_JSONL);
  if (cache && cache.mtimeMs === stat.mtimeMs) {
    return cache;
  }
  const raw = fs.readFileSync(REACTBITS_JSONL, "utf-8");
  const items: ReactBitItem[] = [];
  const byId = new Map<string, ReactBitItem>();
  const categories: Record<string, number> = {};

  for (const line of raw.split(/\r?\n/)) {
    if (!line.trim()) continue;
    try {
      const d = JSON.parse(line);
      const id = String(d.id || "").trim();
      if (!id || byId.has(id)) continue;
      const cat = String(d.category || "components").trim().toLowerCase();
      const item: ReactBitItem = {
        id,
        name: String(d.name || id),
        title: String(d.title || d.name || id),
        category: cat,
        description: String(d.description || ""),
        source_url: String(d.source_url || ""),
        docs_url: String(d.docs_url || ""),
        dependencies: Array.isArray(d.dependencies) ? d.dependencies.map(String) : [],
        line_count: Number(d.line_count) || 0,
        files: Array.isArray(d.files)
          ? d.files.map((f: { path?: string; content?: string; type?: string }) => ({
              path: String(f.path || "index.tsx"),
              content: String(f.content || ""),
              type: f.type ? String(f.type) : undefined,
            }))
          : [],
      };
      items.push(item);
      byId.set(id, item);
      categories[cat] = (categories[cat] || 0) + 1;
    } catch {
      // skip malformed line
    }
  }

  items.sort((a, b) => a.title.localeCompare(b.title));
  cache = { mtimeMs: stat.mtimeMs, items, byId, categories };
  return cache;
}

export async function GET(req: NextRequest) {
  try {
    const store = loadReactBits();
    const sp = req.nextUrl.searchParams;
    const id = (sp.get("id") || "").trim();

    if (id) {
      const found = store.byId.get(id);
      if (!found) {
        return Response.json({ error: "Not found" }, { status: 404 });
      }
      return Response.json(found, { headers: { "Cache-Control": "no-store" } });
    }

    const cat = (sp.get("cat") || "").trim().toLowerCase();
    const q = (sp.get("q") || "").trim().toLowerCase();

    let list = store.items;
    if (cat && cat !== "all") {
      list = list.filter((x) => x.category === cat);
    }
    if (q) {
      list = list.filter(
        (x) =>
          x.title.toLowerCase().includes(q) ||
          x.name.toLowerCase().includes(q) ||
          x.description.toLowerCase().includes(q) ||
          x.category.toLowerCase().includes(q) ||
          x.dependencies.some((dep) => dep.toLowerCase().includes(q))
      );
    }

    const summaryItems = list.map((x) => {
      const thumbFile = `${THUMBS_DIR}\\${x.id}.png`;
      const hasThumb = fs.existsSync(thumbFile) && fs.statSync(thumbFile).size >= 4500;
      return {
        id: x.id,
        name: x.name,
        title: x.title,
        category: x.category,
        description: x.description,
        source_url: x.source_url,
        docs_url: x.docs_url,
        dependencies: x.dependencies,
        line_count: x.line_count,
        file_count: x.files.length,
        thumbnail_url: hasThumb ? `/api/thumb/${encodeURIComponent(x.id)}` : "",
        preview_url: `/api/preview/${encodeURIComponent(x.id)}`,
      };
    });

    return Response.json(
      {
        total: summaryItems.length,
        total_all: store.items.length,
        categories: store.categories,
        items: summaryItems,
      },
      { headers: { "Cache-Control": "no-store" } }
    );
  } catch {
    return Response.json({ error: "Failed to load React Bits" }, { status: 500 });
  }
}
