import { request, Page } from "@playwright/test";
import path from "path";

export const BACKEND_URL = process.env.BACKEND_URL ?? "http://localhost:8000";

/**
 * Absolute path to the backend test fixtures directory.
 * These sample files (PDF, DOCX, TXT, CSV) are used as upload targets.
 */
export const FIXTURES_DIR = path.resolve(__dirname, "../../backend/tests/fixtures");

/**
 * Creates an isolated tenant via the backend API and returns its plaintext API key.
 * Each test should create its own tenant to avoid cross-test pollution.
 */
export async function createTenant(name: string): Promise<string> {
  const ctx = await request.newContext({ baseURL: BACKEND_URL });
  const res = await ctx.post("/v1/auth/tenants", { data: { name } });
  const body = await res.json();
  await ctx.dispose();
  if (!res.ok()) {
    throw new Error(`Failed to create tenant "${name}": ${JSON.stringify(body)}`);
  }
  return body.api_key as string;
}

/**
 * Navigates to the login page and authenticates with the given API key.
 * Waits until redirect to /dashboard/documents confirms login succeeded.
 */
export async function loginWithKey(page: Page, apiKey: string): Promise<void> {
  await page.goto("/login");
  await page.locator("#api-key").fill(apiKey);
  await page.getByRole("button", { name: "Sign In" }).click();
  await page.waitForURL("**/dashboard/documents", { timeout: 15_000 });
}

/**
 * Uploads a file via the hidden react-dropzone input and returns the filename.
 * The input is not visible in the DOM but is still interactable via setInputFiles.
 */
export async function uploadFile(page: Page, filename: string): Promise<string> {
  const filePath = path.join(FIXTURES_DIR, filename);
  await page.locator('input[type="file"]').setInputFiles(filePath);
  return filename;
}

/**
 * Waits for a document to appear in the document list table with status "Ready".
 * Polls with the given timeout to account for full ingestion pipeline duration.
 */
export async function waitForDocumentReady(
  page: Page,
  filename: string,
  timeoutMs = 120_000
): Promise<void> {
  // Wait for the filename to appear in the table
  await page.getByRole("cell", { name: filename }).waitFor({
    state: "visible",
    timeout: timeoutMs,
  });

  // Wait for the Ready badge in the same row
  const row = page.getByRole("row").filter({ hasText: filename });
  await row.getByText("Ready").waitFor({ state: "visible", timeout: timeoutMs });
}

/**
 * Sends a chat message via the textarea (Enter key to submit) and waits for
 * the streaming session to start (conversation ID to appear in the header).
 */
export async function sendChatMessage(page: Page, message: string): Promise<void> {
  const textarea = page.getByPlaceholder("Ask a question about your documents...");
  await textarea.fill(message);
  await textarea.press("Enter");
}

/**
 * Waits until the current chat stream is complete.
 * Signal: the "Session: <uuid>" header text appears — this is set when the SSE
 * "done" event fires and the conversation_id is received.
 * If a session is already active, waits for the send button to re-enable instead.
 */
export async function waitForStreamDone(page: Page, timeoutMs = 60_000): Promise<void> {
  // Send button is disabled while streaming; wait for it to be re-enabled
  const sendBtn = page.getByRole("button").filter({ has: page.locator("svg") }).last();
  // First ensure input is empty (message was sent) then wait for button to be clickable
  await page.waitForFunction(
    () => {
      const textarea = document.querySelector("textarea");
      return textarea && textarea.value === "";
    },
    { timeout: 5_000 }
  );
  // Wait for streaming to finish: send button becomes enabled
  await sendBtn.waitFor({ state: "visible", timeout: timeoutMs });
  await page.waitForFunction(
    () => {
      // Send button is disabled during streaming
      const buttons = document.querySelectorAll("button");
      // Find button near the textarea (the send button)
      // It's enabled when streaming is done
      return !document.querySelector("textarea")?.parentElement
        ?.querySelector("button")
        ?.hasAttribute("disabled");
    },
    { timeout: timeoutMs }
  );
}
