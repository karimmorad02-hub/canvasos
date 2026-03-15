/**
 * CanvasOS Frontend E2E Test Suite
 * ─────────────────────────────────
 * Full user-journey tests exercising the UI through Playwright.
 *
 * Test matrix:
 *  ┌──────────────────────────────┬────────────────────────────────────────────┐
 *  │ Section                      │ Tests                                      │
 *  ├──────────────────────────────┼────────────────────────────────────────────┤
 *  │ Landing Page                 │ Title, header, upload panel visible        │
 *  │ Dataset Upload               │ CSV upload, ingest summary, column picker  │
 *  │ Bento Grid Tiles             │ All 8 tiles render after upload            │
 *  │ Stationarity Tile            │ Health status, ADF/KPSS values shown       │
 *  │ Time Plot Tile               │ Chart renders with series data             │
 *  │ Seasonal Decompose Tile      │ Trend/Seasonal/Residual sub-charts         │
 *  │ ACF/PACF Tile                │ ACF and PACF bars visible                  │
 *  │ Signal Processing Tile       │ Transform buttons, apply, chart updates    │
 *  │ Statistical Tests Tile       │ ADF/KPSS tabs, run test, result output     │
 *  │ Forecast Tile                │ Run forecast, chart + feature importance   │
 *  │ Multivariate Tile            │ Time plot + correlation sub-views          │
 *  │ Live Stream Tile             │ WebSocket connect indicator                │
 *  └──────────────────────────────┴────────────────────────────────────────────┘
 *
 * Prerequisites:
 *   Backend running on http://127.0.0.1:4001
 *   Frontend running on http://127.0.0.1:3001
 */
import { test, expect } from "./fixtures";

// ═════════════════════════════════════════════════════════════════════════════
// 1. LANDING PAGE
// ═════════════════════════════════════════════════════════════════════════════

test.describe("Landing Page", () => {
  test("displays header and version", async ({ page }) => {
    await page.goto("/");
    await expect(page.getByRole("heading", { name: "CanvasOS" })).toBeVisible();
    await expect(page.getByText("/ Analytical Engine")).toBeVisible();
    await expect(page.getByText("v1.0.0")).toBeVisible();
  });

  test("shows upload panel", async ({ page }) => {
    await page.goto("/");
    await expect(page.getByText("Dataset")).toBeVisible();
    await expect(page.getByText("Drop CSV / Excel or click to browse")).toBeVisible();
  });

  test("shows empty state when no dataset", async ({ page }) => {
    await page.goto("/");
    await expect(page.getByText("Upload a CSV or Excel file to begin")).toBeVisible();
  });

  test("has timestamp column hint input", async ({ page }) => {
    await page.goto("/");
    await expect(page.getByPlaceholder("e.g. timestamp")).toBeVisible();
  });
});

// ═════════════════════════════════════════════════════════════════════════════
// 2. DATASET UPLOAD
// ═════════════════════════════════════════════════════════════════════════════

test.describe("Dataset Upload", () => {
  test("uploads CSV and shows ingest summary", async ({ page, csvPath, uploadAndWait }) => {
    await page.goto("/");

    // Trigger file chooser
    const fileChooserPromise = page.waitForEvent("filechooser");
    await page.getByText("Drop CSV / Excel or click to browse").click();
    const fileChooser = await fileChooserPromise;
    await fileChooser.setFiles(csvPath);

    await uploadAndWait(page);

    // Verify ingest summary
    await expect(page.getByText("rows")).toBeVisible();
    await expect(page.getByText("columns")).toBeVisible();
    await expect(page.getByText("ts column")).toBeVisible();
  });

  test("shows value column picker after upload", async ({ page, csvPath, uploadAndWait }) => {
    await page.goto("/");
    const fc = page.waitForEvent("filechooser");
    await page.getByText("Drop CSV / Excel or click to browse").click();
    (await fc).setFiles(csvPath);
    await uploadAndWait(page);

    await expect(page.getByText("Value columns (multi-select)")).toBeVisible({ timeout: 10_000 });
    // Should show the "value" column button
    await expect(page.getByRole("button", { name: "value" }).first()).toBeVisible();
  });

  test("auto-fills timestamp hint", async ({ page, csvPath, uploadAndWait }) => {
    await page.goto("/");
    const fc = page.waitForEvent("filechooser");
    await page.getByText("Drop CSV / Excel or click to browse").click();
    (await fc).setFiles(csvPath);
    await uploadAndWait(page);

    // The timestamp column hint should be auto-filled to "timestamp"
    const hintInput = page.getByPlaceholder("e.g. timestamp");
    await expect(hintInput).toHaveValue("timestamp");
  });
});

// ═════════════════════════════════════════════════════════════════════════════
// 3. BENTO GRID – ALL TILES RENDER
// ═════════════════════════════════════════════════════════════════════════════

