import { getLiveManifest } from "@/lib/live-manifest";
import { SiteHeaderClient } from "./site-header-client";

export function SiteHeader() {
  const manifest = getLiveManifest();
  const compactVerified = `${Math.floor(manifest.verified_count / 1000)}k+`;
  return <SiteHeaderClient compactVerified={compactVerified} />;
}
