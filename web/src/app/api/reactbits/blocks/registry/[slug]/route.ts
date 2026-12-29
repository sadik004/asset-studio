import { NextResponse } from "next/server";
import { getBlockBySlug } from "@/lib/reactbits-blocks-vault";

export const dynamic = "force-dynamic";

export async function GET(
  _request: Request,
  context: { params: Promise<{ slug: string }> }
) {
  const { slug } = await context.params;
  const block = getBlockBySlug(slug);

  if (!block) {
    return NextResponse.json(
      { error: `React Bits block not found: ${slug}` },
      { status: 404 }
    );
  }

  const payload = {
    $schema: "https://ui.shadcn.com/schema/registry-item.json",
    name: block.slug,
    type: "registry:block",
    title: block.title,
    description: block.description,
    author: "Asset Studio (React Bits Offline Blocks)",
    categories: [block.category, ...block.tags],
    dependencies: [],
    devDependencies: [],
    registryDependencies: [],
    files: [
      {
        path: `components/reactbits-blocks/${block.slug}.tsx`,
        type: "registry:block",
        target: `components/reactbits-blocks/${block.slug}.tsx`,
        content: block.code,
      },
    ],
  };

  return NextResponse.json(payload, {
    status: 200,
    headers: {
      "Cache-Control": "no-store",
      "Access-Control-Allow-Origin": "*",
    },
  });
}
