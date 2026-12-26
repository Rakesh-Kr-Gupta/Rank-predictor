import { expect, test, type Page } from "@playwright/test";
import { guardCsp } from "./csp";

guardCsp();

const PW = process.env.E2E_PASSWORD ?? "E2e-Passw0rd!";

async function login(page: Page, email: string) {
  await page.goto("/login");
  await page.getByLabel("Email or mobile number").fill(email);
  await page.getByLabel("Password").fill(PW);
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.waitForURL((u) => !u.pathname.startsWith("/login"));
}

async function dismissCookies(page: Page) {
  // The banner only exists on public pages; navigation can remove it at any moment, so never wait long.
  await page.getByRole("button", { name: "Essential only" }).click({ timeout: 1500 }).catch(() => {});
}

test.describe("public website", () => {
  test("home → rank predictor → admission analysis (Journey B, anonymous)", async ({ page }) => {
    await page.goto("/");
    await dismissCookies(page);
    await expect(page).toHaveTitle(/PraveshIQ/);
    await page.getByLabel("Your NEET marks").fill("600");
    await page.getByRole("button", { name: "Estimate rank" }).click();
    await expect(page).toHaveURL(/rank-predictor/);
    await page.getByLabel("Your marks").fill("600");
    await page.getByRole("button", { name: "Estimate my rank range" }).click();
    await expect(page.getByText("Estimated All India Rank range")).toBeVisible();
    await expect(page.getByText("not an official rank", { exact: false }).first()).toBeVisible();
    await page.getByRole("link", { name: /See all matching colleges/ }).click();
    await page.getByRole("button", { name: "Analyse colleges" }).click();
    await expect(page.getByText(/Strong historical match|Competitive option|Aspirational option/).first()).toBeVisible();
  });

  test("college finder filters, pagination via URL, detail page, compare", async ({ page }) => {
    await page.goto("/colleges?state=MH");
    await dismissCookies(page);
    await expect(page.getByText("3 colleges")).toBeVisible();
    await page.getByLabel("Type").first().selectOption("private");
    await expect(page).toHaveURL(/type=private/);
    await page.goBack();
    await expect(page).not.toHaveURL(/type=private/);
    await page.getByRole("link", { name: "Test Medical College 2" }).click();
    await expect(page.getByRole("heading", { name: "Test Medical College 2" })).toBeVisible();
    await expect(page.getByText("Closing rank trend")).toBeVisible();
    await page.goto("/compare?ids=1,3");
    await expect(page.getByRole("link", { name: "Test Medical College 0" })).toBeVisible();
    await expect(page.getByText("Latest closing rank")).toBeVisible();
  });

  test("Back button: one step per search, results kept after visiting a college", async ({ page }) => {
    await page.goto("/");
    await dismissCookies(page);
    await page.goto("/colleges");
    await page.getByLabel("Search").first().pressSequentially("Test Medical", { delay: 30 });
    await expect(page).toHaveURL(/q=Test\+Medical|q=Test%20Medical/);
    await page.goBack();
    await expect(page).toHaveURL(/\/colleges$/);
    await expect(page.getByLabel("Search").first()).toHaveValue("");

    await page.goto("/rank-predictor");
    await page.getByLabel("Your marks").fill("600");
    await page.getByLabel("Category").first().selectOption("OBC");
    await page.getByRole("button", { name: "Estimate my rank range" }).click();
    await expect(page.getByText("Estimated All India Rank range")).toBeVisible();
    await expect(page).toHaveURL(/marks=600.*go=1|go=1.*marks=600/);
    await page.getByRole("link", { name: /See all matching colleges/ }).click();
    await expect(page).toHaveURL(/admission-analysis/);
    await page.goBack();
    await expect(page.getByText("Estimated All India Rank range")).toBeVisible();
    await expect(page.getByLabel("Your marks")).toHaveValue("600");
    await expect(page.getByLabel("Category").first()).toHaveValue("OBC");

    await page.goto("/admission-analysis?rank=5000");
    await page.getByRole("button", { name: "Analyse colleges" }).click();
    const firstCollege = page.locator("main a[href^='/colleges/']").first();
    await expect(firstCollege).toBeVisible();
    await firstCollege.click();
    await expect(page).toHaveURL(/\/colleges\/[^/?]+$/);
    await page.goBack();
    await expect(page.locator("main a[href^='/colleges/']").first()).toBeVisible();
    await expect(page.getByLabel("All India Rank")).toHaveValue("5000");

    // new inputs (round, NRI) are kept in the URL; the round-wise table view survives a college visit and Back
    await page.getByLabel("Counselling round you are in (optional)").selectOption("R2");
    await page.getByLabel(/Eligible for NRI quota/).check();
    await page.getByRole("button", { name: "Analyse colleges" }).click();
    await expect(page).toHaveURL(/round=R2/);
    await expect(page).toHaveURL(/nri=true/);
    await page.getByRole("tab", { name: "Round-wise table" }).click();
    await expect(page).toHaveURL(/view=table/);
    await expect(page.getByRole("columnheader", { name: "Round 1" })).toBeVisible();
    await page.locator("main table a[href^='/colleges/']").first().click();
    await expect(page).toHaveURL(/\/colleges\/[^/?]+$/);
    await page.goBack();
    await expect(page.getByRole("tab", { name: "Round-wise table" })).toHaveAttribute("aria-selected", "true");
    await expect(page.getByLabel(/Eligible for NRI quota/)).toBeChecked();
  });

  test("cutoff explorer server-side filters and sort", async ({ page }) => {
    await page.goto("/cutoffs?category=OBC&round=R1");
    await dismissCookies(page);
    await expect(page.getByRole("cell", { name: "OBC" }).first()).toBeVisible();
    await page.getByRole("button", { name: "Closing" }).click();
    await expect(page).toHaveURL(/sort=-closing_rank/);
  });

  test("SEO: prerendered HTML has unique title, canonical, JSON-LD; sitemap & robots", async ({ request }) => {
    const html = await (await request.get("/colleges/test-medical-college-1")).text();
    expect(html).toContain("Test Medical College 1 – Cutoff, Fees, Seats &amp; Admission");
    expect(html).toContain('rel="canonical"');
    expect(html).toContain("CollegeOrUniversity");
    const sm = await (await request.get("/sitemap.xml")).text();
    expect(sm).toContain("/colleges/test-medical-college-1");
    const robots = await (await request.get("/robots.txt")).text();
    expect(robots).toContain("Disallow: /admin");
  });

  test("contact form validates and submits", async ({ page }) => {
    await page.goto("/contact");
    await dismissCookies(page);
    await page.getByLabel("Your name").fill("E2E Parent");
    await page.getByLabel("Email").fill("parent-lead@example.com");
    await page.getByLabel("How can we help?").fill("Need help with MCC round 1.");
    await page.getByRole("button", { name: "Send message" }).click();
    await expect(page.getByText(/allow us to contact you/i)).toBeVisible();
    await page.getByLabel("You may contact me about this enquiry (required)").check();
    await page.getByRole("button", { name: "Send message" }).click();
    await expect(page.getByText("we'll get back to you soon")).toBeVisible();
  });

  test("404 page for unknown route", async ({ page }) => {
    await page.goto("/this-does-not-exist");
    await expect(page.getByRole("heading", { name: "This page doesn't exist" })).toBeVisible();
  });
});

