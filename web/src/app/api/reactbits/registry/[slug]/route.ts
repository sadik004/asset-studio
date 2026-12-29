import { NextRequest } from "next/server";
import { getReactBitDetail, getReactBitsVault } from "@/lib/reactbits-vault";

export const dynamic = "force-dynamic";

export async function GET(
  _req: NextRequest,
  context: { params: Promise<{ slug: string }> }
) {
  const { slug } = await context.params;
  let cleanSlug = slug;
  try {
    cleanSlug = decodeURIComponent(slug).replace(/\.json$/i, "").trim().toLowerCase();
  } catch {
    return Response.json({ error: "Invalid slug" }, { status: 400 });
  }

  const vault = getReactBitsVault();
  const match = vault.items.find(
    (x) =>
      x.slug.toLowerCase() === cleanSlug ||
      x.id.toLowerCase() === cleanSlug ||
      x.name.toLowerCase() === cleanSlug
  );

  if (!match) {
    return Response.json({ error: "Component not found in local vault" }, { status: 404 });
  }

  const detail = getReactBitDetail(match.category, match.slug);
  if (!detail) {
    return Response.json({ error: "Component detail unavailable" }, { status: 404 });
  }

  const registryItem = {
    $schema: "https://ui.shadcn.com/schema/registry-item.json",
    name: detail.slug,
    type: "registry:component",
    title: detail.title,
    description: detail.description,
    dependencies: detail.dependencies,
    devDependencies: [],
    registryDependencies: [],
    files: detail.files.map((f) => ({
      path: `components/reactbits/${f.path.replace(/^\/+/, "")}`,
      content: f.content,
      type: f.type || "registry:component",
    })),
  };

  return Response.json(registryItem, {
    headers: {
      "Cache-Control": "no-store",
      "Content-Type": "application/json; charset=utf-8",
    },
  });
}
