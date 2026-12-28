import { PricingClient } from "@/components/pricing-client";
import { SiteFooter } from "@/components/site-footer";
import { SiteHeader } from "@/components/site-header";
import { getLiveManifest } from "@/lib/live-manifest";

export const dynamic = "force-dynamic";

export default function PricingPage() {
  const manifest = getLiveManifest();

  return (
    <>
      <SiteHeader />
      <PricingClient verifiedCount={manifest.verified_count} />
      <SiteFooter />
    </>
  );
}
