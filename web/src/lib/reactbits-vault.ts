import fs from "fs";
import ts from "typescript";
import {
  RB_CATEGORY_META,
  RB_CATEGORY_ORDER,
  type PropControlKind,
  type RbCategorySlug,
  type RbComponentDetail,
  type RbComponentSummary,
  type RbFile,
  type RbPropDef,
} from "./reactbits-types";

export {
  RB_CATEGORY_META,
  RB_CATEGORY_ORDER,
  type PropControlKind,
  type RbCategorySlug,
  type RbComponentDetail,
  type RbComponentSummary,
  type RbFile,
  type RbPropDef,
};

const REACTBITS_JSONL =
  process.env.REACTBITS_JSONL_PATH || "E:\\Asset\\picked_components\\by_site\\reactbits.jsonl";
const THUMBS_DIR = process.env.ASSET_THUMBS_DIR || "E:\\Asset\\web\\public\\thumbs";

interface VaultCache {
  mtimeMs: number;
  items: RbComponentSummary[];
  rawByKey: Map<string, { summary: RbComponentSummary; files: RbFile[] }>;
  detailCache: Map<string, RbComponentDetail>;
  byCategory: Record<RbCategorySlug, RbComponentSummary[]>;
  counts: Record<RbCategorySlug, number>;
}

declare global {
  // eslint-disable-next-line no-var
  var __rbVaultCache: VaultCache | undefined;
}