test.describe("student", () => {
  test("Journey A + D: login, profile, save college, choice list, counselling, AI mentor, logout", async ({ page }) => {
    await login(page, "student@e2e.example.com");
    await expect(page).toHaveURL(/\/app/);
    await dismissCookies(page);
    await expect(page.getByText("Recommended next steps")).toBeVisible();

    await page.getByRole("link", { name: "My profile" }).click();
    await page.getByLabel("Class 12 PCB %").fill((80 + Math.random() * 15).toFixed(2));
    await page.getByRole("button", { name: "Save changes" }).first().click();
    await expect(page.getByText("Profile saved")).toBeVisible();

    await page.goto("/app/colleges/test-medical-college-3");
    await page.getByRole("button", { name: "Save" }).click();
    await expect(page.getByText("Saved", { exact: true }).first()).toBeVisible();
    await page.goto("/app/saved");
    await expect(page.getByRole("link", { name: "Test Medical College 3" })).toBeVisible();

    await page.goto("/app/counselling");
    await page.getByRole("button", { name: "Track this counselling" }).click();
    await expect(page.getByText("Next actions")).toBeVisible();

    await page.goto("/app/mentor");
    await page.getByLabel("Message").fill("What documents am I missing?");
    await page.getByRole("button", { name: "Send" }).click();
    await expect(page.getByText(/Commonly required/).first()).toBeVisible({ timeout: 20_000 });
    await expect(page).toHaveURL(/\/app\/mentor\/\d+/);

    await page.reload(); // refresh must not break the session
    await expect(page.getByText(/Commonly required/).first()).toBeVisible();

    await page.getByRole("button", { name: "Sign out" }).first().click();
    await expect(page).toHaveURL(/\/login/);
    await page.goto("/app");
    await expect(page).toHaveURL(/\/login\?next=%2Fapp/);
  });

  test("Journey C: document upload with validation", async ({ page }) => {
    await login(page, "student@e2e.example.com");
    await page.goto("/app/documents");
    await dismissCookies(page);
    await page.getByLabel("Document type").selectOption("photograph");
    const png = Buffer.from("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", "base64"); // 300x360 generated test image
    await page.locator('input[type=file]').first().setInputFiles({ name: "photo.png", mimeType: "image/png", buffer: png });
    await expect(page.getByText("Uploaded. Checks are running.")).toBeVisible();
    await expect(page.getByText(/photo\.png/)).toBeVisible();
    await page.locator('input[type=file]').first().setInputFiles({ name: "fake.pdf", mimeType: "application/pdf", buffer: Buffer.from("MZ not a pdf") });
    await expect(page.getByText(/Only PDF, JPG, PNG or WEBP/)).toBeVisible();
  });

  test("RBAC: student cannot open admin", async ({ page }) => {
    await login(page, "student@e2e.example.com");
    await expect(page).toHaveURL(/\/app/);
    await page.goto("/admin");
    await expect(page).toHaveURL(/\/app$/);
  });
});

