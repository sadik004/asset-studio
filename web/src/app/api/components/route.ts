import { NextRequest } from "next/server";
import { queryVerifiedComponents } from "@/lib/verified-store";


export const dynamic = "force-dynamic";


export async function GET(req: NextRequest) {
  try {
    const sp = req.nextUrl.searchParams;
    const rawSort = sp.get("sort");
    const sort: "best" | "stars" | "dom" =
      rawSort === "stars" || rawSort === "dom" ? rawSort : "best";
    const previewParam = sp.get("preview");
    const previewOnly = previewParam === "0" ? false : true;
    const rawPage = Number(sp.get("page"));
    const rawLimit = Number(sp.get("limit"));
    const page = Number.isFinite(rawPage) && rawPage >= 1 ? Math.floor(rawPage) : 1;
    const limit = Number.isFinite(rawLimit) && rawLimit >= 1 ? Math.min(60, Math.floor(rawLimit)) : 24;


    const res = queryVerifiedComponents({
      q: sp.get("q") || "",
      cat: sp.get("cat") || "",
      tier: sp.get("tier") || "all",
      cliOnly: sp.get("cli") === "1",
      previewOnly,
      sort,
      page,
      limit,
    });


    return new Response(JSON.stringify(res), {
      status: 200,
      headers: {
        "Content-Type": "application/json",
        "Cache-Control": "no-store",
      },
    });
  } catch {
    return new Response(JSON.stringify({ error: "Failed to query components" }), {
      status: 500,
      headers: {
        "Content-Type": "application/json",
        "Cache-Control": "no-store",
      },
    });
  }
}