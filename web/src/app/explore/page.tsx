import { ExploreClient } from "@/components/explore-client";
import { SiteFooter } from "@/components/site-footer";
import { SiteHeader } from "@/components/site-header";
import { getLiveManifest } from "@/lib/live-manifest";
import { queryVerifiedComponents } from "@/lib/verified-store";


export const dynamic = "force-dynamic";


export default async function ExplorePage({
  searchParams,
}: {
  searchParams: Promise<{ category?: string; cat?: string; preview?: string; tab?: string }>;
}) {
  const params = await searchParams;
  const initialCategory = params.cat || params.category || "";
  const initialPreviewOnly = params.preview !== "0";
  const initialReactBits = params.tab === "reactbits";
  const manifest = getLiveManifest();
  const initial = queryVerifiedComponents({
    cat: initialCategory,
    previewOnly: initialPreviewOnly,
    page: 1,
    limit: 36,
    sort: "best",
  });


  return (
    <div className="min-h-screen bg-[var(--bg)] text-[var(--text)]">
      <SiteHeader />
      <ExploreClient
        initialItems={initial.items}
        initialTotal={initial.total}
        initialTotalVerified={initial.total_verified}
        initialHasMore={initial.has_more}
        verifiedCategories={initial.categories}
        manifest={manifest}
        initialCategory={initialCategory}
        initialPreviewOnly={initialPreviewOnly}
        initialReactBits={initialReactBits}
      />
      <SiteFooter />
    </div>
  );
}