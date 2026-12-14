import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import { applyTokens } from "./design/tokens";
import "./styles/components.css";
import { BRAND_TITLE } from "./brand";

applyTokens();
document.title = BRAND_TITLE;

const root = document.getElementById("root");
if (root === null) {
  throw new Error("the assessment console's root element is missing");
}

createRoot(root).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
