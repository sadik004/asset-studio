import { NextResponse } from "next/server";
import { getBlockBySlug } from "@/lib/reactbits-blocks-vault";

export const dynamic = "force-dynamic";

function escapeHtml(text: string): string {
  return text
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function buildBlockPreviewHtml(title: string, code: string): string {
  const safeCodeJson = JSON.stringify(code).replace(/</g, "\\u003c").replace(/>/g, "\\u003e");
  const safeTitle = escapeHtml(title);

  return `<!DOCTYPE html>
<html lang="en" class="dark">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>${safeTitle} — React Bits Block Preview</title>
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=Figtree:wght@400;500;600;700;800&family=JetBrains+Mono:wght@400;500&display=swap" rel="stylesheet" />
  <script src="https://cdn.tailwindcss.com"></script>
  <script>
    tailwind.config = {
      darkMode: 'class',
      theme: {
        extend: {
          fontFamily: {
            sans: ['Figtree', 'system-ui', 'sans-serif'],
            mono: ['JetBrains Mono', 'monospace'],
          },
        },
      },
    };
  </script>
  <script crossorigin src="https://cdnjs.cloudflare.com/ajax/libs/react/18.3.1/umd/react.production.min.js"></script>
  <script>
    if (!window.React) {
      document.write('<script crossorigin src="https://cdn.jsdelivr.net/npm/react@18.3.1/umd/react.production.min.js"><\\/script>');
    }
  </script>
  <script>
    if (!window.React) {
      document.write('<script crossorigin src="https://unpkg.com/react@18.3.1/umd/react.production.min.js"><\\/script>');
    }
  </script>
  <script crossorigin src="https://cdnjs.cloudflare.com/ajax/libs/react-dom/18.3.1/umd/react-dom.production.min.js"></script>
  <script>
    if (!window.ReactDOM) {
      document.write('<script crossorigin src="https://cdn.jsdelivr.net/npm/react-dom@18.3.1/umd/react-dom.production.min.js"><\\/script>');
    }
  </script>
  <script>
    if (!window.ReactDOM) {
      document.write('<script crossorigin src="https://unpkg.com/react-dom@18.3.1/umd/react-dom.production.min.js"><\\/script>');
    }
  </script>
  <script crossorigin src="https://cdnjs.cloudflare.com/ajax/libs/babel-standalone/7.26.4/babel.min.js"></script>
  <script>
    if (!window.Babel) {
      document.write('<script crossorigin src="https://cdn.jsdelivr.net/npm/@babel/standalone@7.26.4/babel.min.js"><\\/script>');
    }
  </script>
  <script>
    if (!window.Babel) {
      document.write('<script crossorigin src="https://unpkg.com/@babel/standalone@7.26.4/babel.min.js"><\\/script>');
    }
  </script>
  <style>
    html, body {
      margin: 0;
      padding: 0;
      min-height: 100%;
      background-color: #060010;
      color: #ffffff;
      font-family: 'Figtree', system-ui, -apple-system, sans-serif;
      overflow-x: hidden;
    }
    * { box-sizing: border-box; }
    ::-webkit-scrollbar { width: 6px; height: 6px; }
    ::-webkit-scrollbar-track { background: transparent; }
    ::-webkit-scrollbar-thumb { background: rgba(180, 151, 207, 0.22); border-radius: 9999px; }
  </style>
</head>
<body>
  <div id="root"></div>
  <script>
    (function () {
      var rawSource = ${safeCodeJson};
      var rootEl = document.getElementById("root");

      function showError(msg) {
        if (!rootEl) return;
        rootEl.innerHTML =
          '<div style="padding:24px;color:#fca5a5;font-family:JetBrains Mono,monospace;font-size:13px;background:#0d0716;border:1px solid #4c1d95;border-radius:12px;margin:20px;">' +
          '<div style="font-weight:700;margin-bottom:8px;color:#f87171;">Preview Runtime Error</div>' +
          '<pre style="white-space:pre-wrap;margin:0;">' +
          String(msg).replace(/&/g, "&amp;").replace(/</g, "&lt;") +
          "</pre></div>";
      }

      try {
        if (!window.React || !window.ReactDOM || !window.Babel) {
          throw new Error("React, ReactDOM, or Babel failed to load from CDN.");
        }

        // Strip TypeScript/ESM imports for React and capture default export cleanly
        var transformed = window.Babel.transform(rawSource, {
          filename: "Block.tsx",
          presets: [
            ["react", { runtime: "classic" }],
            ["typescript", { isTSX: true, allExtensions: true }],
          ],
          plugins: ["transform-modules-commonjs"],
        }).code;

        var moduleObj = { exports: {} };
        var exportsObj = moduleObj.exports;
        function localRequire(modName) {
          if (modName === "react") return window.React;
          if (modName === "react-dom") return window.ReactDOM;
          if (modName === "react-dom/client") return window.ReactDOM;
          return {};
        }

        var fn = new Function("React", "require", "module", "exports", transformed);
        fn(window.React, localRequire, moduleObj, exportsObj);

        var Component =
          (moduleObj.exports && moduleObj.exports.default) ||
          (typeof moduleObj.exports === "function" ? moduleObj.exports : null);

        if (!Component) {
          var keys = Object.keys(moduleObj.exports || {});
          for (var i = 0; i < keys.length; i++) {
            if (typeof moduleObj.exports[keys[i]] === "function") {
              Component = moduleObj.exports[keys[i]];
              break;
            }
          }
        }

        if (!Component) {
          throw new Error("No default React component exported by block.");
        }

        class ErrorBoundary extends window.React.Component {
          constructor(props) {
            super(props);
            this.state = { error: null };
          }
          static getDerivedStateFromError(error) {
            return { error: error };
          }
          render() {
            if (this.state.error) {
              return window.React.createElement(
                "div",
                {
                  style: {
                    padding: "24px",
                    margin: "20px",
                    borderRadius: "12px",
                    background: "#0d0716",
                    border: "1px solid #4c1d95",
                    color: "#fca5a5",
                    fontFamily: "JetBrains Mono, monospace",
                    fontSize: "13px",
                  },
                },
                "Render Error: " + String(this.state.error)
              );
            }
            return this.props.children;
          }
        }

        var root = window.ReactDOM.createRoot(rootEl);
        root.render(
          window.React.createElement(
            ErrorBoundary,
            null,
            window.React.createElement(Component, null)
          )
        );
      } catch (err) {
        showError(err && err.stack ? err.stack : String(err));
      }
    })();
  </script>
</body>
</html>`;
}

export async function GET(
  _request: Request,
  context: { params: Promise<{ slug: string }> }
) {
  const { slug } = await context.params;
  const block = getBlockBySlug(slug);

  if (!block) {
    return new NextResponse(
      `<!DOCTYPE html><html><body style="background:#060010;color:#fca5a5;font-family:sans-serif;padding:32px;">Block not found: ${escapeHtml(slug)}</body></html>`,
      {
        status: 404,
        headers: { "Content-Type": "text/html; charset=utf-8" },
      }
    );
  }

  const html = buildBlockPreviewHtml(block.title, block.code);
  return new NextResponse(html, {
    status: 200,
    headers: {
      "Content-Type": "text/html; charset=utf-8",
      "Cache-Control": "no-store",
    },
  });
}
