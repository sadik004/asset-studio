import catalogJson from "@/data/catalog.json";
import manifestJson from "@/data/manifest.json";
import type { CatalogComponent, CatalogManifest } from "./types";

/**
 * Clean data adapter boundary.
 * Phase 1 reads static JSON exported from E:\Asset\components\.
 * Phase 2 can swap these functions directly to FastAPI / Supabase Postgres.
 */
const COMPONENTS = catalogJson as unknown as CatalogComponent[];
const MANIFEST = manifestJson as unknown as CatalogManifest;

export function getManifest(): CatalogManifest {
  return MANIFEST;
}

export function getAllComponents(): CatalogComponent[] {
  return COMPONENTS;
}

export function getComponentById(id: string): CatalogComponent | undefined {
  return COMPONENTS.find((c) => c.id === id);
}

export function getRelatedComponents(target: CatalogComponent, limit = 4): CatalogComponent[] {
  return COMPONENTS.filter((c) => c.id !== target.id && (c.category === target.category || c.repo === target.repo)).slice(0, limit);
}

export function getFeaturedComponents(limit = 6): CatalogComponent[] {
  const seen = new Set<string>();
  const out: CatalogComponent[] = [];
  for (const c of COMPONENTS) {
    if (seen.has(c.category)) continue;
    seen.add(c.category);
    out.push(c);
    if (out.length >= limit) break;
  }
  return out;
}

export function formatCount(n: number): string {
  if (n >= 1000) return `${(n / 1000).toFixed(n >= 10000 ? 0 : 1).replace(/\.0$/, "")}k`;
  return String(n);
}

export function ownerOf(repo: string): string {
  return repo.split("/")[0] || "ui";
}

export function labelOf(slug: string): string {
  return slug
    .split("-")
    .map((w) => (w === "ai" ? "AI" : w === "cta" ? "CTA" : w === "faq" ? "FAQ" : w === "3d" ? "3D" : w.charAt(0).toUpperCase() + w.slice(1)))
    .join(" ");
}
