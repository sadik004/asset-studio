# Repository Verification Playbook for Antigravity (Executor)

**Source Manifest:** E:\Asset\discovery\repos_allowed_20k.csv (2-way synced to My Drive/Asset/discovery/)  
**Execution Stack:** Cortexa + behavioral_playwright (bp)  
**Target Output Folder:** E:\Asset\verified\ (2-way synced to My Drive/Asset/verified/)

---

## Discovery Baseline Stats

- **Total unique repositories discovered:** 35,909
- **Permissive-license allowed repositories:** 20,287 (MIT: 17,222 | Apache-2.0: 2,586 | BSD-3-Clause: 328 | ISC: 89 | other allowed permissive licenses: remainder)
- **Clean React candidates:** 11,627
- **Known noise advisory:** The magic_aceternity bucket (8,421 React candidates) contains elevated false positives caused by an ungrouped OR search query. Do not process this bucket ahead of high-precision buckets.

---

## 1. Goal & Phased Priority Order

Verify every candidate repository from E:\Asset\discovery\repos_allowed_20k.csv against real repository contents (license text, package manifest, source tree, and 3D asset references) so only genuinely permissive, runnable, high-signal UI/motion/3D React repositories advance to asset harvesting.

Execute in three strict phases so the highest-value repositories are verified first:

1. **Phase A — High-Precision Buckets & High-Star Repos First**
   - Process these 17 high-precision buckets before anything else, sorted descending by GitHub star count within each bucket:
     - UI & Component Systems: shadcn, shadcn_components, shadcn_registry, shadcn_blocks, component_library, tailwind_ui, radix_ui, tailwind_dashboard
     - Motion & Animation: framer_motion, gsap, motion_ui
     - 3D, WebGL & Shaders: 3d_three, 3d_shader, 3d_r3f, 3d_spline, 3d_portfolio, 3d_particles
   - Within Phase A, prioritize repositories with 500+ stars first, then 100–499 stars, then remaining repositories in these 17 buckets.
2. **Phase B — Remaining Clean React Candidates**
   - Process all remaining repositories from the 11,627 clean React candidate pool outside Phase A and outside magic_aceternity, sorted descending by star count.
3. **Phase C — Filtered Sweep of magic_aceternity (8,421 React)**
   - Process magic_aceternity last, sorted descending by star count.
   - Apply stricter pre-verification relevance checks on repository name, description, topics, and root file list before downloading full archives to avoid wasting bandwidth on unrelated matches.

---

## 2. Acquisition Split (Fast Tarball Streaming vs. Cortexa/bp Fallback)

Use a two-tier acquisition strategy to maximize throughput while staying resilient to rate limits and non-standard repository layouts:

1. **Primary Path — Direct Archive Streaming (codeload.github.com)**
   - Stream repository tarballs directly from codeload.github.com using the repository default branch (falling back from main to master if the default branch is missing from metadata).
   - Inspect only the required files in memory or in a short-lived scratch directory under E:\tmp\: root LICENSE/COPYING files, package.json, lockfile presence, tailwind/postcss/next/vite config files, component directories, shader files, and 3D asset paths.
   - Discard the unpacked scratch tree immediately after extracting verification signals so disk usage stays bounded.
2. **Secondary Path — Cortexa & behavioral_playwright (bp) Fallback**
   - Invoke Cortexa/bp only when direct tarball streaming fails due to:
     - Missing or renamed default branch that requires reading the live GitHub repository header.
     - Ambiguous license status where GitHub displays a detected license banner or submodule license reference not present at the root.
     - Live demo / registry URL verification (such as shadcn registry endpoints or Spline scene links) when static manifest inspection is inconclusive.
   - Run bp with human-paced delays, clean session state, and zero parallel browser flooding. Never use bp as the bulk downloader for thousands of repositories.

---

## 3. Storage & Google Drive Lock Safety

Google Drive Desktop continuously watches and locks files inside E:\Asset\. Database lock contention or partial writes inside synced folders will corrupt state or stall sync.

