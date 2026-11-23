import { expect, test } from "@playwright/test";

/** Fail any test whose page logs a Content-Security-Policy violation (catches CSP regressions under nginx). */
export function guardCsp() {
  const violations: string[] = [];
  test.beforeEach(async ({ page }) => {
    violations.length = 0;
    page.on("console", (m) => { if (/Content.Security.Policy/i.test(m.text())) violations.push(m.text()); });
  });
  test.afterEach(() => {
    expect(violations, "CSP violations").toEqual([]);
  });
}
