import "./lib/fonts";
import "./index.css";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, MemoryRouter } from "react-router-dom";
import App from "./App";
import { installApi, IS_DEMO } from "./lib/api";
import { AuthProvider } from "./lib/auth";

const Router = IS_DEMO ? MemoryRouter : BrowserRouter;
async function boot() {
  if (IS_DEMO) installApi((await import("./demo/demoApi")).demoApi);
  createRoot(document.getElementById("root")!).render(
    <StrictMode>
      <Router>
        <AuthProvider>
          <App />
        </AuthProvider>
      </Router>
    </StrictMode>,
  );
}
boot();