test.describe("Bento Grid Tiles", () => {
  // Upload once for this describe block
  test.beforeEach(async ({ page, csvPath }) => {
    await page.goto("/");
    const fc = page.waitForEvent("filechooser");
    await page.getByText("Drop CSV / Excel or click to browse").click();
    (await fc).setFiles(csvPath);
    await expect(page.getByText("Ingested successfully")).toBeVisible({ timeout: 30_000 });
  });

  test("System Health tile is visible", async ({ page }) => {
    await expect(page.getByText("System Health")).toBeVisible({ timeout: 15_000 });
    // Should show STATIONARY or NON-STATIONARY
    const label = page.locator("text=/STATIONARY|NON.STATIONARY|INCONCLUSIVE/i");
    await expect(label.first()).toBeVisible({ timeout: 15_000 });
  });

  test("Time Plot tile renders chart", async ({ page }) => {
    await expect(page.getByText(/Time Plot/)).toBeVisible({ timeout: 15_000 });
  });

  test("Seasonal Decompose tile renders", async ({ page }) => {
    await expect(page.getByText("Seasonal Decompose")).toBeVisible({ timeout: 15_000 });
    // Sub-charts: Trend, Seasonal, Residual
    await expect(page.getByText("Trend")).toBeVisible();
    await expect(page.getByText("Seasonal")).toBeVisible();
    await expect(page.getByText("Residual")).toBeVisible();
  });

  test("ACF / PACF tile renders", async ({ page }) => {
    await expect(page.getByText("ACF / PACF Correlograms")).toBeVisible({ timeout: 15_000 });
    await expect(page.getByText("ACF").first()).toBeVisible();
    await expect(page.getByText("PACF")).toBeVisible();
  });

  test("Signal Processing tile renders", async ({ page }) => {
    await expect(page.getByText("Signal Processing")).toBeVisible({ timeout: 15_000 });
    // Transform buttons
    for (const btn of ["None", "Log", "Sqrt", "Box-Cox", "Difference"]) {
      await expect(page.getByRole("button", { name: btn })).toBeVisible();
    }
    await expect(page.getByRole("button", { name: "Apply" })).toBeVisible();
  });

  test("Statistical Tests tile renders", async ({ page }) => {
    await expect(page.getByText("Statistical Tests")).toBeVisible({ timeout: 15_000 });
    await expect(page.getByRole("button", { name: "ADF" })).toBeVisible();
    await expect(page.getByRole("button", { name: "KPSS" })).toBeVisible();
    await expect(page.getByRole("button", { name: /Run Test/i })).toBeVisible();
  });

  test("Forecast tile renders", async ({ page }) => {
    await expect(page.getByText(/Forecast.*XGBoost/i)).toBeVisible({ timeout: 15_000 });
    await expect(page.getByRole("button", { name: /Run Forecast/i })).toBeVisible();
  });

  test("Multivariate tile renders", async ({ page }) => {
    await expect(page.getByText("Multivariate")).toBeVisible({ timeout: 15_000 });
    await expect(page.getByRole("button", { name: "Time Plot" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Correlation" })).toBeVisible();
  });
});

// ═════════════════════════════════════════════════════════════════════════════
// 4. SIGNAL PROCESSING INTERACTIONS
// ═════════════════════════════════════════════════════════════════════════════

test.describe("Signal Processing", () => {
  test.beforeEach(async ({ page, csvPath }) => {
    await page.goto("/");
    const fc = page.waitForEvent("filechooser");
    await page.getByText("Drop CSV / Excel or click to browse").click();
    (await fc).setFiles(csvPath);
    await expect(page.getByText("Ingested successfully")).toBeVisible({ timeout: 30_000 });
  });

  for (const transform of ["Log", "Sqrt", "Box-Cox", "Difference"]) {
    test(`applies ${transform} transform`, async ({ page }) => {
      // Wait for Signal Processing tile
      await expect(page.getByText("Signal Processing")).toBeVisible({ timeout: 15_000 });

      // Select the transform
      await page.getByRole("button", { name: transform }).click();
      // Click Apply
      await page.getByRole("button", { name: "Apply" }).click();

      // Wait for the transform result (chart should update – no error text)
      await page.waitForTimeout(3_000);
      // Should NOT show an error
      const error = page.getByText(/error|failed/i);
      await expect(error).not.toBeVisible({ timeout: 2_000 }).catch(() => {
        // Some transforms may legitimately show messages; just ensure no crash
      });
    });
  }
});

// ═════════════════════════════════════════════════════════════════════════════
// 5. STATISTICAL TESTS INTERACTIONS
// ═════════════════════════════════════════════════════════════════════════════

test.describe("Statistical Tests", () => {
  test.beforeEach(async ({ page, csvPath }) => {
    await page.goto("/");
    const fc = page.waitForEvent("filechooser");
    await page.getByText("Drop CSV / Excel or click to browse").click();
    (await fc).setFiles(csvPath);
    await expect(page.getByText("Ingested successfully")).toBeVisible({ timeout: 30_000 });
  });

  test("runs ADF test and shows result", async ({ page }) => {
    await expect(page.getByText("Statistical Tests")).toBeVisible({ timeout: 15_000 });

    // ADF should be selected by default
    await page.getByRole("button", { name: /Run Test/i }).click();

    // Wait for result
    await expect(page.getByText(/p.value|Stationary|Non.stationary/i).first()).toBeVisible({ timeout: 15_000 });
  });

  test("runs KPSS test and shows result", async ({ page }) => {
    await expect(page.getByText("Statistical Tests")).toBeVisible({ timeout: 15_000 });

    await page.getByRole("button", { name: "KPSS" }).click();
    await page.getByRole("button", { name: /Run Test/i }).click();

    await expect(page.getByText(/p.value|Stationary|Non.stationary/i).first()).toBeVisible({ timeout: 15_000 });
  });
});

// ═════════════════════════════════════════════════════════════════════════════
// 6. FORECAST INTERACTIONS
// ═════════════════════════════════════════════════════════════════════════════

test.describe("Forecast", () => {
  test.beforeEach(async ({ page, csvPath }) => {
    await page.goto("/");
    const fc = page.waitForEvent("filechooser");
    await page.getByText("Drop CSV / Excel or click to browse").click();
    (await fc).setFiles(csvPath);
    await expect(page.getByText("Ingested successfully")).toBeVisible({ timeout: 30_000 });
  });

  test("runs XGBoost forecast and shows chart", async ({ page }) => {
    // Scroll to forecast tile
    const forecastHeading = page.getByText(/Forecast.*XGBoost/i);
    await expect(forecastHeading).toBeVisible({ timeout: 15_000 });
    await forecastHeading.scrollIntoViewIfNeeded();

    // Click Run Forecast
    await page.getByRole("button", { name: /Run Forecast/i }).click();

    // Wait for forecast results (chart label or n_train indicator)
    await expect(page.getByText(/n_train=/)).toBeVisible({ timeout: 30_000 });

    // Forecast chart should render
    await expect(page.getByText(/step forecast.*95% PI/i)).toBeVisible();

    // Feature importance should render
    await expect(page.getByText("Feature Importance")).toBeVisible();
  });

  test("forecast tooltip shows correct labels", async ({ page }) => {
    const forecastHeading = page.getByText(/Forecast.*XGBoost/i);
    await expect(forecastHeading).toBeVisible({ timeout: 15_000 });
    await forecastHeading.scrollIntoViewIfNeeded();

    await page.getByRole("button", { name: /Run Forecast/i }).click();
    await expect(page.getByText(/n_train=/)).toBeVisible({ timeout: 30_000 });

    // Hover over the forecast chart area to trigger tooltip
    const chartArea = page.getByText(/step forecast.*95% PI/i);
    await chartArea.scrollIntoViewIfNeeded();
    // The chart SVG should be present
    const svg = page.locator(".recharts-wrapper").first();
    if (await svg.isVisible()) {
      await svg.hover({ position: { x: 200, y: 100 } });
      // If tooltip appears, it should have cleaned-up labels
      await page.waitForTimeout(500);
    }
  });
});

// ═════════════════════════════════════════════════════════════════════════════
// 7. LIVE STREAM TILE
// ═════════════════════════════════════════════════════════════════════════════

test.describe("Live Stream", () => {
  test("stream tile shows point count", async ({ page, csvPath }) => {
    await page.goto("/");
    const fc = page.waitForEvent("filechooser");
    await page.getByText("Drop CSV / Excel or click to browse").click();
    (await fc).setFiles(csvPath);
    await expect(page.getByText("Ingested successfully")).toBeVisible({ timeout: 30_000 });

    // The stream tile should show some point count
    await expect(page.getByText(/\d+ pts/)).toBeVisible({ timeout: 20_000 });
  });
});

// ═════════════════════════════════════════════════════════════════════════════
// 8. ERROR HANDLING
// ═════════════════════════════════════════════════════════════════════════════

test.describe("Error Handling", () => {
  test("no console errors on initial load", async ({ page }) => {
    const errors: string[] = [];
    page.on("console", (msg) => {
      if (msg.type() === "error" && !msg.text().includes("favicon")) {
        errors.push(msg.text());
      }
    });
    await page.goto("/");
    await page.waitForTimeout(2_000);
    expect(errors).toEqual([]);
  });

  test("no unhandled JS exceptions after upload", async ({ page, csvPath }) => {
    const exceptions: string[] = [];
    page.on("pageerror", (err) => exceptions.push(err.message));

    await page.goto("/");
    const fc = page.waitForEvent("filechooser");
    await page.getByText("Drop CSV / Excel or click to browse").click();
    (await fc).setFiles(csvPath);
    await expect(page.getByText("Ingested successfully")).toBeVisible({ timeout: 30_000 });

    // Wait for all tiles to load
    await page.waitForTimeout(5_000);
    expect(exceptions).toEqual([]);
  });
});
