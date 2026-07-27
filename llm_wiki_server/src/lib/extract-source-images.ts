/**
 * Stub: extract-source-images replaced with no-op.
 * Image extraction requires Rust commands (pdfium/calamine).
 * ingest.ts wraps this in try-catch and treats [] as "no images".
 */

export interface SavedImage {
  relPath: string
  absPath: string
  caption?: string
}

export async function extractAndSaveSourceImages(): Promise<SavedImage[]> {
  return []
}

export async function extractAndSaveMarkdownImages(): Promise<SavedImage[]> {
  return []
}

export function buildImageMarkdownSection(): string {
  return ""
}
