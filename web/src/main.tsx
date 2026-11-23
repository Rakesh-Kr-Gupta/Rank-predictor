import { StrictMode } from "react";
import { createRoot, hydrateRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import { hydrate } from "@tanstack/react-query";
import "./index.css";
import { App } from "./App";
import { Providers, makeQueryClient } from "./Providers";

const client = makeQueryClient();
const root = document.getElementById("root")!;
const prerendered = root.dataset.path === window.location.pathname && root.firstElementChild;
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
