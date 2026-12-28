import fs from "fs";
import path from "path";
import { NextRequest } from "next/server";


export const dynamic = "force-dynamic";


const THUMBS_DIR = path.resolve(
  process.env.ASSET_THUMBS_DIR || path.join(process.cwd(), "public", "thumbs")
);


export async function GET(
  req: NextRequest,
  { params }: { params: Promise<{ id: string }> }
) {
  const { id } = await params;
  let decoded: string;
  try {
    decoded = decodeURIComponent(id);
  } catch {
    return new Response("Invalid id", { status: 400 });
  }
  const safeName = path.basename(decoded).replace(/\.png$/i, "");
  if (
    !safeName ||
    !/^[a-zA-Z0-9_.\-]+$/.test(safeName) ||
    safeName === "." ||
    safeName === ".."
  ) {
    return new Response("Invalid id", { status: 400 });
  }
  const filePath = path.resolve(THUMBS_DIR, `${safeName}.png`);
  if (!filePath.startsWith(THUMBS_DIR + path.sep)) {
    return new Response("Invalid id", { status: 400 });
  }
  try {
    if (!fs.existsSync(filePath)) {
      return new Response("Not found", { status: 404 });
    }
    const stat = fs.statSync(filePath);
    const etag = `"${stat.size}-${Math.floor(stat.mtimeMs)}"`;
    if (req.headers.get("if-none-match") === etag) {
      return new Response(null, { status: 304, headers: { ETag: etag } });
    }
    const buf = fs.readFileSync(filePath);
    return new Response(buf, {
      status: 200,
      headers: {
        "Content-Type": "image/png",
        "Cache-Control": "public, max-age=3600",
        ETag: etag,
        "X-Content-Type-Options": "nosniff",
      },
    });
  } catch {
    return new Response("Not found", { status: 404 });
  }
}