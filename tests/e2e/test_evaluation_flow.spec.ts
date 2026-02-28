/**
 * E2E Flow 3: Upload document → Run evaluation → Verify RAGAS scores appear in dashboard
 *
 * The evaluation pipeline:
 *   1. Samples N chunks from the collection
 *   2. Generates synthetic Q&A pairs with GPT
 *   3. Runs the full RAG pipeline on each question
 *   4. Scores results with RAGAS (faithfulness, answer_relevancy, context_precision, context_recall)
 *   5. Stores aggregate scores in the DB
 *
 * Evaluation runs async in the background (~2 minutes). The frontend polls every 5 seconds
 * and auto-refreshes the dashboard when new results arrive.
 *
 * Assumes docker compose is running (backend:8000, frontend:3000).
 */

import { test, expect } from "@playwright/test";
import { createTenant, loginWithKey, uploadFile, waitForDocumentReady } from "./helpers";

test.describe("Evaluation Flow", () => {
  test("Flow 3: upload document → run evaluation → RAGAS scores appear in dashboard", async ({
    page,
  }) => {
    // Step 1: Create an isolated tenant
    const apiKey = await createTenant(`E2E-Eval-${Date.now()}`);

    // Step 2: Login
    await loginWithKey(page, apiKey);

    // Step 3: Upload a document with substantial content (TXT has ML content — good for eval)
    await uploadFile(page, "sample.txt");
    await waitForDocumentReady(page, "sample.txt", 120_000);

    // Step 4: Navigate to Evaluation dashboard
    await page.getByRole("link", { name: "Evaluation" }).click();
    await page.waitForURL("**/dashboard/evaluation");

    // Empty state should be visible before any evaluation has run
    await expect(page.getByText("No evaluations yet")).toBeVisible();
    await expect(page.getByText("Run your first evaluation to see RAGAS quality scores")).toBeVisible();

    // Score cards should show placeholder dashes (no scores yet)
    await expect(page.getByText("Faithfulness")).toBeVisible();
    await expect(page.getByText("Answer Relevancy")).toBeVisible();
    await expect(page.getByText("Context Precision")).toBeVisible();
    await expect(page.getByText("Context Recall")).toBeVisible();

    // Step 5: Click "Run Evaluation" button
    await page.getByRole("button", { name: "Run Evaluation" }).click();

    // Loading state: button changes to "Running…" with spinner
    await expect(page.getByRole("button", { name: /Running/ })).toBeVisible({ timeout: 5_000 });
    await expect(page.getByText(/~2 min/)).toBeVisible();

    // Step 6: Wait for evaluation to complete (up to 3 minutes)
    // The frontend polls every 5s and updates when a new result appears.
    // The "No evaluations yet" empty state disappears when the first result arrives.
    await expect(page.getByText("No evaluations yet")).not.toBeVisible({ timeout: 180_000 });

    // Step 7: Verify evaluation results appear in the history table
    // History table header is visible
    await expect(page.getByRole("columnheader", { name: "Date" })).toBeVisible();
    await expect(page.getByRole("columnheader", { name: "Faithfulness" })).toBeVisible();

    // At least one row exists in the results table
    const resultRows = page.getByRole("row").filter({ hasText: /\d+\.\d+%/ }); // rows with percentage scores
    await expect(resultRows.first()).toBeVisible({ timeout: 30_000 });

    // Step 8: Verify score cards are now populated with numeric values
    // Score cards show "X.X%" format after evaluation completes
    const scoreValues = page.locator("text=/\\d+\\.\\d+%/");
    const scoreCount = await scoreValues.count();
    expect(scoreCount).toBeGreaterThanOrEqual(4); // one for each RAGAS metric

    // Step 9: Run button is enabled again (eval is done)
    await expect(page.getByRole("button", { name: "Run Evaluation" })).toBeEnabled({
      timeout: 10_000,
    });

    // Step 10: Verify no error messages
    await expect(page.getByText("Failed to start evaluation")).not.toBeVisible();
    await expect(page.getByText("Failed to load evaluation results")).not.toBeVisible();
  });

  test("Evaluation empty state shows when no evaluations exist", async ({ page }) => {
    const apiKey = await createTenant(`E2E-EvalEmpty-${Date.now()}`);
    await loginWithKey(page, apiKey);

    // Navigate directly to evaluation without uploading or running anything
    await page.getByRole("link", { name: "Evaluation" }).click();
    await page.waitForURL("**/dashboard/evaluation");

    // Empty state UI is shown
    await expect(page.getByText("No evaluations yet")).toBeVisible();

    // All 4 metric score cards rendered (with no values — show dashes or "–")
    await expect(page.getByText("Faithfulness")).toBeVisible();
    await expect(page.getByText("Answer Relevancy")).toBeVisible();
    await expect(page.getByText("Context Precision")).toBeVisible();
    await expect(page.getByText("Context Recall")).toBeVisible();

    // "Run Evaluation" button is present and enabled
    await expect(page.getByRole("button", { name: "Run Evaluation" })).toBeEnabled();

    // Trend chart is NOT shown (requires ≥2 data points)
    await expect(page.getByText("Score Trends")).not.toBeVisible();

    // History count shows 0
    await expect(page.getByText("History (0)")).toBeVisible();
  });
});
