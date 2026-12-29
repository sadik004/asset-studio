import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { RbDocsClient } from "@/components/reactbits/rb-docs-client";
import { RbSidebar } from "@/components/reactbits/rb-sidebar";
import {
  RB_CATEGORY_META,
  getReactBitDetail,
  getReactBitsVault,
} from "@/lib/reactbits-vault";

export const dynamic = "force-dynamic";

interface PageProps {
  params: Promise<{ category: string; slug: string }>;
}

export async function generateMetadata({ params }: PageProps): Promise<Metadata> {
  const { category, slug } = await params;
  let decCat = category;
  let decSlug = slug;
  try {
    decCat = decodeURIComponent(category);
    decSlug = decodeURIComponent(slug);
  } catch {
    return { title: "Not Found — React Bits" };
  }
  const detail = getReactBitDetail(decCat, decSlug);
  if (!detail) return { title: "Not Found — React Bits" };
  return {
    title: `${detail.title} — ${RB_CATEGORY_META[detail.category].label} | React Bits`,
    description: detail.description,
  };
}

export default async function ReactBitDocPage({ params }: PageProps) {
  const { category, slug } = await params;
  let decCat = category;
  let decSlug = slug;
  try {
    decCat = decodeURIComponent(category);
    decSlug = decodeURIComponent(slug);
  } catch {
    notFound();
  }

  const detail = getReactBitDetail(decCat, decSlug);
  if (!detail) {
    notFound();
  }

  const vault = getReactBitsVault();

  return (
    <div className="mx-auto flex min-h-[calc(100vh-4rem)] max-w-[1440px] flex-col lg:flex-row">
      <RbSidebar
        byCategory={vault.byCategory}
        activeCategory={detail.category}
        activeSlug={detail.slug}
      />
      <RbDocsClient detail={detail} />
    </div>
  );
}
