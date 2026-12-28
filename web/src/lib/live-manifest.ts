import fs from "fs";
import { getManifest } from "./catalog";
import type { CatalogManifest } from "./types";

const QA_SUMMARY_PATH = "E:\\Asset\\verified\\qa_showcase_summary.json";

export interface LiveStats {
  verified_count: number;
  pass_count: number;
  total_tested: number;
  visual_pass_by_tier: Record<string, number>;
}

export function getLiveQaStats(): LiveStats | null {
  try {
    if (!fs.existsSync(QA_SUMMARY_PATH)) return null;
    const raw = JSON.parse(fs.readFileSync(QA_SUMMARY_PATH, "utf-8"));
    return {
      verified_count: Number(raw.visual_pass_count) || 0,
      pass_count: Number(raw.status_counts?.pass) || 0,
      total_tested: Number(raw.total_tested) || 0,
      visual_pass_by_tier: raw.visual_pass_by_tier || {},
    };
  } catch {
    return null;
  }
}

export function getLiveManifest(): CatalogManifest {
  const base = getManifest();
  const live = getLiveQaStats();
  if (!live || live.verified_count <= 0) return base;
  return {
    ...base,
    verified_count: live.verified_count,
  };
}
