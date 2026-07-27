/**
 * Embedding bridge — delegates to Python embedding pipeline via HTTP API.
 * Replaces the no-op stub with calls to the Python FastAPI server.
 */
const PYTHON_API_BASE = "http://localhost:7860"

export async function removePageEmbedding(projectPath: string, pageId: string): Promise<void> {
  try {
    const resp = await fetch(`${PYTHON_API_BASE}/api/embedding/remove`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ projectPath, pageId }),
    })
    if (!resp.ok) {
      console.warn(`[embedding-bridge] removePageEmbedding failed: ${resp.status}`)
    }
  } catch {
    // Python server may not be running — non-critical
  }
}

export async function getEmbeddingCount(projectPath: string): Promise<number> {
  try {
    const resp = await fetch(`${PYTHON_API_BASE}/api/embedding/count?projectPath=${encodeURIComponent(projectPath)}`)
    if (resp.ok) {
      const data = await resp.json()
      return data.count ?? 0
    }
  } catch {
    // Python server may not be running
  }
  return 0
}

export async function fetchEmbedding(): Promise<number[] | null> {
  // Embedding is handled entirely by the Python pipeline
  return null
}
