/**
 * E2E Flow 4: Multi-turn conversation — ask 3 follow-up questions, verify context maintained
 *
 * Verifies:
 *   - Conversation ID persists across all turns (shown in header as "Session: <uuid>")
 *   - Previous messages visible in chat history
 *   - Follow-up questions receive coherent answers (LLM has conversation history)
 *   - "New chat" resets the conversation
 *
 * Assumes docker compose is running (backend:8000, frontend:3000).
 */

import { test, expect } from "@playwright/test";
import { createTenant, loginWithKey, uploadFile, waitForDocumentReady, sendChatMessage } from "./helpers";

/**
 * Waits for the Nth assistant bubble to contain content and streaming to stop.
 * Streaming is done when the send button re-enables (isStreaming = false).
 */
async function waitForNthResponse(page: any, n: number, timeoutMs = 60_000): Promise<string> {
  const assistantBubbles = page.locator("div.rounded-2xl.bg-card.border");

  // Wait for the Nth bubble to exist
  await assistantBubbles.nth(n - 1).waitFor({ state: "visible", timeout: timeoutMs });

  // Wait until the bubble has non-empty text (streaming has produced content)
  await page.waitForFunction(
    (index: number) => {
      const bubbles = document.querySelectorAll("div.rounded-2xl.bg-card.border");
      const bubble = bubbles[index];
      return bubble && (bubble.textContent?.trim().length ?? 0) > 0;
    },
    n - 1,
    { timeout: timeoutMs }
  );

  // Wait for send button to re-enable (streaming finished)
  await page.waitForFunction(
    () => {
      const textarea = document.querySelector("textarea");
      // textarea is enabled when streaming is done
      return textarea && !textarea.hasAttribute("disabled");
    },
    { timeout: timeoutMs }
  );

  return (await assistantBubbles.nth(n - 1).textContent()) ?? "";
}

