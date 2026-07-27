// connect/src/cli/client.ts
import { loadConfig } from "../config.js";
import type { DispatchResponse, ParsedCommand } from "./types.js";

export function getCliApiBase(): string {
  // web_ui FastAPI serves at port 7860 (same as chat API)
  const config = loadConfig();
  return config.chatApiUrl.replace(/\/api\/chat$/, "");
}

export async function dispatchCommand(
  userId: string,
  parsed: Extract<ParsedCommand, { type: "chain" }>,
  notifyContext: { apiBase: string; contextToken: string; fromUserId: string },
): Promise<DispatchResponse> {
  const rawText = "/" + parsed.commands.join("/") + (parsed.arg ? " " + parsed.arg : "");
  const baseUrl = getCliApiBase();

  const res = await fetch(`${baseUrl}/api/cli/dispatch`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      user_id: userId,
      raw_text: rawText,
      notify_context: {
        api_base: notifyContext.apiBase,
        context_token: notifyContext.contextToken,
        from_user_id: notifyContext.fromUserId,
      },
    }),
  });

  if (!res.ok) {
    const text = await res.text();
    throw new Error(`CLI dispatch failed: ${res.status} ${text}`);
  }

  return (await res.json()) as DispatchResponse;
}

export async function fetchUserTasks(userId: string): Promise<any[]> {
  const baseUrl = getCliApiBase();
  const res = await fetch(`${baseUrl}/api/cli/tasks?user_id=${encodeURIComponent(userId)}`);
  if (!res.ok) throw new Error(`Fetch tasks failed: ${res.status}`);
  const data = await res.json();
  return data.tasks ?? [];
}
