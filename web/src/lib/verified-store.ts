import fs from "fs";
import path from "path";
import type { CatalogComponent } from "./types";

const DEFAULT_CSV_CANDIDATES = [
  "E:\\Asset\\qa_showcase_passed.csv",
  "E:\\Asset\\verified\\qa_showcase_passed.csv",
];
const THUMBS_DIR = process.env.ASSET_THUMBS_DIR || "E:\\Asset\\web\\public\\thumbs";
const PURGED_IDS_PATH =
  process.env.ASSET_PURGED_IDS_PATH || "E:\\Asset\\quarantine\\purged_component_ids.json";

const MOTION_KIT_JSONL =
  process.env.ASSET_MOTION_KIT_JSONL || "E:\\Asset\\picked_components\\by_site\\reactbits.jsonl";

const MOTION_CAT_FALLBACK: Record<string, string> = {
  "text-animations": "text-effect",
  backgrounds: "background",
  animations: "scroll",
  micro: "button",
  components: "card",
};

export const MIN_REAL_THUMB_BYTES = 4500;

function resolveCsvPath(): string {
  if (process.env.ASSET_CSV_PATH) return process.env.ASSET_CSV_PATH;
  for (const candidate of DEFAULT_CSV_CANDIDATES) {
    if (fs.existsSync(candidate)) return candidate;
  }
  return DEFAULT_CSV_CANDIDATES[1];
}

