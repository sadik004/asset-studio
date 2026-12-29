import fs from "node:fs";
import path from "node:path";
import { HomeClient, type MarqueeRepo } from "@/components/home-client";
import { SiteFooter } from "@/components/site-footer";
import { SiteHeader } from "@/components/site-header";
import { getAllComponents } from "@/lib/catalog";
import { getLiveManifest, getLiveQaStats } from "@/lib/live-manifest";
import type { CatalogComponent } from "@/lib/types";
import { loadVerifiedStore, queryVerifiedComponents } from "@/lib/verified-store";


export const dynamic = "force-dynamic";


export default function HomePage() {
  const manifest = getLiveManifest();
  const liveStats = getLiveQaStats();
  const components = getAllComponents();


  const seen = new Map<string, MarqueeRepo>();
  for (const c of components) {
    const existing = seen.get(c.repo);
    if (!existing || c.stars > existing.stars) {
      seen.set(c.repo, { id: c.id, repo: c.repo, stars: c.stars });
    }
  }
  const topRepos = Array.from(seen.values())
    .sort((a, b) => b.stars - a.stars)
    .slice(0, 14);


  // Pull 6 diverse real PRO spotlight items that have real PNG screenshots!
  const proPool = queryVerifiedComponents({ tier: "pro", sort: "stars", previewOnly: true, limit: 60 }).items || [];
  const seenRepos = new Set<string>();
  const featuredPro = [];
  for (const item of proPool) {
    if (!item.thumbnail_url || seenRepos.has(item.repo)) continue;
    seenRepos.add(item.repo);
    featuredPro.push(item);
    if (featuredPro.length >= 6) break;
  }



  // Build a rich, diverse 20-component gallery wall straight from our scraped & verified PNG store
  const verifiedStore = loadVerifiedStore();
  const preferredCats = ["hero", "dashboard", "ai-chat", "pricing", "motion", "card", "modal", "sidebar", "cta", "form", "bento", "3d", "shader"];
  const galleryWall: CatalogComponent[] = [];
  const wallSeenIds = new Set<string>();
  const wallRepoCount = new Map<string, number>();

  for (const cat of preferredCats) {
    const pool = queryVerifiedComponents({ cat, sort: "stars", previewOnly: true, limit: 12 }).items || [];
    let pickedForCat = 0;
    for (const it of pool) {
      if (!it.thumbnail_url || wallSeenIds.has(it.id) || it.dom_nodes < 12) continue;
      const rc = wallRepoCount.get(it.repo) || 0;
      if (rc >= 2) continue;
      wallSeenIds.add(it.id);
      wallRepoCount.set(it.repo, rc + 1);
      galleryWall.push(it);
      pickedForCat++;
      if (pickedForCat >= 2 || galleryWall.length >= 20) break;
    }
    if (galleryWall.length >= 20) break;
  }

  // Optional 9+/10 curated showcase picks (graceful fallback to featuredPro if not yet generated)
  let curatedShowcase = featuredPro;
  try {
    const curatedPath = path.join("E:\\Asset\\verified", "curated_9plus_showcase.json");
    if (fs.existsSync(curatedPath)) {
      const parsed = JSON.parse(fs.readFileSync(curatedPath, "utf-8"));
      const ids = new Set<string>((parsed?.items || []).slice(0, 12).map((x: { id?: string }) => String(x?.id || "")));
      if (ids.size > 0) {
        const matched = components.filter((c) => ids.has(c.id)).slice(0, 6);
        if (matched.length > 0) curatedShowcase = matched;
      }
    }
  } catch {
    // fallback to featuredPro
  }

  return (
    <>
      <SiteHeader />
      <HomeClient
        manifest={manifest}
        liveStats={liveStats}
        topRepos={topRepos}
        featuredPro={featuredPro}
        curatedShowcase={curatedShowcase}
        galleryWall={galleryWall}
        verifiedCategories={verifiedStore.categories}
      />
      <SiteFooter />
    </>
  );
}