function toKebab(input: string): string {
  return input
    .replace(/([a-z0-9])([A-Z])/g, "$1-$2")
    .replace(/[^a-zA-Z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .toLowerCase();
}

function extractSlug(docsUrl: string, title: string, id: string): string {
  if (docsUrl) {
    try {
      const u = new URL(docsUrl);
      const parts = u.pathname.split("/").filter(Boolean);
      const last = parts[parts.length - 1];
      if (last) return toKebab(last);
    } catch {
      // fallback
    }
  }
  return toKebab(title || id);
}

function normalizeCategory(raw: string): RbCategorySlug {
  const c = (raw || "").trim().toLowerCase();
  if (c === "text-animations" || c === "animations" || c === "components" || c === "micro" || c === "backgrounds") {
    return c;
  }
  return "components";
}

function extractJsDoc(node: ts.Node, sf: ts.SourceFile): string {
  const fullText = sf.getFullText();
  const ranges = ts.getLeadingCommentRanges(fullText, node.getFullStart());
  if (!ranges || ranges.length === 0) return "";
  const last = ranges[ranges.length - 1];
  const raw = fullText.slice(last.pos, last.end);
  return raw
    .replace(/^\/\*\*?/, "")
    .replace(/\*\/$/, "")
    .replace(/^\s*\*\s?/gm, "")
    .replace(/^\/\/\s?/gm, "")
    .replace(/\s+/g, " ")
    .trim();
}

function inferControl(
  name: string,
  typeStr: string,
  defaultVal: string
): {
  controlKind: PropControlKind;
  options?: string[];
  min?: number;
  max?: number;
  step?: number;
} {
  const lowerName = name.toLowerCase();
  const cleanType = typeStr.replace(/\s+/g, " ").trim();

  if (
    lowerName === "classname" ||
    lowerName === "style" ||
    lowerName === "children" ||
    lowerName === "ref" ||
    lowerName.startsWith("on") ||
    cleanType.includes("=>") ||
    cleanType.includes("ReactNode") ||
    cleanType.includes("ReactElement") ||
    cleanType.includes("CSSProperties") ||
    cleanType.includes("RefObject") ||
    cleanType.includes("Record<") ||
    cleanType.includes("[]") ||
    cleanType.startsWith("{")
  ) {
    return { controlKind: "readonly" };
  }

  if (cleanType === "boolean" || defaultVal === "true" || defaultVal === "false") {
    return { controlKind: "toggle" };
  }

  // String literal union e.g. 'words' | 'letters'
  const unionParts = cleanType
    .split("|")
    .map((p) => p.trim())
    .filter((p) => p !== "undefined" && p !== "null");
  if (
    unionParts.length >= 2 &&
    unionParts.every((p) => /^['"][^'"]+['"]$/.test(p))
  ) {
    return {
      controlKind: "select",
      options: unionParts.map((p) => p.slice(1, -1)),
    };
  }

  if (
    cleanType === "string" &&
    (/(color|bg|background|tint|stroke|fill|glow|accent|highlight|border)/i.test(name) ||
      /^['"]#[0-9a-fA-F]{3,8}['"]$/.test(defaultVal) ||
      /^#[0-9a-fA-F]{3,8}$/.test(defaultVal))
  ) {
    return { controlKind: "color" };
  }

  if (cleanType === "number") {
    const num = Number(defaultVal);
    if (/(opacity|alpha|threshold|ratio|strength|intensity|friction|damping)/i.test(name)) {
      return { controlKind: "slider", min: 0, max: 1, step: 0.05 };
    }
    if (/(duration|delay|speed|stagger|interval)/i.test(name)) {
      const maxVal = Number.isFinite(num) && num > 10 ? Math.max(num * 3, 500) : 5;
      const stepVal = maxVal > 10 ? 10 : 0.05;
      return { controlKind: "slider", min: 0, max: maxVal, step: stepVal };
    }
    if (/(angle|deg|rotate|tilt)/i.test(name)) {
      return { controlKind: "slider", min: 0, max: 360, step: 1 };
    }
    if (Number.isFinite(num)) {
      const maxVal = num <= 1 && num > 0 ? 2 : Math.max(Math.round(num * 3), 100);
      const stepVal = maxVal <= 5 ? 0.1 : 1;
      return { controlKind: "slider", min: 0, max: maxVal, step: stepVal };
    }
    return { controlKind: "slider", min: 0, max: 100, step: 1 };
  }

  if (cleanType === "string") {
    return { controlKind: "text" };
  }

  return { controlKind: "readonly" };
}

function parsePropsFromTsx(code: string, fallbackTitle: string): {
  props: RbPropDef[];
  exportName: string;
} {
  const sf = ts.createSourceFile("Component.tsx", code, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
  const defaults = new Map<string, string>();
  const typeAliases = new Map<string, string>();
  let exportName = fallbackTitle.replace(/[^a-zA-Z0-9]/g, "") || "Component";

  // Pass 1: collect exported union type aliases + default export name + destructured defaults
  function walk(node: ts.Node) {
    if (ts.isTypeAliasDeclaration(node)) {
      const tName = node.name.text;
      if (!tName.endsWith("Props")) {
        typeAliases.set(tName, node.type.getText(sf));
      }
    }

    if (ts.isExportAssignment(node) && ts.isIdentifier(node.expression)) {
      exportName = node.expression.text;
    }

    if (ts.isFunctionDeclaration(node) && node.name) {
      const mods = ts.canHaveModifiers(node) ? ts.getModifiers(node) : undefined;
      if (mods?.some((m) => m.kind === ts.SyntaxKind.DefaultKeyword)) {
        exportName = node.name.text;
      }
    }

    // Extract destructured defaults in component parameters: ({ text = 'Hello', delay = 200 }: Props)
    if (ts.isParameter(node) && ts.isObjectBindingPattern(node.name)) {
      for (const el of node.name.elements) {
        if (ts.isIdentifier(el.name) && el.initializer) {
          const propKey = el.propertyName && ts.isIdentifier(el.propertyName)
            ? el.propertyName.text
            : el.name.text;
          const rawInit = el.initializer.getText(sf).trim();
          if (rawInit.length <= 48) {
            defaults.set(propKey, rawInit);
          }
        }
      }
    }

    ts.forEachChild(node, walk);
  }
  walk(sf);

  // Pass 2: find primary *Props interface or type literal
  const props: RbPropDef[] = [];
  const seen = new Set<string>();

  function collectMembers(members: ts.NodeArray<ts.TypeElement>) {
    for (const m of members) {
      if (!ts.isPropertySignature(m) || !m.name) continue;
      const propName = ts.isIdentifier(m.name)
        ? m.name.text
        : ts.isStringLiteral(m.name)
        ? m.name.text
        : m.name.getText(sf);
      if (!propName || seen.has(propName)) continue;
      seen.add(propName);

      let rawType = m.type ? m.type.getText(sf).trim() : "unknown";
      // Resolve simple local type alias (e.g. BlurTextEffect -> 'blur' | 'zoom' | ...)
      if (typeAliases.has(rawType)) {
        rawType = typeAliases.get(rawType)!;
      }
      const required = !m.questionToken;
      const defaultValue = defaults.get(propName) ?? "—";
      const description = extractJsDoc(m, sf) || inferDescription(propName);
      const ctrl = inferControl(propName, rawType, defaultValue === "—" ? "" : defaultValue);

      props.push({
        name: propName,
        type: rawType,
        required,
        defaultValue,
        description,
        ...ctrl,
      });
    }
  }

  for (const stmt of sf.statements) {
    if (ts.isInterfaceDeclaration(stmt) && /Props$/i.test(stmt.name.text)) {
      collectMembers(stmt.members);
      break;
    }
    if (
      ts.isTypeAliasDeclaration(stmt) &&
      /Props$/i.test(stmt.name.text) &&
      ts.isTypeLiteralNode(stmt.type)
    ) {
      collectMembers(stmt.type.members);
      break;
    }
  }

  return { props, exportName };
}

function inferDescription(name: string): string {
  const words = name
    .replace(/([a-z0-9])([A-Z])/g, "$1 $2")
    .replace(/[_-]+/g, " ")
    .toLowerCase();
  return `Configures the ${words} behavior of the component.`;
}

function transpileTsxToJsx(code: string): string {
  try {
    const out = ts.transpileModule(code, {
      compilerOptions: {
        target: ts.ScriptTarget.ESNext,
        module: ts.ModuleKind.ESNext,
        jsx: ts.JsxEmit.Preserve,
        removeComments: false,
      },
    });
    return out.outputText.trim();
  } catch {
    return code;
  }
}

function buildUsageSnippet(exportName: string, props: RbPropDef[]): string {
  const editable = props
    .filter((p) => p.controlKind !== "readonly" && p.defaultValue !== "—")
    .slice(0, 5);
  if (editable.length === 0) {
    return `import ${exportName} from '@/components/${exportName}';\n\nexport default function Demo() {\n  return <${exportName} />;\n}`;
  }
  const attrLines = editable.map((p) => {
    const val = p.defaultValue;
    if (/^['"].*['"]$/.test(val)) {
      return `  ${p.name}=${val}`;
    }
    return `  ${p.name}={${val}}`;
  });
  return `import ${exportName} from '@/components/${exportName}';\n\nexport default function Demo() {\n  return (\n    <${exportName}\n${attrLines.join("\n")}\n    />\n  );\n}`;
}

function buildCopyForAi(
  summary: RbComponentSummary,
  exportName: string,
  props: RbPropDef[],
  usageSnippet: string,
  files: RbFile[]
): string {
  const depsCmd = summary.dependencies.length
    ? `npm install ${summary.dependencies.map((d) => d.split("@")[0] || d).join(" ")}`
    : "# No external runtime dependencies required";
  const cliCmd = `npx shadcn@latest add ${summary.source_url}`;
  const propsRows = props
    .map((p) => `| \`${p.name}\` | \`${p.type.replace(/\|/g, "\\|")}\` | \`${p.defaultValue}\` | ${p.description} |`)
    .join("\n");
  const filesBlock = files
    .map((f) => `### File: \`${f.path}\`\n\`\`\`tsx\n${f.content}\n\`\`\``)
    .join("\n\n");

  return [
    `# ${summary.title} (${summary.category})`,
    summary.description,
    "",
    "## Installation",
    "```bash",
    cliCmd,
    depsCmd,
    "```",
    "",
    "## Usage",
    "```tsx",
    usageSnippet,
    "```",
    props.length
      ? `\n## Props (${exportName})\n| Prop | Type | Default | Description |\n| --- | --- | --- | --- |\n${propsRows}`
      : "",
    "",
    "## Source Code",
    filesBlock,
  ]
    .filter(Boolean)
    .join("\n");
}

function loadVault(): VaultCache {
  if (!fs.existsSync(REACTBITS_JSONL)) {
    const emptyByCat: Record<RbCategorySlug, RbComponentSummary[]> = {
      "text-animations": [],
      animations: [],
      components: [],
      micro: [],
      backgrounds: [],
    };
    return {
      mtimeMs: 0,
      items: [],
      rawByKey: new Map(),
      detailCache: new Map(),
      byCategory: emptyByCat,
      counts: { "text-animations": 0, animations: 0, components: 0, micro: 0, backgrounds: 0 },
    };
  }

  const stat = fs.statSync(REACTBITS_JSONL);
  if (globalThis.__rbVaultCache && globalThis.__rbVaultCache.mtimeMs === stat.mtimeMs) {
    return globalThis.__rbVaultCache;
  }

  const raw = fs.readFileSync(REACTBITS_JSONL, "utf-8");
  const items: RbComponentSummary[] = [];
  const rawByKey = new Map<string, { summary: RbComponentSummary; files: RbFile[] }>();
  const byCategory: Record<RbCategorySlug, RbComponentSummary[]> = {
    "text-animations": [],
    animations: [],
    components: [],
    micro: [],
    backgrounds: [],
  };

  for (const line of raw.split(/\r?\n/)) {
    if (!line.trim()) continue;
    try {
      const d = JSON.parse(line);
      const id = String(d.id || "").trim();
      if (!id) continue;
      const category = normalizeCategory(String(d.category || "components"));
      const title = String(d.title || d.name || id);
      const slug = extractSlug(String(d.docs_url || ""), title, id);
      const key = `${category}/${slug}`;
      if (rawByKey.has(key)) continue;

      const thumbFile = `${THUMBS_DIR}\\${id}.png`;
      const hasThumb = fs.existsSync(thumbFile) && fs.statSync(thumbFile).size >= 4500;

      const files: RbFile[] = Array.isArray(d.files)
        ? d.files.map((f: { path?: string; content?: string; type?: string }) => ({
            path: String(f.path || "index.tsx"),
            content: String(f.content || ""),
            type: f.type ? String(f.type) : undefined,
          }))
        : [];

      const summary: RbComponentSummary = {
        id,
        slug,
        name: String(d.name || id),
        title,
        category,
        description: String(d.description || ""),
        source_url: String(d.source_url || ""),
        docs_url: String(d.docs_url || ""),
        dependencies: Array.isArray(d.dependencies) ? d.dependencies.map(String) : [],
        line_count: Number(d.line_count) || 0,
        file_count: files.length,
        thumbnail_url: hasThumb ? `/api/thumb/${encodeURIComponent(id)}` : "",
        preview_url: `/api/preview/${encodeURIComponent(id)}?theme=dark`,
      };

      items.push(summary);
      rawByKey.set(key, { summary, files });
      byCategory[category].push(summary);
    } catch {
      // skip malformed line
    }
  }

  for (const cat of RB_CATEGORY_ORDER) {
    byCategory[cat].sort((a, b) => a.title.localeCompare(b.title));
  }
  const orderedItems = RB_CATEGORY_ORDER.flatMap((cat) => byCategory[cat]);
  const counts: Record<RbCategorySlug, number> = {
    "text-animations": byCategory["text-animations"].length,
    animations: byCategory.animations.length,
    components: byCategory.components.length,
    micro: byCategory.micro.length,
    backgrounds: byCategory.backgrounds.length,
  };

  const cache: VaultCache = {
    mtimeMs: stat.mtimeMs,
    items: orderedItems,
    rawByKey,
    detailCache: new Map(),
    byCategory,
    counts,
  };
  globalThis.__rbVaultCache = cache;
  return cache;
}

export function getReactBitsVault() {
  const v = loadVault();
  return {
    items: v.items,
    byCategory: v.byCategory,
    counts: v.counts,
    total: v.items.length,
  };
}

export function getReactBitDetail(category: string, slug: string): RbComponentDetail | null {
  const v = loadVault();
  const key = `${category.toLowerCase()}/${slug.toLowerCase()}`;
  const cached = v.detailCache.get(key);
  if (cached) return cached;

  const entry = v.rawByKey.get(key);
  if (!entry) return null;

  const { summary, files } = entry;
  const primaryFile = files.find((f) => /\.(tsx|ts|jsx|js)$/i.test(f.path)) || files[0];
  const { props, exportName } = primaryFile
    ? parsePropsFromTsx(primaryFile.content, summary.title)
    : { props: [], exportName: summary.title.replace(/[^a-zA-Z0-9]/g, "") };

  const enrichedFiles: RbFile[] = files.map((f) => ({
    ...f,
    jsContent: /\.(tsx|ts)$/i.test(f.path) ? transpileTsxToJsx(f.content) : f.content,
  }));

  const usageSnippet = buildUsageSnippet(exportName, props);
  const copyForAiMarkdown = buildCopyForAi(summary, exportName, props, usageSnippet, files);

  const idx = v.items.findIndex((it) => it.category === summary.category && it.slug === summary.slug);
  const prevItem = idx > 0 ? v.items[idx - 1] : null;
  const nextItem = idx >= 0 && idx < v.items.length - 1 ? v.items[idx + 1] : null;

  const detail: RbComponentDetail = {
    ...summary,
    files: enrichedFiles,
    props,
    exportName,
    usageSnippet,
    copyForAiMarkdown,
    prev: prevItem ? { slug: prevItem.slug, category: prevItem.category, title: prevItem.title } : null,
    next: nextItem ? { slug: nextItem.slug, category: nextItem.category, title: nextItem.title } : null,
  };

  v.detailCache.set(key, detail);
  return detail;
}