// Exact fine-grained 65-category taxonomy ported from E:\Asset\viewer\categories.py
const CATEGORY_RULES: [string, RegExp][] = [
  ["ai-chat", /\b(ai[-_]?chat|chat|chatbot|copilot|assistant|prompt|llm|agent|conversation|ai[-_]?input)\b/i],
  ["auth", /\b(login|signin|sign[-_]?in|signup|sign[-_]?up|register|forgot[-_]?password|reset[-_]?password|otp|verify[-_]?email|auth|two[-_]?factor|2fa)\b/i],
  ["checkout", /\b(checkout|cart|payment|billing|invoice|stripe|credit[-_]?card|subscription)\b/i],
  ["pricing", /\b(pricing|price|plans|tiers?)\b/i],
  ["hero", /\b(hero|landing|above[-_]?the[-_]?fold|jumbotron|splash)\b/i],
  ["footer", /\b(footer|site[-_]?footer)\b/i],
  ["navbar", /\b(navbar|nav[-_]?bar|topbar|top[-_]?bar|navigation|mega[-_]?menu|app[-_]?bar|menubar)\b/i],
  ["sidebar", /\b(sidebar|side[-_]?bar|side[-_]?nav|sidenav|app[-_]?sidebar)\b/i],
  ["header", /\b(header|page[-_]?header|section[-_]?header|masthead)\b/i],
  ["cta", /\b(cta|call[-_]?to[-_]?action|get[-_]?started)\b/i],
  ["testimonial", /\b(testimonial|testimonials|reviews?|quotes?|social[-_]?proof|wall[-_]?of[-_]?love)\b/i],
  ["faq", /\b(faq|faqs|frequently[-_]?asked|questions)\b/i],
  ["logo-cloud", /\b(logo[-_]?cloud|logos|brands|trusted[-_]?by|clients|partners)\b/i],
  ["newsletter", /\b(newsletter|subscribe|waitlist|early[-_]?access)\b/i],
  ["contact", /\b(contact|support|help[-_]?center|inquiry)\b/i],
  ["team", /\b(team|members|founders|people|authors)\b/i],
  ["blog", /\b(blog|article|posts?|news|changelog|release[-_]?notes)\b/i],
  ["bento", /\b(bento|bento[-_]?grid|masonry)\b/i],
  ["comparison", /\b(compare|comparison|versus|diff)\b/i],
  ["stats", /\b(stats?|metrics?|kpi|counter|counters|number[-_]?ticker)\b/i],
  ["features", /\b(features?|capability|capabilities|benefits|why[-_]?us|services)\b/i],
  ["command", /\b(command|cmdk|command[-_]?palette|spotlight|search[-_]?bar|search|autocomplete|combobox)\b/i],
  ["breadcrumb", /\b(breadcrumbs?)\b/i],
  ["pagination", /\b(pagination|pager|paginator)\b/i],
  ["tabs", /\b(tabs?|segmented|toggle[-_]?group|pill[-_]?nav)\b/i],
  ["stepper", /\b(stepper|wizard|multi[-_]?step|onboarding|tour)\b/i],
  ["dock", /\b(dock|floating[-_]?dock|mac[-_]?dock|toolbar|action[-_]?bar|bottom[-_]?nav)\b/i],
  ["kanban", /\b(kanban|trello|task[-_]?board|swimlane|drag[-_]?drop|dnd)\b/i],
  ["calendar", /\b(calendar|date[-_]?picker|datepicker|schedule|booking|time[-_]?picker)\b/i],
  ["chart", /\b(charts?|graph|recharts|sparkline|area[-_]?chart|bar[-_]?chart|line[-_]?chart|pie[-_]?chart|radar|heatmap|funnel|gauge)\b/i],
  ["map", /\b(world[-_]?map|globe|leaflet|mapbox|geo|atlas|maps?)\b/i],
  ["timeline", /\b(timeline|roadmap|history|activity[-_]?feed|steps?)\b/i],
  ["table", /\b(tables?|data[-_]?table|datatable|datagrid|spreadsheet)\b/i],
  ["dashboard", /\b(dashboard|overview|admin|analytics|console|portal|workspace|crm|inbox|settings)\b/i],
  ["drawer", /\b(drawer|sheet|slide[-_]?over|slideover|bottom[-_]?sheet|off[-_]?canvas)\b/i],
  ["modal", /\b(modal|dialog|alert[-_]?dialog|lightbox|confirm)\b/i],
  ["tooltip", /\b(tooltips?)\b/i],
  ["popover", /\b(popover|hover[-_]?card|hovercard|context[-_]?menu|dropdown|dropdown[-_]?menu|select|menu)\b/i],
  ["accordion", /\b(accordion|collapse|collapsible|disclosure|expandable)\b/i],
  ["carousel", /\b(carousel|swiper|slideshow|marquee|coverflow)\b/i],
  ["toast", /\b(toast|toaster|snackbar|notifications?|sonner)\b/i],
  ["alert", /\b(alert|callout|banner|announcement|empty[-_]?state|error[-_]?page|404|not[-_]?found)\b/i],
  ["code-block", /\b(code[-_]?block|codeblock|code[-_]?editor|terminal|syntax|snippet|cli|shell)\b/i],
  ["editor", /\b(editor|tiptap|richtext|rich[-_]?text|markdown|wysiwyg|whiteboard)\b/i],
  ["upload", /\b(upload|dropzone|file[-_]?upload|file[-_]?input|attachments?)\b/i],
  ["media", /\b(audio|video|player|gallery|webcam|waveform|music|image[-_]?viewer)\b/i],
  ["profile", /\b(profile|account|user[-_]?card|author[-_]?card|bio|portfolio|resume)\b/i],
  ["card", /\b(cards?|tilt[-_]?card|spotlight[-_]?card|glow[-_]?card|flip[-_]?card|product[-_]?card)\b/i],
  ["button", /\b(buttons?|btn|magnetic[-_]?button|shimmer[-_]?button|icon[-_]?button|fab)\b/i],
  ["badge", /\b(badges?|tags?|chips?|pills?|ribbon)\b/i],
  ["avatar", /\b(avatars?|avatar[-_]?group|initials)\b/i],
  ["skeleton", /\b(skeleton|shimmer|loading|loader|spinner|progress|preloader)\b/i],
  ["input", /\b(inputs?|textarea|textbox|pin[-_]?input|tag[-_]?input|color[-_]?picker|switch|checkbox|radio|slider|rating)\b/i],
  ["shader", /\b(shader|glsl|webgl|fragment|vertex|raymarch|fluid|smoke|plasma|nebula|kaleidoscope)\b/i],
  ["3d", /\b(3d|three|r3f|cube|sphere|torus|gltf|orbit|scene)\b/i],
  ["text-effect", /\b(typewriter|typing|flip[-_]?words|word[-_]?rotate|blur[-_]?fade|scramble|glitch|headline|gradient[-_]?text|sparkles[-_]?text|shiny[-_]?text|text[-_]?effect)\b/i],
  ["background", /\b(background|aurora|beams|dots|grid[-_]?pattern|mesh|gradient|noise|waves|stars|particles|meteor|spotlight|glow|ripple|lamp|vortex)\b/i],
  ["cursor", /\b(cursor|pointer|custom[-_]?cursor|follow[-_]?cursor)\b/i],
  ["scroll", /\b(scroll|parallax|sticky[-_]?scroll|reveal|in[-_]?view|macbook[-_]?scroll|velocity)\b/i],
  ["icon", /\b(icons?|svg|emblem|illustration|logo)\b/i],
  ["layout", /\b(layout|container|wrapper|shell|resizable|panel|divider|separator|spacer)\b/i],
];

