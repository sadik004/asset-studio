import { getLiveManifest, getLiveQaStats } from "@/lib/live-manifest";


export const dynamic = "force-dynamic";


export async function GET() {
  try {
    const manifest = getLiveManifest();
    const live = getLiveQaStats();


    return new Response(
      JSON.stringify({
        total_components: manifest.total_components ?? 0,
        verified_count: manifest.verified_count ?? 0,
        unique_repos: manifest.unique_repos ?? 0,
        cli_install_coverage: manifest.cli_install_coverage ?? 0,
        categories_count: Object.keys(manifest.categories || {}).length,
        total_tested: live?.total_tested ?? manifest.verified_count ?? 0,
        pass_count: live?.pass_count ?? manifest.verified_count ?? 0,
        visual_pass_by_tier: live?.visual_pass_by_tier ?? {},
      }),
      {
        status: 200,
        headers: {
          "Content-Type": "application/json",
          "Cache-Control": "no-store, must-revalidate",
        },
      }
    );
  } catch {
    return new Response(
      JSON.stringify({
        error: "Stats unavailable",
        total_components: 0,
        verified_count: 0,
      }),
      {
        status: 500,
        headers: {
          "Content-Type": "application/json",
          "Cache-Control": "no-store, must-revalidate",
        },
      }
    );
  }
}