/**
 * Stub for ingest-queue functions used by source-lifecycle.ts.
 * The server processes ingest requests synchronously via HTTP.
 */
export async function enqueueBatch(
  _projectId: string,
  _files: Array<{ path: string; name: string }>,
): Promise<string[]> {
  return []
}

export async function enqueueIngest(): Promise<string> {
  return ""
}

export function getQueue(): any[] {
  return []
}

export function getQueueSummary() {
  return { pending: 0, processing: 0, failed: 0, completed: 0, total: 0 }
}

export function clearQueueState(): void {}

export async function pauseQueue(): Promise<void> {}

export async function restoreQueue(): Promise<void> {}
