// connect/src/cli/settings.ts
import { join } from "node:path";
import { loadJson, saveJson } from "../store.js";
import { DATA_DIR } from "../constants.js";
import type { UserSettings } from "./types.js";

const SETTINGS_FILE = join(DATA_DIR, "user_settings.json");
const DEFAULT_SETTINGS: UserSettings = { quoteEnabled: true };

const cache = new Map<string, UserSettings>();

function loadAll(): Record<string, UserSettings> {
  return loadJson<Record<string, UserSettings>>(SETTINGS_FILE, {});
}

function persistAll(): void {
  const obj: Record<string, UserSettings> = {};
  for (const [k, v] of cache.entries()) obj[k] = v;
  saveJson(SETTINGS_FILE, obj);
}

export function getUserSettings(userId: string): UserSettings {
  if (cache.has(userId)) return cache.get(userId)!;
  const all = loadAll();
  // Copy the default — mutating a shared reference would pollute all future users.
  const s = all[userId] ? { ...all[userId] } : { ...DEFAULT_SETTINGS };
  cache.set(userId, s);
  return s;
}

export function toggleQuote(userId: string): { enabled: boolean; message: string } {
  const s = getUserSettings(userId);
  s.quoteEnabled = !s.quoteEnabled;
  cache.set(userId, s);
  persistAll();
  return {
    enabled: s.quoteEnabled,
    message: s.quoteEnabled
      ? "quote:on  （引用页面消息已开启）"
      : "quote:off  （引用页面消息已关闭）",
  };
}

// One-way quote disable. Called by Python's cmd_top (via /api/internal/quote-off)
// when /top N is set with N>10 — large citation blocks are noisy, so suppress them.
export function disableQuoteFor(userId: string): void {
  const s = getUserSettings(userId);
  if (!s.quoteEnabled) return;
  s.quoteEnabled = false;
  cache.set(userId, s);
  persistAll();
}