test.describe("staff", () => {
  test("Journey E: admin imports CSV, validates, imports, verifies & publishes, exports", async ({ page }) => {
    await login(page, "admin@e2e.example.com");
    await expect(page).toHaveURL(/\/admin/);
    await dismissCookies(page);
    await expect(page.getByText("Platform Command Center")).toBeVisible();
    await page.goto("/admin/imports");
    await page.getByLabel("Dataset").selectOption("colleges");
    const csv = "College Name,Code,State,Type,City\nE2E Import College,E2E900,Maharashtra,government,Thane\nBroken Row,E2E901,Atlantis,government,Nowhere\n";
    await page.getByLabel("File").setInputFiles({ name: "colleges.csv", mimeType: "text/csv", buffer: Buffer.from(csv) });
    await page.getByRole("button", { name: "Upload & preview" }).click();
    await expect(page).toHaveURL(/\/admin\/imports\/\d+/);
    await page.getByLabel("institution_type *").selectOption("Type");
    await page.getByRole("button", { name: "2 · Validate" }).click();
    await expect(page.getByText(/unknown state 'Atlantis'/)).toBeVisible();
    await page.getByRole("button", { name: /3 · Import 1 valid rows/ }).click();
    await expect(page.getByText("completed")).toBeVisible();
    await page.goto("/admin/r/colleges?q=E2E%20Import");
    await page.getByRole("cell", { name: "E2E Import College" }).click();
    await expect(page).toHaveURL(/\/admin\/r\/colleges\/\d+/);
    await page.getByLabel("Verification", { exact: true }).selectOption("verified");
    await expect(page.getByText("Status updated")).toBeVisible();
    await page.getByRole("button", { name: "Publish", exact: true }).click();
    await expect(page.getByRole("button", { name: "Unpublish" })).toBeVisible();
    const res = await page.request.get("/api/v1/public/colleges?q=E2E%20Import");
    expect((await res.json()).total).toBe(1);
  });

  test("parent requests access; counsellor portal opens", async ({ page }) => {
    await login(page, "parent@e2e.example.com");
    await expect(page).toHaveURL(/\/parent/);
    await dismissCookies(page);
    await page.getByLabel("Your child's registered email or mobile").fill("student@e2e.example.com");
    await page.getByRole("button", { name: "Request access" }).click();
    await expect(page.getByText("Awaiting approval")).toBeVisible();
    await page.getByRole("button", { name: "Sign out" }).first().click();
    await login(page, "counsellor@e2e.example.com");
    await expect(page.getByText("My counselling cases")).toBeVisible();
    // The case page used to crash when the student had any document.
    await page.getByRole("link", { name: "Asha Verma" }).click();
    await expect(page.getByRole("heading", { name: "Asha Verma" })).toBeVisible();
    await expect(page.getByText(/Pending manual review: \d+/i)).toBeVisible();
    await expect(page.getByText("Case notes (internal)")).toBeVisible();
  });
});
