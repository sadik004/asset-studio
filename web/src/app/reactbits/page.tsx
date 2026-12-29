import { RbHomeClient } from "@/components/reactbits/rb-home-client";
import { getReactBitsVault, type RbComponentSummary } from "@/lib/reactbits-vault";

export const dynamic = "force-dynamic";

const PREFERRED_HERO_SLUGS = ["aurora", "iridescence", "silk", "dark-veil", "prism", "beams"];
const PREFERRED_FEATURED_SLUGS = [
  "aurora",
  "blur-text",
  "circular-text",
  "dock",
  "splash-cursor",
  "spotlight-card",
  "tilted-card",
  "magnetic",
  "iridescence",
];

export default function ReactBitsHomePage() {
  const vault = getReactBitsVault();

  // Pick a signature background component for the hero live stage
  const heroBg =
    PREFERRED_HERO_SLUGS.map((slug) =>
      vault.byCategory.backgrounds.find((x) => x.slug === slug)
    ).find(Boolean) ||
    vault.byCategory.backgrounds[0] ||
    null;

  // Pick 6 diverse featured components for the bento showcase
  const featured: RbComponentSummary[] = [];
  const used = new Set<string>();
  for (const slug of PREFERRED_FEATURED_SLUGS) {
    if (featured.length >= 6) break;
    const match = vault.items.find((x) => x.slug === slug && !used.has(x.id));
    if (match) {
      featured.push(match);
      used.add(match.id);
    }
  }
  for (const item of vault.items) {
    if (featured.length >= 6) break;
    if (!used.has(item.id) && item.thumbnail_url) {
      featured.push(item);
      used.add(item.id);
    }
  }

  return (
    <RbHomeClient
      items={vault.items}
      counts={vault.counts}
      heroBg={heroBg}
      featured={featured}
    />
  );
}
