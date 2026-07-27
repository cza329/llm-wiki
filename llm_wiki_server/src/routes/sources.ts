/**
 * Source lifecycle routes: delete sources and wiki pages with cascade cleanup.
 * Reuses original llm_wiki/src/lib/source-lifecycle.ts + wiki-page-delete.ts.
 */
import { Router } from "express"
import { deleteSourceFile } from "@/lib/source-lifecycle"
import { cascadeDeleteWikiPagesWithRefs } from "@/lib/wiki-page-delete"
import { removeFromIngestCache } from "@/lib/ingest-cache"
import { sourceIdentityForPath } from "@/lib/source-identity"
import { loadServerConfig } from "../config.js"

const router = Router()

/**
 * POST /api/v1/projects/:id/sources/delete
 * Delete source files and cascade-clean related wiki pages.
 */
router.post("/api/v1/projects/:id/sources/delete", async (req, res) => {
  const { projectPath, sourcePaths } = req.body
  if (!projectPath || !Array.isArray(sourcePaths)) {
    res.status(400).json({ error: "projectPath and sourcePaths[] required" })
    return
  }

  const results: Array<{ source: string; error?: string; deletedWikiPaths?: string[] }> = []

  for (const sourcePath of sourcePaths) {
    try {
      console.log(`[sources] Deleting: ${sourcePath}`)
      const result = await deleteSourceFile(projectPath, sourcePath)

      // Also remove from ingest cache
      const sourceIdentity = sourceIdentityForPath(projectPath, sourcePath)
      await removeFromIngestCache(projectPath, sourceIdentity)

      results.push({
        source: sourcePath,
        deletedWikiPaths: result.deletedWikiPaths,
      })
    } catch (e: any) {
      console.error(`[sources] Delete failed: ${sourcePath}: ${e.message}`)
      results.push({ source: sourcePath, error: e.message })
    }
  }

  res.json({ results })
})

/**
 * POST /api/v1/projects/:id/wiki/pages/delete
 * Delete wiki pages with cascade reference cleanup.
 */
router.post("/api/v1/projects/:id/wiki/pages/delete", async (req, res) => {
  const { projectPath, pagePaths } = req.body
  if (!projectPath || !Array.isArray(pagePaths)) {
    res.status(400).json({ error: "projectPath and pagePaths[] required" })
    return
  }

  try {
    console.log(`[wiki-pages] Deleting ${pagePaths.length} pages`)
    const result = await cascadeDeleteWikiPagesWithRefs(projectPath, pagePaths)
    res.json({ result })
  } catch (e: any) {
    console.error(`[wiki-pages] Delete failed: ${e.message}`)
    res.status(500).json({ error: e.message })
  }
})

export default router
