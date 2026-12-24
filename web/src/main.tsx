import { StrictMode } from "react";
import { createRoot, hydrateRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import { hydrate } from "@tanstack/react-query";
import "./index.css";
import { App } from "./App";
import { Providers, makeQueryClient } from "./Providers";

const client = makeQueryClient();
const root = document.getElementById("root")!;
// The HTML was prerendered for the bare path; a URL with filters (?state=TN&page=2…) renders different
// content, so it starts fresh on the client instead of hydrating mismatched markup.
const prerendered = root.dataset.path === window.location.pathname && !window.location.search && root.firstElementChild;
const state = (window as unknown as { __RQ_STATE__?: unknown }).__RQ_STATE__;
if (prerendered && state) hydrate(client, state);

const tree = (
  <StrictMode>
    <Providers client={client}>
      <BrowserRouter><App /></BrowserRouter>
    </Providers>
  </StrictMode>
);
// Prerendered public pages hydrate; any other route (SPA fallback) renders fresh on the client.
if (prerendered) hydrateRoot(root, tree);
else { root.innerHTML = ""; createRoot(root).render(tree); }
