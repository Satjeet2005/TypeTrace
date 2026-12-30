import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, HashRouter } from "react-router-dom";
import { FIXTURE_MODE } from "./fixtureMode";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import "./styles/index.css";
import { App } from "./App";
import { SessionProvider } from "./state/session";
import { ToastProvider } from "./components/chrome/Toast";

// a static host has no SPA fallback: fixture mode routes on the URL hash
const Router = FIXTURE_MODE ? HashRouter : BrowserRouter;

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={new QueryClient()}>
      <ToastProvider>
        <SessionProvider>
          <Router>
            <App />
          </Router>
        </SessionProvider>
      </ToastProvider>
    </QueryClientProvider>
  </StrictMode>,
);
