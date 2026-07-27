/**
 * Stub for embedding functions used by source-lifecycle.ts.
 * The full embedding pipeline (Phase 7) will replace this.
 */
export async function removePageEmbedding(_projectPath: string, _pageId: string): Promise<void> {
  // No-op in server mode until vector store is implemented
}

export async function getEmbeddingCount(_projectPath: string): Promise<number> {
  return 0
}

export async function fetchEmbedding(): Promise<number[] | null> {
  return null
}
