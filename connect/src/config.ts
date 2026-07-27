import { readFileSync, writeFileSync, mkdirSync, chmodSync } from "node:fs";
import { join } from "node:path";
import { DATA_DIR } from "./constants.js";

export interface Config {
  chatApiUrl: string;
}

const CONFIG_PATH = join(DATA_DIR, "config.json");

export function loadConfig(): Config {
  try {
    const content = readFileSync(CONFIG_PATH, "utf-8");
    const parsed = JSON.parse(content);
    return {
      chatApiUrl: parsed.chatApiUrl || "http://localhost:7860/api/chat",
    };
  } catch {
    return {
      chatApiUrl: "http://localhost:7860/api/chat",
    };
  }
}

export function saveConfig(config: Config): void {
  mkdirSync(DATA_DIR, { recursive: true });
  writeFileSync(CONFIG_PATH, JSON.stringify(config, null, 2) + "\n", "utf-8");
  if (process.platform !== "win32") {
    chmodSync(CONFIG_PATH, 0o600);
  }
}
