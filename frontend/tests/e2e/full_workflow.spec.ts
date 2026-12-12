import { expect, test } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

const SCREENSHOT_DIR =
  process.env.E2E_SCREENSHOT_DIR ||
  "C:\\Users\\sripa\\.gemini\\antigravity\\brain\\40c8a726-dad8-4c63-b8a4-01f88e32bfc7\\scratch\\screenshots";

function buildValidSinglePagePdf(textLines: string[]): Buffer {
  const escaped = textLines.map((line) =>
    line.replace(/\\/g, "\\\\").replace(/\(/g, "\\(").replace(/\)/g, "\\)")
  );
  const contentLines = ["BT", "/F1 11 Tf", "50 740 Td", "15 TL"];
  escaped.forEach((line, idx) => {
    if (idx === 0) contentLines.push(`(${line}) Tj`);
    else contentLines.push(`T* (${line}) Tj`);
  });
  contentLines.push("ET");
  const streamContent = contentLines.join("\n");

  const objects: string[] = [
    "1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
    "2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
    "3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>\nendobj\n",
    "4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
    `5 0 obj\n<< /Length ${Buffer.byteLength(streamContent, "utf8")} >>\nstream\n${streamContent}\nendstream\nendobj\n`,
  ];

  let pdf = "%PDF-1.4\n";
  const offsets: number[] = [0];
  for (const obj of objects) {
    offsets.push(Buffer.byteLength(pdf, "utf8"));
    pdf += obj;
  }
  const xrefOffset = Buffer.byteLength(pdf, "utf8");
  pdf += `xref\n0 ${objects.length + 1}\n0000000000 65535 f \n`;
  for (let i = 1; i <= objects.length; i++) {
    pdf += `${String(offsets[i]).padStart(10, "0")} 00000 n \n`;
  }
  pdf += `trailer\n<< /Size ${objects.length + 1} /Root 1 0 R >>\nstartxref\n${xrefOffset}\n%%EOF\n`;
  return Buffer.from(pdf, "utf8");
}