1. **Working Database Location:** Store the SQLite WAL checkpoint and state database strictly at E:\tmp\repo_verify.db (along with its -wal and -shm sidecar files). Never create, move, or open any SQLite database, temporary tarball, or scratch extraction folder inside E:\Asset\.
2. **Scratch Space:** Keep all downloaded tarballs, extracted inspection trees, and retry queues under E:\tmp\verify_scratch\ and purge each repository's temporary files immediately after recording its verdict in E:\tmp\repo_verify.db.
3. **Atomic Export to Synced Folder:** Write final outputs first to E:\tmp\export_staging\, verify completeness and non-zero file sizes, and then copy or atomically replace the final files into E:\Asset\verified\ at batch checkpoints (every 500 verified repos and at phase completion).
4. **Resumability:** Record every attempted repository (full name, commit SHA or branch inspected, timestamp, HTTP status, verdict, and rejection reason) in E:\tmp\repo_verify.db so interrupted runs resume cleanly without re-fetching already verified repositories.

---

## 4. Hard Verification Gates (Fail-Closed)

Every repository must pass all hard gates below. Any ambiguity or missing evidence defaults to REJECT or QUARANTINE—never PASS.

1. **Gate 1 — Fail-Closed Actual LICENSE File Check**
   - Do not trust GitHub API metadata alone. Locate and read the actual LICENSE, LICENSE.md, LICENSE.txt, or COPYING file in the repository root (or referenced workspace root for monorepos).
   - Confirm the license text matches an allowed permissive license (MIT, Apache-2.0, BSD-3-Clause, BSD-2-Clause, ISC, Unlicense, CC0-1.0, or 0BSD).
   - Fail-closed rejections:
     - Missing license file -> REJECT (missing_license_file)
     - GPL, LGPL, AGPL, SSPL, BSL, Elastic, PolyForm, CC-BY-NC, or custom non-commercial/source-available clauses -> REJECT (non_permissive_license)
     - Dual-licensed or conflicting headers (for example, MIT in package.json but proprietary/commercial terms in LICENSE or README) -> REJECT (license_conflict)
     - Commercial "Pro" gate where core components are stripped or paywalled -> REJECT (commercial_gated)
