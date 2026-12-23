// Lists and cards open smoothly. As soon as one is fully open, scroll until all of it can be seen.
import type { TransitionEvent } from "react";
import { calm } from "../scramble";

export const bringIntoView = (open: boolean) => (e: TransitionEvent<HTMLElement>) => {
  if (open && e.propertyName === "grid-template-rows") {
    e.currentTarget.parentElement!.scrollIntoView({ block: "nearest", behavior: calm() ? "auto" : "smooth" });
  }
};