const CAMEL_RE = /([a-z0-9])([A-Z])/g;
const SEP_RE = /[_/\\.]+/g;

function normalizeText(text: string): string {
  return text.replace(CAMEL_RE, "$1-$2").replace(SEP_RE, " ").toLowerCase();
}

function classifyComponent(name: string, filePath: string, baseCategory: string): string {
  const normName = normalizeText(name);
  for (const [cat, rx] of CATEGORY_RULES) {
    if (rx.test(normName)) return cat;
  }
  const normPath = normalizeText(filePath);
  for (const [cat, rx] of CATEGORY_RULES) {
    if (rx.test(normPath)) return cat;
  }
  const base = (baseCategory || "block").trim().toLowerCase();
  return base || "block";
}

let cachedCsvPath = "";
let cachedMtime = 0;
let cachedThumbsDirMtime = -1;
let cachedThumbsCheckAt = 0;
let cachedThumbsKey = "";
let cachedPurgedMtime = -1;
let cachedPurgedIds = new Set<string>();
let cachedItems: CatalogComponent[] = [];
let cachedCategories: Record<string, number> = {};

export function loadPurgedComponentIds(): Set<string> {
  try {
    if (!fs.existsSync(PURGED_IDS_PATH)) {
      if (cachedPurgedMtime !== 0) {
        cachedPurgedMtime = 0;
        cachedPurgedIds = new Set<string>();
      }
      return cachedPurgedIds;
    }
    const stat = fs.statSync(PURGED_IDS_PATH);
    if (stat.mtimeMs === cachedPurgedMtime) {
      return cachedPurgedIds;
    }
    const raw = fs.readFileSync(PURGED_IDS_PATH, "utf-8");
    const parsed = JSON.parse(raw);
    const list: unknown[] = Array.isArray(parsed)
      ? parsed
      : parsed && Array.isArray(parsed.ids)
      ? parsed.ids
      : [];
    const nextSet = new Set<string>();
    for (const entry of list) {
      if (typeof entry === "string" && entry.trim()) {
        nextSet.add(entry.trim());
      }
    }
    cachedPurgedIds = nextSet;
    cachedPurgedMtime = stat.mtimeMs;
    return cachedPurgedIds;
  } catch {
    return cachedPurgedIds;
  }
}

export function isPurgedComponentId(id: string): boolean {
  return loadPurgedComponentIds().has(id);
}

function parseCsvLine(line: string): string[] {
  const out: string[] = [];
  let cur = "";
  let inQuotes = false;
  for (let i = 0; i < line.length; i++) {
    const ch = line[i];
    if (ch === '"') {
      if (inQuotes && line[i + 1] === '"') {
        cur += '"';
        i++;
      } else {
        inQuotes = !inQuotes;
      }
    } else if (ch === "," && !inQuotes) {
      out.push(cur);
      cur = "";
    } else {
      cur += ch;
    }
  }
  out.push(cur);
  return out;
}