2. **Gate 2 — Stack & Capability Detection**
   - Inspect package.json (and workspace packages for monorepos), config files, and source extensions to tag verified stack capabilities accurately:
     - **shadcn:** presence of components.json, shadcn CLI references, or class-variance-authority + clsx + tailwind-merge component patterns.
     - **Tailwind:** tailwindcss dependency plus tailwind.config or Tailwind v4 CSS import.
     - **Radix:** @radix-ui/* packages or radix-ui unified package.
     - **Motion:** framer-motion, motion/react, or gsap dependencies.
     - **R3F / Three:** @react-three/fiber, @react-three/drei, @react-three/postprocessing, or three.
     - **GLSL:** presence of .glsl, .vert, .frag, or inline shaderMaterial / ShaderMaterial usage.
     - **Spline:** @splinetool/react-spline, @splinetool/runtime, or .splinecode references.
3. **Gate 3 — Noise, Non-React, Awesome-List & Template Rejection**
   - Reject repositories that do not contain reusable React UI, motion, or 3D code:
     - **Non-React:** Pure Vue, Svelte, Angular, Flutter, Swift, Python, or static HTML/CSS-only repos without React/Next/Remix/Vite-React -> REJECT (non_react).
     - **Awesome / Curated Lists & Docs-Only:** Repos that are primarily README link lists, markdown notes, tutorials without runnable source, or resource directories -> REJECT (awesome_or_docs_only).
     - **Empty Boilerplates & Unmodified Starters:** Stock create-next-app, vite-react-ts, or bare templates with no custom UI components, animations, or 3D scenes -> REJECT (boilerplate_template).
     - **Archived / Broken / Empty Repos:** Repos with zero source files or empty default branches -> REJECT (empty_or_unusable).
     - **magic_aceternity Noise Filter:** Reject repositories from magic_aceternity that lack any confirmed UI component library, motion, Tailwind, shadcn, or 3D signal.
4. **Gate 4 — Missing 3D & External Asset Flagging**
   - For any repository tagged with Three, R3F, GLSL, or Spline, scan source files for references to .glb, .gltf, .hdr, .exr, .ktx2, .mp4, or .splinecode assets.
   - Cross-check referenced local asset paths against files actually present in the repository archive.
   - If referenced .glb or .hdr files are missing from the repo, stored only as Git LFS pointers, or hosted on dead/external third-party CDNs, do not silently mark the repo clean—set an explicit missing_assets flag (for example: missing_glb, missing_hdr, lfs_pointer_only, external_asset_dependency) and record the missing filenames so downstream harvesting knows before attempting headless renders.

---

## 5. Required Outputs in E:\Asset\verified\

Export three synchronized artifacts into E:\Asset\verified\ (staged from E:\tmp\export_staging\):

1. **E:\Asset\verified\verified_repos.csv**
   - Flat, spreadsheet-ready master table of all evaluated repositories with one row per repository.
   - Required columns: full_name, bucket, phase, stars, default_branch, verified_status (PASS, REJECT, QUARANTINE), license_declared, license_verified, license_file_path, is_react, stack_tags, has_shadcn, has_tailwind, has_radix, has_motion, has_gsap, has_r3f, has_three, has_glsl, has_spline, missing_assets_flag, missing_asset_details, rejection_reason, acquisition_method (codeload or cortexa_bp), verified_at_utc.
2. **E:\Asset\verified\verified_repos.jsonl**
   - Line-delimited structured record for every evaluated repository containing the full verification telemetry: detected packages, workspace paths, matched component/shader counts, exact license snippet summary, missing .glb/.hdr paths, fallback notes, and error codes if any.
3. **E:\Asset\verified\verify_summary.json**
   - Rollup report containing: run timestamp, phase completion status, total input rows processed, counts by status (PASS / REJECT / QUARANTINE), breakdown by bucket, breakdown by verified license, breakdown by stack tag, count of 3D repos with missing .glb/.hdr assets, acquisition split counts (codeload vs. Cortexa/bp), rate-limit/retry counts, and any stopped/skipped items requiring human review.

---

## 6. Acceptance Criteria, Rate-Limit Backoff & 2-Strike Stop Rule

### Acceptance Criteria
- 100% of Phase A high-precision buckets processed and checkpointed before Phase B begins.
- Zero SQLite files or temporary extraction artifacts ever created inside E:\Asset\.
- Every PASS row has a verified on-disk permissive LICENSE file path and confirmed React + target stack tags.
- Zero unexplained license conflicts or unflagged missing .glb/.hdr references in PASS 3D repositories.
- Row counts across verified_repos.csv, verified_repos.jsonl, and verify_summary.json match exactly.

### Rate-Limit Backoff Policy
- On HTTP 429, HTTP 403 secondary rate limit, or GitHub abuse-detection responses:
  - Honor the Retry-After header when present; otherwise apply exponential backoff starting at 30 seconds, then 60 seconds, then 120 seconds, then 300 seconds with jitter.
  - Reduce concurrency by half immediately after any rate-limit event and keep concurrency capped until 100 consecutive clean requests succeed.
  - Never hammer codeload.github.com or GitHub web pages in a tight retry loop.

### 2-Strike Stop Rule
- If the same systemic failure occurs **twice consecutively** across different repositories (for example: two consecutive network/DNS blackouts, two consecutive Google Drive file-lock write failures, two consecutive Cortexa/bp session blocks/CAPTCHAs, or two consecutive schema/parser crashes):
  1. **STOP** the current batch immediately.
  2. Flush current state cleanly to E:\tmp\repo_verify.db and export the latest valid checkpoint to E:\Asset\verified\.
  3. Log the exact failure cause, affected phase, and last processed repository in verify_summary.json.
  4. Do not improvise workarounds or bypasses—hand off immediately for audit.

---

## 7. Audit Handoff Back to Gemini

Once Phase A completes (and again upon full run completion or any 2-strike halt):

1. Confirm all three files (verified_repos.csv, verified_repos.jsonl, verify_summary.json) are written to E:\Asset\verified\ and fully synced to **My Drive/Asset/verified/** with no pending Google Drive sync icons or partial temp files.
2. Verify that E:\tmp\repo_verify.db remains strictly outside E:\Asset\.
3. Report back to Gemini with:
   - The completed phase(s) and total repositories verified.
   - High-level PASS / REJECT / QUARANTINE counts from verify_summary.json.
   - Confirmation that My Drive/Asset/verified/ is synced and ready for Gemini to audit before proceeding to Step 2 (asset extraction and rendering).
