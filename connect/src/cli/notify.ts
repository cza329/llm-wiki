import { logger } from "../logger.js";
import type { NotifyPayload } from "./types.js";

interface UserChannel {
  contextToken: string;
  sendText: (text: string) => Promise<void>;
}

const channels = new Map<string, UserChannel>();

export function registerUserChannel(userId: string, contextToken: string, sendText: (text: string) => Promise<void>): void {
  channels.set(userId, { contextToken, sendText });
}

export function getLastContextToken(userId: string): string | undefined {
  return channels.get(userId)?.contextToken;
}

export async function deliverNotify(payload: NotifyPayload): Promise<void> {
  const ch = channels.get(payload.userId);
  if (!ch) {
    logger.warn("No channel registered for notify", { userId: payload.userId, taskId: payload.taskId });
    return;
  }
  try {
    await ch.sendText(payload.message);
  } catch (err) {
    logger.error("Failed to deliver notify", {
      userId: payload.userId,
      taskId: payload.taskId,
      error: err instanceof Error ? err.message : String(err),
    });
  }
}
