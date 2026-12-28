import { NextRequest, NextResponse } from "next/server";


export const dynamic = "force-dynamic";


const VIEWER_BASE_URL = (process.env.ASSET_VIEWER_URL || "http://127.0.0.1:8787").replace(/\/+$/, "");


export async function GET(
  req: NextRequest,
  context: { params: Promise<{ id: string }> },
) {
  const { id } = await context.params;
  let decoded: string;
  try {
    decoded = decodeURIComponent(id);
  } catch {
    return NextResponse.json({ error: "Invalid component id" }, { status: 400 });
  }
  if (!decoded || !/^[a-zA-Z0-9_.\-]+$/.test(decoded) || decoded === "." || decoded === "..") {
    return NextResponse.json({ error: "Invalid component id" }, { status: 400 });
  }


  const theme = req.nextUrl.searchParams.get("theme") === "light" ? "light" : "dark";


  try {
    const upstream = await fetch(
      `${VIEWER_BASE_URL}/preview/${encodeURIComponent(decoded)}?theme=${theme}`,
      { cache: "no-store", signal: AbortSignal.timeout(8000) },
    );
    if (!upstream.ok) {
      return new NextResponse("Preview unavailable", { status: upstream.status });
    }
    const html = await upstream.text();
    return new NextResponse(html, {
      status: 200,
      headers: {
        "Content-Type": "text/html; charset=utf-8",
        "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff",
        "X-Viewer-Build": upstream.headers.get("x-viewer-build") || "legacy-unknown",
      },
    });
  } catch {
    return new NextResponse("Preview server unreachable", { status: 502 });
  }
}