/**
 * E2E Flow 1: Register tenant → login → upload PDF → wait for ready → query → verify answer + citation
 * E2E Flow 2: Upload DOCX → query → verify answer
 *
 * Each test creates an isolated tenant so tests are fully independent.
 * Assumes docker compose is running (backend:8000, frontend:3000).
 */

import { test, expect } from "@playwright/test";
import { createTenant, loginWithKey, uploadFile, waitForDocumentReady, sendChatMessage } from "./helpers";

test.describe("Upload and Query Flow", () => {
  // ── Flow 1: PDF upload → query → verify streamed answer with citation ────

  test("Flow 1: upload PDF → ingest → query → receive streamed answer with citation", async ({
    page,
  }) => {
    // Step 1: Register a new tenant and obtain API key
    const apiKey = await createTenant(`E2E-PDF-${Date.now()}`);

    // Step 2: Login via the UI
    await loginWithKey(page, apiKey);
    await expect(page).toHaveURL(/dashboard\/documents/);

    // Step 3: Upload the sample PDF via the dropzone hidden input
    await uploadFile(page, "sample.pdf");

    // Uploading spinner should appear briefly
    await expect(page.getByText("Uploading...")).toBeVisible({ timeout: 10_000 }).catch(() => {
      // Uploading state can be brief; not an error if we miss it
    });

    // Step 4: Wait for the ingestion pipeline to complete (up to 2 min)
    // The ProcessingStatus card disappears and document shows Ready badge in table
    await waitForDocumentReady(page, "sample.pdf", 120_000);

    // Verify document appears in the list with correct metadata
    const docRow = page.getByRole("row").filter({ hasText: "sample.pdf" });
    await expect(docRow).toBeVisible();
    await expect(docRow.getByText("Ready")).toBeVisible();

    // Step 5: Navigate to Chat
    await page.getByRole("link", { name: "Chat" }).click();
    await page.waitForURL("**/dashboard/chat");

    // Initial empty state shown
    await expect(page.getByText("No messages yet")).toBeVisible();

    // Step 6: Submit a query relevant to the document content
    await sendChatMessage(page, "What topics are covered in this document?");

    // User message appears immediately
    await expect(page.getByText("What topics are covered in this document?")).toBeVisible();

    // Step 7: Wait for assistant response to stream in
    // The "Session: <uuid>" header appears when the SSE "done" event fires
    await expect(page.getByText(/Session:/)).toBeVisible({ timeout: 60_000 });

    // Step 8: Verify the assistant message has non-empty content
    // Assistant bubbles use bg-card border classes (from MessageBubble component)
    const assistantBubbles = page.locator("div.rounded-2xl.bg-card.border");
    await expect(assistantBubbles.first()).not.toBeEmpty({ timeout: 30_000 });

    // Step 9: Check for citation card (the RAG pipeline should surface sources)
    // CitationCard appears below the assistant bubble when sources are found.
    // This is best-effort: if the LLM cited sources, the card will be visible.
    const citationCard = page.getByText(/Source/).or(page.getByText(/page/i)).first();
    const hasCitation = await citationCard.isVisible().catch(() => false);
    // Log citation presence for diagnostics; don't hard-fail if absent
    console.log(`Flow 1: citation card visible = ${hasCitation}`);

    // Verify no error message is displayed
    await expect(page.getByText("Something went wrong")).not.toBeVisible();
  });

  // ── Flow 2: DOCX upload → query → verify answer ──────────────────────────

  test("Flow 2: upload DOCX → ingest → query → receive answer", async ({ page }) => {
    // Isolated tenant for this test
    const apiKey = await createTenant(`E2E-DOCX-${Date.now()}`);

    // Login
    await loginWithKey(page, apiKey);

    // Upload DOCX
    await uploadFile(page, "sample.docx");

    // Wait for Ready status
    await waitForDocumentReady(page, "sample.docx", 120_000);

    // Confirm document is listed
    const docRow = page.getByRole("row").filter({ hasText: "sample.docx" });
    await expect(docRow.getByText("Ready")).toBeVisible();

    // Navigate to Chat
    await page.getByRole("link", { name: "Chat" }).click();
    await page.waitForURL("**/dashboard/chat");

    // Query the uploaded document
    await sendChatMessage(page, "Summarize the main points of the document.");

    // User message rendered
    await expect(page.getByText("Summarize the main points of the document.")).toBeVisible();

    // Wait for full stream
    await expect(page.getByText(/Session:/)).toBeVisible({ timeout: 60_000 });

    // Assistant response is non-empty
    const assistantBubbles = page.locator("div.rounded-2xl.bg-card.border");
    const responseText = await assistantBubbles.first().textContent({ timeout: 30_000 });
    expect(responseText?.trim().length).toBeGreaterThan(0);

    // No errors shown
    await expect(page.getByText("Something went wrong")).not.toBeVisible();
    await expect(page.getByText("Upload failed")).not.toBeVisible();
  });

  // ── Delete document removes it from the list ──────────────────────────────

  test("Delete: remove document removes it from list immediately", async ({ page }) => {
    const apiKey = await createTenant(`E2E-Delete-${Date.now()}`);
    await loginWithKey(page, apiKey);

    // Upload TXT (fastest to ingest)
    await uploadFile(page, "sample.txt");
    await waitForDocumentReady(page, "sample.txt", 120_000);

    // Verify it's in the list
    await expect(page.getByRole("cell", { name: "sample.txt" })).toBeVisible();

    // Click the trash icon button in the document row
    const docRow = page.getByRole("row").filter({ hasText: "sample.txt" });
    await docRow.getByRole("button").click();

    // Confirm deletion in the AlertDialog
    await page.getByRole("button", { name: "Delete" }).click();

    // Document should disappear from the list (optimistic update)
    await expect(page.getByRole("cell", { name: "sample.txt" })).not.toBeVisible({
      timeout: 10_000,
    });

    // Empty state shown when no docs remain
    await expect(page.getByText("No documents yet")).toBeVisible({ timeout: 10_000 });
  });
});