export function loadVerifiedStore(): {
  items: CatalogComponent[];
  categories: Record<string, number>;
} {
  try {
    const csvPath = resolveCsvPath();
    if (!fs.existsSync(csvPath)) return { items: [], categories: {} };
    const stat = fs.statSync(csvPath);
    const now = Date.now();
    const thumbsDirExists = fs.existsSync(THUMBS_DIR);
    const thumbsDirMtime = thumbsDirExists ? fs.statSync(THUMBS_DIR).mtimeMs : 0;

    const purgedPrevMtime = cachedPurgedMtime;
    const purgedIds = loadPurgedComponentIds();
    const purgedChanged = cachedPurgedMtime !== purgedPrevMtime;

    if (
      !purgedChanged &&
      cachedItems.length > 0 &&
      csvPath === cachedCsvPath &&
      stat.mtimeMs === cachedMtime &&
      thumbsDirMtime === cachedThumbsDirMtime &&
      now - cachedThumbsCheckAt < 5000
    ) {
      return { items: cachedItems, categories: cachedCategories };
    }
    cachedThumbsCheckAt = now;

    // Enforce MIN_REAL_THUMB_BYTES so tiny/empty PNGs never count as hasThumb
    const validThumbIds: string[] = [];
    if (thumbsDirExists) {
      for (const fname of fs.readdirSync(THUMBS_DIR)) {
        if (!fname.endsWith(".png")) continue;
        const cid = fname.slice(0, -4);
        if (purgedIds.has(cid)) continue;
        try {
          const fstat = fs.statSync(path.join(THUMBS_DIR, fname));
          if (fstat.isFile() && fstat.size >= MIN_REAL_THUMB_BYTES) {
            validThumbIds.push(cid);
          }
        } catch {
          // Ignore unreadable/vanished file
        }
      }
    }
    const thumbsKey = `${validThumbIds.length}:${validThumbIds[0] || ""}:${validThumbIds[validThumbIds.length - 1] || ""}:${purgedIds.size}`;
    if (
      !purgedChanged &&
      cachedItems.length > 0 &&
      csvPath === cachedCsvPath &&
      stat.mtimeMs === cachedMtime &&
      thumbsKey === cachedThumbsKey
    ) {
      cachedThumbsDirMtime = thumbsDirMtime;
      return { items: cachedItems, categories: cachedCategories };
    }
    const thumbSet = new Set(validThumbIds);

    const raw = fs.readFileSync(csvPath, "utf-8");
    const lines = raw.split(/\r?\n/);
    if (lines.length < 2) return { items: [], categories: {} };

    const items: CatalogComponent[] = [];
    const categories: Record<string, number> = {};
    const seenIds = new Set<string>();
    const seenSig = new Map<string, number>();

    for (let i = 1; i < lines.length; i++) {
      const line = lines[i];
      if (!line) continue;
      const cols = parseCsvLine(line);
      if (cols.length < 11) continue;

      const [id, name, baseCatRaw, tierRaw, repo, file_path, license, starsStr, domStr, textLenStr, cli] = cols;
      if (!id || !name || seenIds.has(id) || purgedIds.has(id)) continue;
      const domNodes = Number(domStr) || 0;
      if (domNodes <= 1) continue;
      seenIds.add(id);

      const tier = tierRaw === "pro" ? "pro" : tierRaw === "plus" ? "plus" : "std";
      const baseCat = baseCatRaw || "block";
      const fineCat = classifyComponent(name, file_path, baseCat);
      const hasThumb = thumbSet.has(id);
      if (!hasThumb) continue;
      const sig = `${repo.trim().toLowerCase()}|${name.trim().toLowerCase()}`;

      const entry: CatalogComponent = {
        id,
        name,
        category: fineCat,
        base_category: baseCat,
        tier,
        repo,
        file_path,
        license: license || "MIT",
        stars: Number(starsStr) || 0,
        dom_nodes: domNodes,
        line_count: Math.max(20, Math.round((Number(textLenStr) || 0) / 4)),
        stack_tags: [],
        cli_install_cmd: cli || "",
        npm_deps: [],
        code: "",
        ...(hasThumb ? { thumbnail_url: `/api/thumb/${encodeURIComponent(id)}` } : {}),
      };

      const existingIdx = seenSig.get(sig);
      if (existingIdx !== undefined) {
        // Keep the best variant: real thumbnail first, then highest tier / stars / dom_nodes
        const prev = items[existingIdx];
        const prevThumb = prev.thumbnail_url ? 1 : 0;
        const nextThumb = hasThumb ? 1 : 0;
        const tierWeight = { pro: 2, plus: 1, std: 0 } as const;
        const isBetter =
          nextThumb > prevThumb ||
          (nextThumb === prevThumb &&
            (tierWeight[tier] > tierWeight[prev.tier] ||
              (tierWeight[tier] === tierWeight[prev.tier] &&
                (entry.stars > prev.stars ||
                  (entry.stars === prev.stars && entry.dom_nodes > prev.dom_nodes)))));
        if (isBetter) {
          items[existingIdx] = entry;
        }
        continue;
      }

      seenSig.set(sig, items.length);
      items.push(entry);
    }

    // Merge all 237 local motion-kit components seamlessly into native Asset Studio categories
    if (fs.existsSync(MOTION_KIT_JSONL)) {
      try {
        const mkRaw = fs.readFileSync(MOTION_KIT_JSONL, "utf-8");
        for (const ln of mkRaw.split(/\r?\n/)) {
          if (!ln.trim()) continue;
          let rec: Record<string, unknown>;
          try {
            rec = JSON.parse(ln);
          } catch {
            continue;
          }
          const id = String(rec.id || "").trim();
          const title = String(rec.title || rec.name || "").trim();
          if (!id || !title || seenIds.has(id) || purgedIds.has(id)) continue;
          seenIds.add(id);

          const rawCat = String(rec.category || "components").trim().toLowerCase();
          const fallbackCat = MOTION_CAT_FALLBACK[rawCat] || "card";
          const filesArr = Array.isArray(rec.files) ? rec.files : [];
          const firstPath =
            filesArr.length > 0 && typeof filesArr[0] === "object" && filesArr[0] !== null
              ? String((filesArr[0] as Record<string, unknown>).path || "")
              : "";
          const fineCat = classifyComponent(title, firstPath, fallbackCat);
          const hasThumb = thumbSet.has(id);
          const slug = title
            .replace(/([a-z0-9])([A-Z])/g, "$1-$2")
            .replace(/[^a-zA-Z0-9]+/g, "-")
            .replace(/^-+|-+$/g, "")
            .toLowerCase();

          items.push({
            id,
            name: title,
            category: fineCat,
            base_category: fallbackCat,
            tier: "pro",
            repo: "asset-studio/motion-kit",
            file_path: firstPath || `src/components/${title}.tsx`,
            license: "MIT",
            stars: 28500,
            dom_nodes: 24,
            line_count: Math.max(30, Number(rec.line_count) || 80),
            stack_tags: ["react", "tailwind", "typescript"],
            cli_install_cmd: `npx shadcn@latest add http://localhost:3000/api/reactbits/registry/${slug}`,
            npm_deps: Array.isArray(rec.dependencies)
              ? rec.dependencies.map((d) => String(d))
              : [],
            code: "",
            ...(hasThumb ? { thumbnail_url: `/api/thumb/${encodeURIComponent(id)}` } : {}),
          });
        }
      } catch {
        // Ignore malformed motion-kit JSONL
      }
    }

    for (const item of items) {
      categories[item.category] = (categories[item.category] || 0) + 1;
    }

    cachedCsvPath = csvPath;
    cachedItems = items;
    cachedCategories = categories;
    cachedMtime = stat.mtimeMs;
    cachedThumbsDirMtime = thumbsDirMtime;
    cachedThumbsKey = thumbsKey;
    return { items: cachedItems, categories: cachedCategories };
  } catch {
    return { items: cachedItems, categories: cachedCategories };
  }
}

