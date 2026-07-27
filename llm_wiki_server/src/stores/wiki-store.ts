/**
 * Adapter: config-backed store replacing Zustand wiki-store.
 * Only implements what ingest.ts reads via .getState().
 */
export type CustomApiMode = "chat_completions" | "anthropic_messages"
export type AzureModelFamily = "auto" | "gpt5"
export type ReasoningMode = "auto" | "off" | "low" | "medium" | "high" | "max" | "custom"

export interface ReasoningConfig {
  mode: ReasoningMode
  budgetTokens?: number
}

export interface LlmConfig {
  provider: "openai" | "anthropic" | "google" | "azure" | "ollama" | "custom" | "minimax" | "claude-code" | "codex-cli"
  apiKey: string
  model: string
  ollamaUrl: string
  customEndpoint: string
  azureApiVersion?: string
  azureModelFamily?: AzureModelFamily
  maxContextSize: number
  apiMode?: CustomApiMode
  reasoning?: ReasoningConfig
  localCliIsolation?: boolean
  codexCliTimeoutMinutes?: number
}

export interface MultimodalConfig {
  enabled: boolean
  useMainLlm: boolean
  provider: LlmConfig["provider"]
  apiKey: string
  model: string
  ollamaUrl: string
  customEndpoint: string
  azureApiVersion?: string
  azureModelFamily?: AzureModelFamily
  apiMode?: CustomApiMode
  concurrency: number
}

export type MineruModelVersion = "pipeline" | "vlm"

export interface MineruConfig {
  enabled: boolean
  token: string
  modelVersion: MineruModelVersion
}

export interface EmbeddingConfig {
  enabled: boolean
  endpoint: string
  apiKey: string
  model: string
  outputDimensionality?: number
  maxChunkChars?: number
  overlapChunkChars?: number
  extraHeaders?: Record<string, string>
}

export type OutputLanguage = "auto" | string

interface WikiState {
  mineruConfig: MineruConfig
  multimodalConfig: MultimodalConfig
  embeddingConfig: EmbeddingConfig
  outputLanguage: OutputLanguage
  dataVersion: number
  setFileTree: () => void
  bumpDataVersion: () => void
}

let _dataVersion = 0

export const useWikiStore = {
  getState(): WikiState {
    return {
      mineruConfig: { enabled: false, token: "", modelVersion: "pipeline" },
      multimodalConfig: {
        enabled: false,
        useMainLlm: false,
        provider: "openai",
        apiKey: "",
        model: "",
        ollamaUrl: "",
        customEndpoint: "",
        concurrency: 4,
      },
      embeddingConfig: {
        enabled: false,
        endpoint: "",
        apiKey: "",
        model: "",
      },
      outputLanguage: "auto",
      dataVersion: _dataVersion,
      setFileTree: () => {},
      bumpDataVersion: () => { _dataVersion++ },
    }
  },
}
