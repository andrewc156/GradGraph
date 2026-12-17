import { createRoot } from "react-dom/client";
import "@fontsource-variable/dm-sans/index.css";
import "@fontsource-variable/manrope/index.css";
import "./style.css";
import { App } from "./App";

const root = document.querySelector("#root");
if (root) createRoot(root).render(<App />);