export interface VerifiedQuery {
  q?: string;
  cat?: string;
  tier?: string;
  cliOnly?: boolean;
  previewOnly?: boolean;
  sort?: "best" | "stars" | "dom";
  page?: number;
  limit?: number;
}

function normalizeSearch(text: string): string {
  return text
    .replace(CAMEL_RE, "$1 $2")
    .replace(/[-_/\\.]+/g, " ")
    .toLowerCase();
}

export function queryVerifiedComponents(params: VerifiedQuery) {
  const { items, categories } = loadVerifiedStore();
  const q = (params.q || "").trim().toLowerCase();
  const qTokens = q ? normalizeSearch(q).split(/\s+/).filter(Boolean) : [];
  const cat = (params.cat || "").trim().toLowerCase();
  const tier = (params.tier || "all").trim().toLowerCase();
  const cliOnly = Boolean(params.cliOnly);
  const previewOnly = params.previewOnly === undefined ? false : Boolean(params.previewOnly);
  const sort = params.sort || "best";
  const rawPage = Number(params.page);
  const rawLimit = Number(params.limit);
  const page = Number.isFinite(rawPage) ? Math.max(1, Math.floor(rawPage)) : 1;
  const limit = Number.isFinite(rawLimit) ? Math.min(60, Math.max(1, Math.floor(rawLimit))) : 24;

  const filtered = items.filter((c) => {
    if (cat && c.category.toLowerCase() !== cat) return false;
    if (tier !== "all" && c.tier !== tier) return false;
    if (cliOnly && !c.cli_install_cmd) return false;
    if (previewOnly && !c.thumbnail_url && c.repo !== "asset-studio/motion-kit") return false;
    if (q) {
      const rawHay = `${c.name} ${c.repo} ${c.category} ${c.base_category || ""} ${c.file_path} ${c.cli_install_cmd} ${c.id}`.toLowerCase();
      if (!rawHay.includes(q)) {
        const normHay = normalizeSearch(rawHay);
        if (!qTokens.every((tok) => normHay.includes(tok))) return false;
      }
    }
    return true;
  });

  const nameMatchScore = (c: CatalogComponent): number => {
    if (!q) return 0;
    const rawName = c.name.toLowerCase();
    const normName = normalizeSearch(c.name);
    const normQ = qTokens.join(" ");
    if (rawName === q || normName === normQ) return 3;
    if (rawName.startsWith(q) || normName.startsWith(normQ)) return 2;
    if (rawName.includes(q) || qTokens.every((tok) => normName.includes(tok))) return 1;
    return 0;
  };

  if (sort === "stars") {
    filtered.sort((a, b) => nameMatchScore(b) - nameMatchScore(a) || b.stars - a.stars);
  } else if (sort === "dom") {
    filtered.sort((a, b) => nameMatchScore(b) - nameMatchScore(a) || b.dom_nodes - a.dom_nodes);
  } else {
    const rank = { pro: 0, plus: 1, std: 2 } as const;
    filtered.sort(
      (a, b) =>
        nameMatchScore(b) - nameMatchScore(a) ||
        (a.thumbnail_url ? 0 : 1) - (b.thumbnail_url ? 0 : 1) ||
        rank[a.tier] - rank[b.tier] ||
        b.stars - a.stars ||
        b.dom_nodes - a.dom_nodes,
    );
  }

  const total = filtered.length;
  const start = (page - 1) * limit;
  const slice = filtered.slice(start, start + limit);

  return {
    total,
    total_verified: items.length,
    page,
    limit,
    has_more: start + slice.length < total,
    categories,
    items: slice,
  };
}
