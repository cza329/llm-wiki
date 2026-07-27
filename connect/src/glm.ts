import { loadConfig } from "./config.js";
import { logger } from "./logger.js";
import { getUserSettings } from "./cli/settings.js";

export interface ChatResult {
  reply: string;
  citedArticles: Array<{ path: string; title: string; content: string }>;
}

export async function chat(
  message: string,
  history: Array<{ role: string; content: string }>,
  userId?: string,
): Promise<ChatResult> {
  const config = loadConfig();

  if (!config.chatApiUrl) {
    throw new Error("Chat API URL 未配置");
  }

  logger.info("Calling chat API", { messageLength: message.length, historyLength: history.length, userId: userId ?? "(none)" });

  // Server resolves per-user top_k from /top command state. We just forward userId.
  const res = await fetch(config.chatApiUrl, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message, history, user_id: userId ?? "" }),
  });

  if (!res.ok) {
    const text = await res.text();
    throw new Error(`Chat API error: ${res.status} ${text}`);
  }

  const data = (await res.json()) as any;
  const reply: string = data.reply ?? "";
  let citedArticles = (data.cited_articles ?? []) as ChatResult["citedArticles"];

  // Apply per-user quote filter
  if (userId) {
    const settings = getUserSettings(userId);
    if (!settings.quoteEnabled) {
      citedArticles = [];
    }
  }

  logger.info("Chat API response", { replyLength: reply.length, citedArticles: citedArticles.length });

  return { reply, citedArticles };
}
