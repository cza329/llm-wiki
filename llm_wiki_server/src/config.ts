/**
 * Server config: reads ../config.yaml shared with Python web_ui.
 */
import fs from "node:fs"
import nodePath from "node:path"
import yaml from "js-yaml"
import type { LlmConfig } from "@/stores/wiki-store"

import { fileURLToPath } from "node:url"

const __dirname = nodePath.dirname(fileURLToPath(import.meta.url))
const CONFIG_PATH = nodePath.resolve(__dirname, "..", "..", "config.yaml")
console.log(`[config] Resolved config path: ${CONFIG_PATH}`)

interface ServerConfig {
  apiKey: string
  apiBase: string
  model: string
  llmConfig: LlmConfig
}

let _cachedConfig: ServerConfig | null = null

export function loadServerConfig(): ServerConfig {
  if (_cachedConfig) return _cachedConfig

  let raw: Record<string, unknown> = {}
  try {
    const content = fs.readFileSync(CONFIG_PATH, "utf-8")
    raw = (yaml.load(content) as Record<string, unknown>) ?? {}
  } catch {
    console.warn("[config] Could not read config.yaml, using defaults")
  }

  const llm = (raw.llm ?? {}) as Record<string, string>
  const vlm = (raw.vlm ?? {}) as Record<string, string>

  const apiKey = llm.api_key ?? vlm.api_key ?? ""
  const apiBase = llm.api_base ?? vlm.api_base ?? "https://dashscope.aliyuncs.com/compatible-mode/v1"
  const model = llm.compile_model ?? "qwen3.5-plus"

  console.log(`[config] apiKey=${apiKey ? apiKey.slice(0, 8) + "..." : "(empty)"}`)
  console.log(`[config] apiBase=${apiBase}`)
  console.log(`[config] model=${model}`)

  const llmConfig: LlmConfig = {
    provider: "custom",
    apiKey,
    model,
    ollamaUrl: "",
    customEndpoint: apiBase,
    // 200K-char window ≈ 200K-token context for GLM-4.6 / Qwen3.
    maxContextSize: 200000,
    // Deep thinking ON: required by GLM-4.6/4.6v, DeepSeek-V4, Qwen3,
    // and Ollama thinking models. The provider adapters translate this
    // into `thinking.type=enabled` (GLM/DeepSeek), `enable_thinking=true`
    // (Qwen), or `reasoning_effort=high` (Ollama). A 128K-tier
    // max_tokens ceiling gives the chain-of-thought room to finish
    // before the output budget runs out — without it, GLM-4.6 spends
    // the whole budget on reasoning_content and emits empty answer
    // content.
    reasoning: { mode: "high" },
  }

  _cachedConfig = { apiKey, apiBase, model, llmConfig }
  return _cachedConfig
}
