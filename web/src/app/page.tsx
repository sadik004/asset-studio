import fs from "node:fs";
import path from "node:path";
import { HomeClient, type MarqueeRepo } from "@/components/home-client";
import { SiteFooter } from "@/components/site-footer";
import { SiteHeader } from "@/components/site-header";
import { getAllComponents } from "@/lib/catalog";
import { getLiveManifest, getLiveQaStats } from "@/lib/live-manifest";
import { queryVerifiedComponents } from "@/lib/verified-store";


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
      />
      <SiteFooter />
    </>
  );
}