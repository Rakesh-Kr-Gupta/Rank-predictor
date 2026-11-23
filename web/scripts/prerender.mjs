// Build-time prerendering (SSG) for SEO: renders public routes to static HTML with data,
// and writes sitemap.xml + robots.txt. Portal/admin routes stay client-rendered (SPA fallback).
//
//   PRERENDER_API=https://api.example.com/api/v1 VITE_SITE_URL=https://www.example.com npm run build
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const root = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const dist = path.join(root, "dist");
const API = (process.env.PRERENDER_API ?? "http://localhost:8000/api/v1").replace(/\/$/, "");
const SITE = (process.env.VITE_SITE_URL ?? "https://praveshiq.example").replace(/\/$/, "");

const STATIC = ["/", "/rank-predictor", "/admission-analysis", "/colleges", "/compare", "/cutoffs", "/seat-matrix", "/ai-mentor", "/counselling", "/document-assistance",
  "/preparation", "/mentors", "/pricing", "/faq", "/blog", "/resources", "/about", "/how-it-works", "/contact", "/data-sources", "/privacy", "/terms", "/refund-policy"];

const { render } = await import(pathToFileURL(path.join(dist, "server", "entry-server.js")).href);
const template = fs.readFileSync(path.join(dist, "index.html"), "utf8");

let dynamic = { colleges: [], posts: [], states: [], mentors: [] };
let apiOk = true;
try {
  const r = await fetch(`${API}/public/sitemap`);
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  dynamic = await r.json();
} catch (e) {
  apiOk = false;
  console.warn(`[prerender] API unavailable at ${API} (${e.message}). Static pages will render without data; dynamic pages skipped.`);
}

const routes = [
  ...STATIC.map((p) => ({ p })),
  ...dynamic.colleges.map((c) => ({ p: `/colleges/${c.slug}`, lastmod: c.lastmod })),
  ...dynamic.states.map((s) => ({ p: `/states/${s.slug}`, lastmod: s.lastmod })),
  ...dynamic.posts.map((s) => ({ p: `/blog/${s.slug}`, lastmod: s.lastmod })),
  ...dynamic.mentors.map((m) => ({ p: `/mentors/${m.id}`, lastmod: m.lastmod })),
];

let ok = 0, withErrors = 0;
for (const { p } of routes) {
  const { html, head, state, failed } = await render(p, API);
  if (failed && apiOk) withErrors++;
  const out = template
    .replace('<div id="root">', `<div id="root" data-path="${p}">`)
    .replace("<!--app-head-->", head)
    .replace("<!--app-html-->", html)
    .replace("<!--app-state-->", `<script>window.__RQ_STATE__=${state}</script>`);
  // "/colleges/x" -> dist/colleges/x.html (served via try_files $uri.html in nginx and by vite preview)
  const file = p === "/" ? path.join(dist, "index.html") : path.join(dist, `${p.slice(1)}.html`);
  fs.mkdirSync(path.dirname(file), { recursive: true });
  fs.writeFileSync(file, out);
  ok++;
}
// SPA shell for client-only routes (portal, admin, auth): same template, no prerendered markup.
fs.writeFileSync(path.join(dist, "spa.html"), template.replace("<!--app-head-->", "<title>PraveshIQ</title><meta name=\"robots\" content=\"noindex\">").replace("<!--app-html-->", "").replace("<!--app-state-->", ""));

const today = new Date().toISOString().slice(0, 10);
const urls = routes.map(({ p, lastmod }) => `  <url><loc>${SITE}${p}</loc><lastmod>${(lastmod ?? today).slice(0, 10)}</lastmod></url>`).join("\n");
fs.writeFileSync(path.join(dist, "sitemap.xml"), `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n${urls}\n</urlset>\n`);
fs.writeFileSync(path.join(dist, "robots.txt"), `User-agent: *\nAllow: /\nDisallow: /app\nDisallow: /admin\nDisallow: /parent\nDisallow: /mentor\nDisallow: /counsellor\nDisallow: /api/\n\nSitemap: ${SITE}/sitemap.xml\n`);
fs.rmSync(path.join(dist, "server"), { recursive: true, force: true });
console.log(`[prerender] ${ok} pages written (${withErrors} with data errors), sitemap has ${routes.length} URLs.`);
