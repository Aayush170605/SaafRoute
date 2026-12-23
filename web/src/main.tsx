import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "@fontsource-variable/dm-sans";
import "@fontsource/dm-mono/500.css";
import { App } from "./App";
import { SafetyNet } from "./SafetyNet";
import "./style.css";

createRoot(document.getElementById("root")!).render(<StrictMode><SafetyNet><App /></SafetyNet></StrictMode>);
