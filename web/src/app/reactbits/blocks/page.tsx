import type { Metadata } from "next";
import { RbNavbar } from "@/components/reactbits/rb-navbar";
import { RbBlocksClient } from "@/components/reactbits/rb-blocks-client";
import {
  getAllBlocks,
  getBlockCategoryCounts,
} from "@/lib/reactbits-blocks-vault";
import { getReactBitsVault } from "@/lib/reactbits-vault";

export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "Blocks — React Bits | Asset Studio",
  description:
    "24 flagship interactive obsidian UI blocks across 8 categories — live sandboxed previews, TS+TW & JS+TW code, and 100% offline shadcn CLI registry.",
};

export default function ReactBitsBlocksPage() {
  const vault = getReactBitsVault();
  const blocks = getAllBlocks();
  const counts = getBlockCategoryCounts();

  return (
    <div className="rb-theme min-h-screen bg-[#060010] text-white">
      <RbNavbar items={vault.items} total={vault.items.length} />
      <RbBlocksClient blocks={blocks} counts={counts} />
    </div>
  );
}
