/**
 * Shared helpers and fixtures for CanvasOS Playwright E2E tests.
 */
import { test as base, expect, Page } from "@playwright/test";
import path from "path";
import fs from "fs";
import os from "os";

// ── CSV fixture generator ─────────────────────────────────────────────────────

function generateTestCSV(rows: number = 200): string {
  const lines = ["timestamp,value,temperature"];
  const start = new Date("2020-01-01T00:00:00Z").getTime();
  for (let i = 0; i < rows; i++) {
    const ts = new Date(start + i * 3_600_000).toISOString();
    const value = (100 + 10 * Math.sin((2 * Math.PI * i) / 168) + (Math.random() - 0.5) * 3).toFixed(4);
    const temp = (20 + 5 * Math.sin((2 * Math.PI * i) / 8760) + (Math.random() - 0.5)).toFixed(2);
    lines.push(`${ts},${value},${temp}`);
  }
  return lines.join("\n");
}

// ── Extended test fixture ─────────────────────────────────────────────────────

type Fixtures = {
  csvPath: string;
  uploadAndWait: (page: Page) => Promise<void>;
};

export const test = base.extend<Fixtures>({
  csvPath: async ({}, use) => {
    const tmp = path.join(os.tmpdir(), `canvasos_e2e_${Date.now()}.csv`);
    fs.writeFileSync(tmp, generateTestCSV(500));
    await use(tmp);
    fs.unlinkSync(tmp);
  },

  uploadAndWait: async ({}, use) => {
    const fn = async (page: Page) => {
      // Wait for the "Ingested successfully" badge
      await expect(page.getByText("Ingested successfully")).toBeVisible({ timeout: 30_000 });
    };
    await use(fn);
  },
});

export { expect };
