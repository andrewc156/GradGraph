import type { Page } from "@playwright/test";

export function tabThroughControls(page: Page, browserName: string) {
  const optionTab = browserName === "webkit" && process.platform === "darwin";
  return page.keyboard.press(optionTab ? "Alt+Tab" : "Tab");
}
