import { renderToString } from "react-dom/server";
import { StaticRouter } from "react-router-dom/server";
import { dehydrate } from "@tanstack/react-query";
import type { HelmetServerState } from "react-helmet-async";
import { App } from "./App";
import { Providers, makeQueryClient } from "./Providers";
import { prefetchForPath } from "./lib/queries";

/** Render one public route to HTML with its data prefetched (used by scripts/prerender.mjs). */
export async function render(url: string, apiBase: string) {
  (globalThis as { __API_BASE__?: string }).__API_BASE__ = apiBase;
  const client = makeQueryClient();
  const failed = await prefetchForPath(client, url);
  const helmetContext: { helmet?: HelmetServerState } = {};
  const html = renderToString(
    <Providers client={client} helmetContext={helmetContext}>
      <StaticRouter location={url}><App /></StaticRouter>
    </Providers>,
  );
  const h = helmetContext.helmet;
  const head = h ? [h.title.toString(), h.meta.toString(), h.link.toString(), h.script.toString()].join("\n") : "";
  const state = JSON.stringify(dehydrate(client)).replace(/</g, "\\u003c");
  return { html, head, state, failed };
}