test.describe("The Jane Effect V4.0 Visual & Functional Verification", () => {
  test.beforeAll(() => {
    fs.mkdirSync(SCREENSHOT_DIR, { recursive: true });
  });

  test("Landing Page preserved + Explore Features 5 engines (no JANE) + Start Investigation -> Discovery", async ({ page }) => {
    const consoleErrors: string[] = [];
    page.on("console", (msg) => {
      if (msg.type() === "error") consoleErrors.push(msg.text());
    });

    const viewports = [
      { name: "after-landing-1920x1080.png", width: 1920, height: 1080 },
      { name: "after-landing-1440x900.png", width: 1440, height: 900 },
      { name: "after-landing-mobile-390x844.png", width: 390, height: 844 },
    ];

    for (const vp of viewports) {
      await page.setViewportSize({ width: vp.width, height: vp.height });
      await page.goto("/");
      await expect(page.getByText("EVIDENCE · ANALYSIS · TRUTH").first()).toBeVisible();

      const overflow = await page.evaluate(() => {
        return document.documentElement.scrollWidth > document.documentElement.clientWidth;
      });
      expect(overflow, `Horizontal overflow detected at ${vp.width}x${vp.height}`).toBe(false);
      await page.screenshot({ path: path.join(SCREENSHOT_DIR, vp.name), fullPage: false });
    }

    await page.setViewportSize({ width: 1440, height: 900 });
    await page.getByRole("button", { name: /Explore Features/i }).click();
    await expect(page.getByRole("heading", { name: "Observation Engine", exact: true }).first()).toBeVisible();
    await expect(page.getByRole("heading", { name: "Connection Engine", exact: true }).first()).toBeVisible();
    await expect(page.getByRole("heading", { name: "Contradiction Engine", exact: true }).first()).toBeVisible();
    await expect(page.getByRole("heading", { name: "Blind Spot Engine", exact: true }).first()).toBeVisible();
    await expect(page.getByRole("heading", { name: "Truth Gate", exact: true }).first()).toBeVisible();
    await expect(page.getByText(/Jane Observation Engine/i)).toHaveCount(0);

    await page.getByRole("button", { name: /Start Investigation/i }).click();
    await expect(page).toHaveURL(/\/discover/);
    await expect(page.getByRole("heading", { name: /Discover Registered Investigations/i })).toBeVisible();
    expect(consoleErrors).toEqual([]);
  });

  test("End-to-End V4 Workflow: Invite Register -> Discovery -> Upload -> Distribution -> Intelligence (No Portrait) -> Situation Analysis -> Original PDF Reports", async ({
    page,
  }) => {
    const consoleErrors: string[] = [];
    const serverErrors: string[] = [];
    page.on("console", (msg) => {
      if (msg.type() === "error") consoleErrors.push(msg.text());
    });
    page.on("response", (res) => {
      if (res.status() >= 500) {
        serverErrors.push(`${res.status()} ${res.url()}`);
      }
    });

    const uniqueTag = Date.now().toString().slice(-6);
    const username = `e2e_inv_${uniqueTag}`;
    const inviteToken = process.env.E2E_INVITE_TOKEN || "";

    await page.goto("/login");
    await page.getByRole("button", { name: /^Register$/i }).click();
    await page.getByLabel(/^Username$/i).fill(username);
    await page.getByLabel(/Full Name/i).fill("E2E Forensic Investigator");
    await page.getByLabel(/Email/i).fill(`inv_${uniqueTag}@example.test`);
    if (inviteToken) {
      await page.getByLabel(/Invitation Token/i).fill(inviteToken);
    }
    await page.getByLabel(/^Password$/i).fill("StrongPass#2026");
    await page.getByRole("button", { name: /Register & Enter Workspace/i }).click();

    await expect(page).toHaveURL(/\/workspace\/overview/, { timeout: 20_000 });

    // Create case + mark public summary for Discovery
    await page.getByRole("link", { name: /^Cases$/i }).click();
    await page.getByRole("button", { name: /Create Case/i }).click();
    await page.getByLabel(/Case Title/i).fill(`V4 Forensic Case ${uniqueTag}`);
    await page.getByLabel(/Investigation Scope/i).fill("Automated E2E verification case.");
    await page.getByRole("button", { name: /Create Investigation Case/i }).click();
    await expect(page.getByRole("heading", { name: `V4 Forensic Case ${uniqueTag}` })).toBeVisible();

    // Upload Document 1
    const doc1Path = path.join(SCREENSHOT_DIR, `v4_report_${uniqueTag}.pdf`);
    fs.writeFileSync(
      doc1Path,
      buildValidSinglePagePdf([
        "FORENSIC LABORATORY REPORT LAB-E2E-101",
        "Date of examination: 12 August 2024 at 03:15 AM.",
        "Inspector Rohan Sen recovered Biological Swab Exhibit B-14 from Seminar Hall Room 302.",
        "Central Forensic Laboratory recorded Exhibit B-14 reception.",
        "Pending referenced document: CCTV Footage Log Report REF-77 has not been supplied yet.",
      ])
    );

    await page.getByRole("link", { name: /^Documents$/i }).click();
    await page.locator('input[type="file"][accept*=".pdf"]').first().setInputFiles(doc1Path);
    await page.getByRole("button", { name: /Upload 1 File/i }).click();
    await expect(page.getByText(/COMPLETED/i).first()).toBeVisible({ timeout: 45_000 });

    // Intelligence page MUST NOT render PatrickJaneAvatar + must support Add Investigation Information + citations
    await page.getByRole("link", { name: /^Intelligence$/i }).click();
    await expect(page.getByTestId("patrick-jane-avatar")).toHaveCount(0);
    await expect(page.getByRole("button", { name: /Add Investigation Information/i })).toBeVisible();

    await page.getByLabel(/Ask Jane question input/i).fill("Which exhibit did Inspector Rohan Sen recover and where?");
    await page.getByRole("button", { name: /^Send$/i }).click();
    const citationChip = page
      .getByRole("button", { name: new RegExp(`\\[Document:\\s*v4_report_${uniqueTag}\\.pdf`, "i") })
      .first();
    await expect(citationChip).toBeVisible({ timeout: 60_000 });
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, "v4-intelligence-no-portrait.png") });

    await citationChip.click();
    await expect(page.getByRole("dialog")).toBeVisible();
    await expect(page.getByText(/Page 1 \//i)).toBeVisible({ timeout: 20_000 });
    await page.getByRole("button", { name: /Close document viewer/i }).click();

    // Add Investigation Information in Intelligence & verify grounded attribution retrieval
    await page.getByRole("button", { name: /Add Investigation Information/i }).click();
    await page.getByPlaceholder(/Submission title/i).fill("Perimeter Gate Check");
    await page.getByPlaceholder(/Enter factual situation details/i).fill(
      "Duty Sergeant Kapoor logged perimeter gate sensor alert Z-44 at 02:30 AM."
    );
    await page.getByRole("button", { name: /Submit & Sync Engines/i }).click();
    await expect(page.getByText(/Perimeter Gate Check/i).first()).toBeVisible({ timeout: 15_000 });

    await page.getByLabel(/Ask Jane question input/i).fill("What did Duty Sergeant Kapoor log about sensor alert Z-44?");
    await page.getByRole("button", { name: /^Send$/i }).click();
    await expect(page.getByText(/Z-44/i).first()).toBeVisible({ timeout: 45_000 });

    // Contradiction + Situation Analysis
    await page.getByRole("link", { name: /^Contradictions$/i }).click();
    await expect(page.getByText(/SITUATION ANALYSIS · INTERACTIVE CASE COMPARISON/i)).toBeVisible();
    await page.getByPlaceholder(/Situation title/i).fill("Shift Log Timing Note");
    await page.getByPlaceholder(/Describe the observed situation/i).fill(
      "Inspector Rohan Sen observed Seminar Hall Room 302 Exhibit B-14 check at 04:00 AM on 12 August 2024."
    );
    await page.getByRole("button", { name: /Analyze Situation & Sync/i }).click();
    await expect(page.getByText(/Shift Log Timing Note/i)).toBeVisible({ timeout: 15_000 });

    // Evidence Graph, Timeline (date & time), Blind Spots
    await page.getByRole("link", { name: /^Evidence Graph$/i }).click();
    await expect(page.getByText(/Explainable Knowledge Graph/i)).toBeVisible();

    await page.getByRole("link", { name: /^Timeline$/i }).click();
    await expect(page.getByText(/12 August 2024/i).first()).toBeVisible();

    await page.getByRole("link", { name: /^Blind Spots$/i }).click();
    await expect(page.getByText(/Investigation Gaps & Missing Information/i)).toBeVisible();

    // Reports shows ORIGINAL uploaded PDF (not JSON/Markdown generator)
    await page.getByRole("link", { name: /^Reports$/i }).click();
    await expect(page.getByText(`v4_report_${uniqueTag}.pdf`)).toBeVisible({ timeout: 15_000 });
    await page.screenshot({ path: path.join(SCREENSHOT_DIR, "v4-reports-original-pdfs.png") });

    // System Diagnostics Status
    await page.getByRole("link", { name: /^Settings$/i }).click();
    await expect(page.getByText(/Backend Readiness Matrix/i)).toBeVisible();

    // Verify Read-Only Analyst & Viewer Role Workspaces
    await page.getByRole("button", { name: /Log out/i }).click();
    await expect(page).toHaveURL(/\/$/);

    await page.goto("/login");
    await page.getByRole("button", { name: /^Register$/i }).click();
    await page.getByLabel(/^Username$/i).fill(`e2e_viewer_${uniqueTag}`);
    await page.getByLabel(/Full Name/i).fill("E2E Viewer User");
    await page.getByLabel(/Role/i).selectOption("viewer");
    await page.getByLabel(/^Password$/i).fill("StrongPass#2026");
    await page.getByRole("button", { name: /Register & Enter Workspace/i }).click();
    await expect(page).toHaveURL(/\/workspace\/overview/, { timeout: 20_000 });
    await expect(page.getByRole("link", { name: /^Intelligence$/i })).toHaveCount(0);
    await expect(page.getByRole("link", { name: /^Documents$/i })).toHaveCount(0);
    await expect(page.getByRole("link", { name: /Shared PDF Reports/i }).first()).toBeVisible();

    expect(serverErrors, `Unexpected 500 responses: ${serverErrors.join(", ")}`).toEqual([]);
    expect(consoleErrors, `Console errors observed: ${consoleErrors.join(", ")}`).toEqual([]);
  });
});
