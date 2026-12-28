export interface CatalogComponent {
  id: string;
  name: string;
  repo: string;
  license: string;
  stars: number;
  category: string;
  base_category: string;
  tier: "pro" | "plus" | "std";
  dom_nodes: number;
  line_count: number;
  file_path: string;
  stack_tags: string[];
  cli_install_cmd: string;
  npm_deps: string[];
  code: string;
  /** Optional future Cloudflare R2 static WebP/PNG screenshot URL */
  thumbnail_url?: string;
}

export interface CatalogManifest {
  total_components: number;
  unique_repos: number;
  cli_install_coverage: number;
  verified_count: number;
  seed_count: number;
  categories: Record<string, number>;
  verified_categories: Record<string, number>;
  category_groups: [string, string[]][];
  stack_tags: Record<string, number>;
}
