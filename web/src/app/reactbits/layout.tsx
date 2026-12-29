import type { Metadata } from "next";
import { Figtree } from "next/font/google";
import type { ReactNode } from "react";
import { RbNavbar } from "@/components/reactbits/rb-navbar";
import { getReactBitsVault } from "@/lib/reactbits-vault";
import "./reactbits.css";

const figtree = Figtree({
  subsets: ["latin"],
  variable: "--font-figtree",
  weight: ["400", "500", "600", "700", "800"],
});

export const metadata: Metadata = {
  title: "React Bits — Animated React Components For Creative Developers",
  description:
    "237 open-source animated React components, text animations, micro-interactions, and WebGL backgrounds running 100% locally inside Asset Studio.",
};

export default function ReactBitsLayout({ children }: { children: ReactNode }) {
  const vault = getReactBitsVault();

  return (
    <div className={`rb-theme ${figtree.variable} min-h-screen bg-[#060010] text-white`}>
      <RbNavbar items={vault.items} total={vault.total} />
      {children}
    </div>
  );
}
