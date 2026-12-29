export type RbBlockCategory =
  | "hero"
  | "features"
  | "pricing"
  | "testimonials"
  | "cta"
  | "navigation"
  | "dashboard"
  | "footer";

export const RB_BLOCK_CATEGORIES: RbBlockCategory[] = [
  "hero",
  "features",
  "pricing",
  "testimonials",
  "cta",
  "navigation",
  "dashboard",
  "footer",
];

export const RB_BLOCK_CATEGORY_META: Record<
  RbBlockCategory,
  { label: string; tagline: string; accent: string }
> = {
  hero: {
    label: "Hero",
    tagline: "High-impact obsidian entry sections with aurora motion and live interactive previews.",
    accent: "#5227FF",
  },
  features: {
    label: "Features",
    tagline: "Spotlight bentos, orbital selectors, and animated beam architectures.",
    accent: "#B84DFF",
  },
  pricing: {
    label: "Pricing",
    tagline: "Conversion-tuned tiers, usage sliders, and enterprise comparison matrices.",
    accent: "#7C3AED",
  },
  testimonials: {
    label: "Testimonials",
    tagline: "Continuous marquees, founder spotlight grids, and interactive story switchers.",
    accent: "#EC4899",
  },
  cta: {
    label: "CTA",
    tagline: "Waitlist cards, kinetic border banners, and live telemetry callouts.",
    accent: "#06B6D4",
  },
  navigation: {
    label: "Navigation",
    tagline: "Floating dock navbars, Cmd+K mega headers, and collapsible workspace sidebars.",
    accent: "#8B5CF6",
  },
  dashboard: {
    label: "Dashboard",
    tagline: "Split-screen glass auth, interactive SVG analytics, and live activity hubs.",
    accent: "#A855F7",
  },
  footer: {
    label: "Footer",
    tagline: "Ambient glow footers, searchable FAQ accordions, and architectural wordmarks.",
    accent: "#B497CF",
  },
};

export interface RbBlockItem {
  id: string;
  slug: string;
  title: string;
  category: RbBlockCategory;
  description: string;
  tags: string[];
  code: string;
}

export interface RbBlockView extends RbBlockItem {
  jsCode: string;
  lineCount: number;
  previewUrl: string;
  registryUrl: string;
}