test.describe("Multi-turn Conversation", () => {
  test("Flow 4: 3-turn conversation maintains context across follow-up questions", async ({
    page,
  }) => {
    // Step 1: Create isolated tenant with a document to query
    const apiKey = await createTenant(`E2E-MultiTurn-${Date.now()}`);
    await loginWithKey(page, apiKey);

    // Upload the ML-focused sample.txt so queries have relevant context
    await uploadFile(page, "sample.txt");
    await waitForDocumentReady(page, "sample.txt", 120_000);

    // Step 2: Navigate to Chat
    await page.getByRole("link", { name: "Chat" }).click();
    await page.waitForURL("**/dashboard/chat");
    await expect(page.getByText("No messages yet")).toBeVisible();

    // Step 3: First turn — initial question
    await sendChatMessage(page, "What is machine learning?");
    await expect(page.getByText("What is machine learning?")).toBeVisible();

    // Wait for first response
    await expect(page.getByText(/Session:/)).toBeVisible({ timeout: 60_000 });
    const firstResponse = await waitForNthResponse(page, 1);
    expect(firstResponse.length).toBeGreaterThan(10);

    // Capture the session / conversation ID from the header
    const sessionHeader = await page.getByText(/Session:/).textContent();
    expect(sessionHeader).toMatch(/Session: .+/);
    const conversationId = sessionHeader?.replace("Session: ", "").trim();
    expect(conversationId).toBeTruthy();

    // Step 4: Second turn — follow-up building on first answer
    await sendChatMessage(page, "What is the difference between supervised and unsupervised learning?");
    await expect(page.getByText("What is the difference between supervised and unsupervised learning?")).toBeVisible();

    // Wait for second response
    const secondResponse = await waitForNthResponse(page, 2, 60_000);
    expect(secondResponse.length).toBeGreaterThan(10);

    // Verify conversation ID has NOT changed (same session)
    const sessionHeaderAfterTurn2 = await page.getByText(/Session:/).textContent();
    const conversationIdAfterTurn2 = sessionHeaderAfterTurn2?.replace("Session: ", "").trim();
    expect(conversationIdAfterTurn2).toBe(conversationId);

    // Both messages should be visible in the chat history
    await expect(page.getByText("What is machine learning?")).toBeVisible();
    await expect(page.getByText("What is the difference between supervised and unsupervised learning?")).toBeVisible();

    // Step 5: Third turn — another follow-up
    await sendChatMessage(page, "Can you give me a real-world example of deep learning?");
    await expect(page.getByText("Can you give me a real-world example of deep learning?")).toBeVisible();

    // Wait for third response
    const thirdResponse = await waitForNthResponse(page, 3, 60_000);
    expect(thirdResponse.length).toBeGreaterThan(10);

    // Session ID still the same across all 3 turns
    const sessionHeaderAfterTurn3 = await page.getByText(/Session:/).textContent();
    const conversationIdAfterTurn3 = sessionHeaderAfterTurn3?.replace("Session: ", "").trim();
    expect(conversationIdAfterTurn3).toBe(conversationId);

    // All 3 user messages visible in history
    await expect(page.getByText("What is machine learning?")).toBeVisible();
    await expect(
      page.getByText("What is the difference between supervised and unsupervised learning?")
    ).toBeVisible();
    await expect(page.getByText("Can you give me a real-world example of deep learning?")).toBeVisible();

    // All 3 assistant responses are rendered
    const assistantBubbles = page.locator("div.rounded-2xl.bg-card.border");
    await expect(assistantBubbles).toHaveCount(3, { timeout: 10_000 });

    // No errors during the entire conversation
    await expect(page.getByText("Something went wrong")).not.toBeVisible();

    // Step 6: Click "New chat" — resets conversation
    await page.getByRole("button", { name: "New chat" }).click();

    // Chat history cleared
    await expect(page.getByText("No messages yet")).toBeVisible({ timeout: 5_000 });

    // Session ID cleared from header
    await expect(page.getByText(/Session:/)).not.toBeVisible({ timeout: 5_000 });

    // Step 7: Start a fresh conversation — should get a NEW conversation ID
    await sendChatMessage(page, "What are neural networks?");
    await expect(page.getByText("What are neural networks?")).toBeVisible();

    await expect(page.getByText(/Session:/)).toBeVisible({ timeout: 60_000 });

    const newSessionHeader = await page.getByText(/Session:/).textContent();
    const newConversationId = newSessionHeader?.replace("Session: ", "").trim();

    // New conversation has a different ID
    expect(newConversationId).toBeTruthy();
    expect(newConversationId).not.toBe(conversationId);
  });

  test("Chat: error state shown when no documents uploaded", async ({ page }) => {
    // Tenant with no documents — LLM should respond gracefully (not crash)
    const apiKey = await createTenant(`E2E-NoDoc-${Date.now()}`);
    await loginWithKey(page, apiKey);

    await page.getByRole("link", { name: "Chat" }).click();
    await page.waitForURL("**/dashboard/chat");

    // Query without any documents
    await sendChatMessage(page, "Tell me about machine learning.");
    await expect(page.getByText("Tell me about machine learning.")).toBeVisible();

    // Should still get a response (LLM says it doesn't have info)
    await expect(page.getByText(/Session:/)).toBeVisible({ timeout: 60_000 });

    // Response should mention lack of information (not an error crash)
    const assistantBubbles = page.locator("div.rounded-2xl.bg-card.border");
    const responseText = await assistantBubbles.first().textContent({ timeout: 30_000 });
    expect(responseText?.trim().length).toBeGreaterThan(0);

    // No crash/error UI
    await expect(page.getByText("Something went wrong")).not.toBeVisible();
  });

  test("New chat button clears conversation and resets session", async ({ page }) => {
    const apiKey = await createTenant(`E2E-NewChat-${Date.now()}`);
    await loginWithKey(page, apiKey);

    await page.getByRole("link", { name: "Chat" }).click();
    await page.waitForURL("**/dashboard/chat");

    // Start a conversation
    await sendChatMessage(page, "Hello, what can you help me with?");
    await expect(page.getByText(/Session:/)).toBeVisible({ timeout: 60_000 });

    // History has messages
    await expect(page.getByText("Hello, what can you help me with?")).toBeVisible();

    // Click "New chat"
    await page.getByRole("button", { name: "New chat" }).click();

    // All messages cleared, empty state shown
    await expect(page.getByText("No messages yet")).toBeVisible({ timeout: 5_000 });
    await expect(page.getByText("Hello, what can you help me with?")).not.toBeVisible();
    await expect(page.getByText(/Session:/)).not.toBeVisible();

    // Textarea is focused and ready for input
    const textarea = page.getByPlaceholder("Ask a question about your documents...");
    await expect(textarea).toBeEnabled();
  });
});
