export type RbCategorySlug =
  | "text-animations"
  | "animations"
  | "components"
  | "micro"
  | "backgrounds";

export const RB_CATEGORY_ORDER: RbCategorySlug[] = [
  "text-animations",
  "animations",
  "components",
  "micro",
  "backgrounds",
];

export const RB_CATEGORY_META: Record<
  RbCategorySlug,
  { label: string; shortLabel: string; tagline: string; accent: string }
> = {
  "text-animations": {
    label: "Text Animations",
    shortLabel: "Text",
    tagline: "Kinetic typography, blur reveals, scrambles, and split-text motion.",
    accent: "#B84DFF",
  },
  animations: {
    label: "Animations",
    shortLabel: "Animations",
    tagline: "Physics-driven transitions, scroll choreography, and cursor followers.",
    accent: "#5227FF",
  },
  components: {
    label: "Components",
    shortLabel: "Components",
    tagline: "Interactive docks, magnetic cards, carousels, and creative UI blocks.",
    accent: "#7C3AED",
  },
  micro: {
    label: "Micro Interactions",
    shortLabel: "Micro",
    tagline: "Tactile buttons, switches, magnetic badges, and stateful micro-feedback.",
    accent: "#EC4899",
  },
  backgrounds: {
    label: "Backgrounds",
    shortLabel: "Backgrounds",
    tagline: "WebGL shaders, aurora fields, iridescent meshes, and reactive canvases.",
    accent: "#06B6D4",
  },
};

export interface RbFile {
  path: string;
  content: string;
  jsContent?: string;
  type?: string;
}

export type PropControlKind = "slider" | "color" | "toggle" | "select" | "text" | "readonly";

export interface RbPropDef {
  name: string;
  type: string;
  required: boolean;
  defaultValue: string;
  description: string;
  controlKind: PropControlKind;
  options?: string[];
  min?: number;
  max?: number;
  step?: number;
}

export interface RbComponentSummary {
  id: string;
  slug: string;
  name: string;
  title: string;
  category: RbCategorySlug;
  description: string;
  source_url: string;
  docs_url: string;
  dependencies: string[];
  line_count: number;
  file_count: number;
  thumbnail_url: string;
  preview_url: string;
}

export interface RbComponentDetail extends RbComponentSummary {
  files: RbFile[];
  props: RbPropDef[];
  exportName: string;
  usageSnippet: string;
  copyForAiMarkdown: string;
  prev: { slug: string; category: RbCategorySlug; title: string } | null;
  next: { slug: string; category: RbCategorySlug; title: string } | null;
}
